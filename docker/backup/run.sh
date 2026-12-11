#!/bin/bash
# Planificateur du conteneur de sauvegarde :
#  - au démarrage, si aucune sauvegarde n'existe : sauvegarde + test de restauration immédiats ;
#  - chaque jour à BACKUP_HOUR (heure du conteneur, TZ) : sauvegarde ;
#  - le jour RESTORE_TEST_WEEKDAY (1 = lundi … 7 = dimanche) : test de restauration après la sauvegarde.
set -uo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups}"
HOUR="${BACKUP_HOUR:-2}"
TEST_DAY="${RESTORE_TEST_WEEKDAY:-7}"
mkdir -p "$BACKUP_DIR"

until pg_isready -h "${PGHOST:-db}" -U "${PGUSER:-postgres}" -q; do sleep 3; done

if ! ls -1d "$BACKUP_DIR"/2*/ >/dev/null 2>&1; then
    sleep 60  # laisse le backend appliquer les migrations et créer le compte administrateur
    backup.sh && restore-test.sh
fi

while true; do
    now="$(date +%s)"
    next="$(date -d "today $HOUR:00" +%s)"
    [ "$next" -le "$now" ] && next="$(date -d "tomorrow $HOUR:00" +%s)"
    echo "Prochaine sauvegarde : $(date -d "@$next" '+%Y-%m-%d %H:%M')"
    sleep $((next - now))
    if backup.sh && [ "$(date +%u)" = "$TEST_DAY" ]; then
        restore-test.sh
    fi
done
