#!/bin/bash
# Test de restauration de la dernière sauvegarde (ou de celle passée en argument), sans toucher à la base réelle :
#  1. contrôle des empreintes SHA-256 ;
#  2. déchiffrement + restauration de la base dans une base temporaire, contrôle du schéma et des données ;
#  3. déchiffrement de l'archive des fichiers : chaque document de la base restaurée doit y avoir son fichier.
# Résultat ajouté à $BACKUP_DIR/restore-tests.log ; code de sortie 0 si tout est bon.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
: "${BACKUP_ENCRYPTION_KEY:?BACKUP_ENCRYPTION_KEY manquante}"
export PGHOST="${PGHOST:-db}" PGUSER="${PGUSER:-postgres}"
dec() { openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_ENCRYPTION_KEY "$@"; }

src="${1:-$(ls -1d "$BACKUP_DIR"/2*/ 2>/dev/null | sort | tail -n 1)}"
src="${src%/}"
[ -n "$src" ] && [ -d "$src" ] || { echo "Aucune sauvegarde à tester" >&2; exit 1; }
name="$(basename "$src")"
tmpdb="restore_test_$(date +%s)"
tmp="$(mktemp -d)"
log() { echo "$(date -Is) $*" | tee -a "$BACKUP_DIR/restore-tests.log"; }
cleanup() { dropdb --if-exists "$tmpdb" >/dev/null 2>&1 || true; rm -rf "$tmp"; }
fail() { log "TEST DE RESTAURATION ÉCHEC $name : $*"; cleanup; exit 1; }
trap 'fail "erreur inattendue (ligne $LINENO)"' ERR

(cd "$src" && sha256sum --quiet -c SHA256SUMS) || fail "empreintes SHA-256 incorrectes"

createdb "$tmpdb"
dec -in "$src/db.dump.enc" | pg_restore --dbname="$tmpdb" --no-owner --no-privileges --exit-on-error \
    || fail "restauration de la base impossible"

q() { psql -d "$tmpdb" -tAX -c "$1"; }
version="$(q "SELECT version_num FROM alembic_version")" || fail "table alembic_version absente"
[ -n "$version" ] || fail "version du schéma absente"
plans="$(q "SELECT count(*) FROM plans")"
users="$(q "SELECT count(*) FROM users")"
docs="$(q "SELECT count(*) FROM documents")"
[ "$plans" -gt 0 ] || fail "aucun plan dans la base restaurée"
[ "$users" -gt 0 ] || fail "aucun utilisateur dans la base restaurée"

dec -in "$src/storage.tar.gz.enc" | tar -xzf - -C "$tmp" || fail "archive des fichiers illisible"
root="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
missing=0
while IFS= read -r rel; do
    rel="${rel%$'\r'}"
    [ -z "$rel" ] && continue
    [ -f "$root/$rel" ] || missing=$((missing + 1))
done < <(q "SELECT storage_path FROM documents")
files="$(find "$tmp" -type f | wc -l)"
[ "$missing" -eq 0 ] || fail "$missing fichier(s) de document absent(s) de l'archive"

trap - ERR
cleanup
log "TEST DE RESTAURATION OK $name : schéma $version, $users utilisateur(s), $docs document(s), $files fichier(s)"
