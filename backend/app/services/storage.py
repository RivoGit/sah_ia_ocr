"""Stockage des fichiers importés, chiffrés au repos (AES-256-GCM).

Format d'un fichier chiffré : b"SAHIAENC" + version (1 octet) + nonce (12 octets) + données chiffrées + tag.
Le chemin relatif du fichier sert de donnée authentifiée : un fichier déplacé ou échangé est refusé.
Les fichiers ne sont jamais déchiffrés sur disque : la lecture se fait en mémoire (voir load()).
Sans STORAGE_ENCRYPTION_KEY (développement uniquement), les fichiers restent en clair ; les deux formats
sont lus. Chiffrer un stockage existant : python -m app.encrypt_storage
"""
import base64
import os
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

MAGIC = b"SAHIAENC"
VERSION = b"\x01"
HEADER = len(MAGIC) + len(VERSION)


class StorageKeyError(RuntimeError):
    pass


@dataclass(frozen=True)
class Blob:
    """Contenu d'un fichier stocké, déchiffré en mémoire (lu par les lecteurs PDF / image)."""
    data: bytes
    suffix: str  # ".pdf", ".png"…


@lru_cache
def _cipher(key_b64: str) -> AESGCM:
    try:
        key = base64.urlsafe_b64decode(key_b64 + "=" * (-len(key_b64) % 4))
    except Exception as exc:
        raise StorageKeyError("STORAGE_ENCRYPTION_KEY invalide (base64 attendu)") from exc
    if len(key) != 32:
        raise StorageKeyError("STORAGE_ENCRYPTION_KEY doit faire 32 octets (256 bits)")
    return AESGCM(key)


def generate_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")


def encryption_enabled() -> bool:
    return bool(settings.storage_encryption_key)


def is_encrypted(raw: bytes) -> bool:
    return raw[:len(MAGIC)] == MAGIC


def encrypt(plain: bytes, rel: str) -> bytes:
    nonce = os.urandom(12)
    return MAGIC + VERSION + nonce + _cipher(settings.storage_encryption_key).encrypt(nonce, plain, rel.encode())


def decrypt(raw: bytes, rel: str) -> bytes:
    if not is_encrypted(raw):
        return raw  # fichier enregistré avant l'activation du chiffrement
    if not settings.storage_encryption_key:
        raise StorageKeyError("Fichier chiffré mais STORAGE_ENCRYPTION_KEY absente")
    nonce = raw[HEADER:HEADER + 12]
    return _cipher(settings.storage_encryption_key).decrypt(nonce, raw[HEADER + 12:], rel.encode())

ALLOWED = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/tiff": ".tif",
    "image/webp": ".webp",
}
EXT_TO_MIME = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
               ".tif": "image/tiff", ".tiff": "image/tiff", ".webp": "image/webp"}


def sniff_mime(content: bytes) -> str | None:
    """Type réel du fichier d'après ses premiers octets (signature), indépendamment du nom et du type annoncé."""
    head = content[:16]
    if head.startswith(b"%PDF-") or b"%PDF-" in content[:1024]:  # quelques PDF ont des octets avant l'en-tête
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def guess_mime(filename: str, declared: str | None, content: bytes | None = None) -> str | None:
    """Type retenu pour un fichier importé. Avec le contenu : seule la signature fait foi (un .exe renommé en .pdf
    est refusé, un PDF mal nommé est accepté)."""
    if content is not None:
        return sniff_mime(content)
    if declared in ALLOWED:
        return declared
    return EXT_TO_MIME.get(Path(filename).suffix.lower())


def safe_name(filename: str) -> str:
    name = Path(filename).name
    return re.sub(r"[^\w.\- ()\[\]]", "_", name)[:200] or "document"


def save_file(workspace_id: uuid.UUID, content: bytes, mime: str) -> str:
    """Enregistre le fichier et retourne son chemin relatif au dossier de stockage."""
    rel = Path(str(workspace_id)) / f"{uuid.uuid4()}{ALLOWED[mime]}"
    full = settings.storage_dir / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    key = rel.as_posix()
    full.write_bytes(encrypt(content, key) if encryption_enabled() else content)
    return key


def read_bytes(rel: str) -> bytes:
    """Contenu en clair d'un fichier stocké."""
    return decrypt(full_path(rel).read_bytes(), rel)


def load(rel: str) -> Blob:
    return Blob(read_bytes(rel), Path(rel).suffix.lower())


def full_path(rel: str) -> Path:
    path = (settings.storage_dir / rel).resolve()
    if settings.storage_dir.resolve() not in path.parents:
        raise ValueError("Chemin de stockage invalide")
    return path


def delete_file(rel: str) -> None:
    try:
        full_path(rel).unlink(missing_ok=True)
    except ValueError:
        pass
