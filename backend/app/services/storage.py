import re
import uuid
from pathlib import Path

from app.core.config import settings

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
    full.write_bytes(content)
    return rel.as_posix()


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
