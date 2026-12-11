-- Rôle applicatif dédié, NON superutilisateur : indispensable pour que la Row-Level Security
-- (isolation des données entre utilisateurs) soit réellement appliquée par PostgreSQL.
-- À exécuter une fois en tant que postgres :
--   psql -U postgres -d sahia_ocr -f backend/scripts/create_app_role.sql
-- puis remplacer le mot de passe ci-dessous et le reporter dans backend/.env (DATABASE_URL).

CREATE ROLE sahia_app LOGIN PASSWORD 'CHANGER_CE_MOT_DE_PASSE' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;

GRANT CONNECT, TEMPORARY ON DATABASE sahia_ocr TO sahia_app;
GRANT USAGE, CREATE ON SCHEMA public TO sahia_app;
-- PostgreSQL 15+ : le schéma public appartient à pg_database_owner ; le rôle doit pouvoir y créer les tables (migrations)
ALTER SCHEMA public OWNER TO sahia_app;
