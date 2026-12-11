#!/bin/bash
# Sauvegarde chiffrée : base (pg_dump, format custom) + fichiers stockés (tar.gz), AES-256 (OpenSSL, PBKDF2).
# Un dossier par sauvegarde : $BACKUP_DIR/AAAAMMJJ-HHMMSS/{db.dump.enc, storage.tar.gz.enc, SHA256SUMS}
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
STORAGE_DIR="${STORAGE_DIR:-/data/storage}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
: "${BACKUP_ENCRYPTION_KEY:?BACKUP_ENCRYPTION_KEY manquante}"
export PGHOST="${PGHOST:-db}" PGUSER="${PGUSER:-postgres}" PGDATABASE="${PGDATABASE:-sahia_ocr}"

enc() { openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BACKUP_ENCRYPTION_KEY "$@"; }

stamp="$(date +%Y%m%d-%H%M%S)"
work="$BACKUP_DIR/.$stamp.partial"
mkdir -p "$work"
trap 'rm -rf "$work"' ERR

pg_dump --format=custom --compress=6 | enc -out "$work/db.dump.enc"
tar -C "$(dirname "$STORAGE_DIR")" -czf - "$(basename "$STORAGE_DIR")" | enc -out "$work/storage.tar.gz.enc"
(cd "$work" && sha256sum db.dump.enc storage.tar.gz.enc > SHA256SUMS)
mv "$work" "$BACKUP_DIR/$stamp"  # dossier complet uniquement : une sauvegarde interrompue n'est jamais retenue
trap - ERR

size="$(du -sh "$BACKUP_DIR/$stamp" | cut -f1)"
echo "$(date -Is) SAUVEGARDE OK $stamp ($size)" | tee -a "$BACKUP_DIR/backups.log"

# rétention : sauvegardes complètes plus anciennes que RETENTION_DAYS, en gardant toujours les 3 dernières
ls -1d "$BACKUP_DIR"/2*/ 2>/dev/null | sort | head -n -3 | while read -r d; do
    if [ -n "$(find "$d" -maxdepth 0 -mtime +"$RETENTION_DAYS")" ]; then
        rm -rf "$d" && echo "$(date -Is) suppression de l'ancienne sauvegarde $(basename "$d")" >> "$BACKUP_DIR/backups.log"
    fi
done
