#!/bin/bash
# Exécuté une seule fois, à la création du volume de données PostgreSQL.
# Deux rôles sans super-utilisateur ni BYPASSRLS :
#   sahia_owner : propriétaire du schéma, utilisé uniquement pour les migrations (Alembic) ;
#   sahia_app   : utilisé par l'API et le worker ; lecture/écriture des données, soumis aux règles RLS
#                 (isolation des espaces de travail garantie par la base, même en cas d'oubli de filtre dans le code).
set -euo pipefail

: "${DB_OWNER_PASSWORD:?DB_OWNER_PASSWORD manquant}"
: "${DB_APP_PASSWORD:?DB_APP_PASSWORD manquant}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v owner_pw="$DB_OWNER_PASSWORD" -v app_pw="$DB_APP_PASSWORD" <<'EOSQL'
CREATE ROLE sahia_owner LOGIN PASSWORD :'owner_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE sahia_app   LOGIN PASSWORD :'app_pw'   NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

SELECT format('ALTER DATABASE %I OWNER TO sahia_owner', current_database()) \gexec
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO sahia_app', current_database()) \gexec

ALTER SCHEMA public OWNER TO sahia_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO sahia_app;

-- tables et séquences créées ensuite par les migrations : données accessibles à l'application, pas la structure
ALTER DEFAULT PRIVILEGES FOR ROLE sahia_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sahia_app;
ALTER DEFAULT PRIVILEGES FOR ROLE sahia_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO sahia_app;
EOSQL

echo "Rôles sahia_owner (migrations) et sahia_app (application) créés."
