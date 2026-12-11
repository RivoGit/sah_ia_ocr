#!/bin/sh
# Démarrage du conteneur : attend PostgreSQL ; si RUN_MIGRATIONS=1 (service backend uniquement) :
# migrations avec le rôle propriétaire du schéma, données de référence, puis compte administrateur initial.
set -e

python -m app.wait_for_db

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    echo "Migrations de la base (rôle propriétaire)…"
    DATABASE_URL="${MIGRATION_DATABASE_URL:-$DATABASE_URL}" alembic upgrade head
    echo "Données de référence (plans, modèles)…"
    python -m app.seed
    python -m app.bootstrap_admin
fi

exec "$@"
