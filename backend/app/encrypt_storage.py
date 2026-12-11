"""Chiffre les fichiers stockés encore en clair (après activation de STORAGE_ENCRYPTION_KEY).

Usage : python -m app.encrypt_storage [--dry-run]
Idempotent : les fichiers déjà chiffrés sont ignorés. Chaque fichier est réécrit de façon atomique.
"""
import argparse
import os
import sys

from sqlalchemy import select

from app.core.database import system_session
from app.models import Document
from app.services import storage


def main() -> int:
    parser = argparse.ArgumentParser(description="Chiffrer les fichiers stockés en clair")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not storage.encryption_enabled():
        print("STORAGE_ENCRYPTION_KEY absente : rien à faire.")
        return 1
    db = system_session()
    done = skipped = missing = 0
    try:
        for rel in db.scalars(select(Document.storage_path)):
            path = storage.full_path(rel)
            if not path.exists():
                missing += 1
                continue
            raw = path.read_bytes()
            if storage.is_encrypted(raw):
                skipped += 1
                continue
            if not args.dry_run:
                tmp = path.with_suffix(path.suffix + ".tmp")
                tmp.write_bytes(storage.encrypt(raw, rel))
                os.replace(tmp, path)
            done += 1
    finally:
        db.close()
    verb = "à chiffrer" if args.dry_run else "chiffrés"
    print(f"{done} fichier(s) {verb}, {skipped} déjà chiffré(s), {missing} introuvable(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
