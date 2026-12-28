# Déploiement Docker

## Prérequis

- Windows : **Docker Desktop** (avec WSL 2) — https://docs.docker.com/desktop/setup/install/windows-install/
- Linux : Docker Engine + plugin Compose.

## Premier démarrage

```powershell
Copy-Item .env.example .env     # puis remplacer chaque « change-me » (secrets aléatoires)
docker compose up -d --build
```

Au premier démarrage, automatiquement :

1. PostgreSQL crée la base `sahia_ocr` et deux rôles (`docker/postgres/initdb/10-roles.sh`) :
   - `sahia_owner` : propriétaire du schéma, utilisé **uniquement** pour les migrations ;
   - `sahia_app` : utilisé par l'API et le worker, sans super-utilisateur ni `BYPASSRLS`.
     Les règles RLS isolent alors réellement les espaces de travail, même si un filtre manque dans le code.
2. Le backend applique les migrations (Alembic, rôle `sahia_owner`), les données de référence (plans, modèles),
   puis crée le **compte super-administrateur** à partir de `dev-admin.txt` (lignes `E-mail :` et `Mot de passe :`),
   monté comme secret Docker. Sans effet s'il existe déjà un super-administrateur : le mot de passe changé
   ensuite dans l'application n'est jamais écrasé. Autre fichier : `ADMIN_CREDENTIALS_FILE` dans `.env`.
3. Le service de sauvegarde fait une première sauvegarde et la teste.

| Service   | Adresse                                   |
|-----------|-------------------------------------------|
| Application | http://localhost:8080                   |
| pgAdmin   | http://localhost:5050 (identifiants `PGADMIN_EMAIL` / `PGADMIN_PASSWORD`) |
| PostgreSQL | `127.0.0.1:5433` (local uniquement)      |

Dans pgAdmin, le serveur « SAH-IA OCR (Docker) » est préconfiguré : mot de passe = `POSTGRES_PASSWORD`.

```powershell
docker compose ps                    # état des services
docker compose logs -f backend worker
docker compose down                  # arrêt (les volumes de données sont conservés)
```

## Mettre à jour l'application

```powershell
git pull
docker compose exec backup backup.sh     # sauvegarde avant mise à jour
docker compose up -d --build
```

Les images sont reconstruites ; au démarrage, le backend applique seul les nouvelles migrations et les nouveaux
modèles prêts à l'emploi. Les données (volumes) et le fichier `.env` sont conservés.

**Organisations et utilisateurs (migration `0005_organizations`)** : elle s'applique seule, sans nouvelle variable. Chaque
espace existant devient la première organisation de son compte ; abonnement, crédits et paiements sont conservés. Faire la
sauvegarde ci-dessus avant : le retour en arrière est refusé dès qu'une deuxième organisation ou un utilisateur est ajouté.
Les invitations partent par e-mail si `SMTP_HOST` est renseigné ; sinon le propriétaire transmet lui-même le lien.

**Modèles OpenAI (migration `0006_app_settings`)** : elle s'applique seule, sans nouvelle variable. Les modèles et leurs prix
se choisissent dans Administration → Vue d'ensemble. Le `worker` relit chaque jour les prix publics d'OpenAI : il doit pouvoir
joindre `developers.openai.com` (port 443), en plus de `api.openai.com`.

OCR Assistant n'ajoute aucune variable : il utilise `OPENAI_API_KEY`. Pour lire les liens envoyés par les utilisateurs,
le conteneur `backend` doit pouvoir sortir sur Internet (ports 80 et 443) ; les adresses privées, dont celles des
autres conteneurs, sont refusées par l'application. Un reverse proxy placé devant doit accepter 45 Mo par envoi et
480 s de délai de réponse, comme `frontend/nginx.conf`.

## Secrets à conserver en lieu sûr (gestionnaire de mots de passe)

- `STORAGE_ENCRYPTION_KEY` : clé AES-256 des fichiers importés. **Perdue = fichiers irrécupérables.**
- `BACKUP_ENCRYPTION_KEY` : clé des sauvegardes. **Perdue = sauvegardes inutilisables.**
- `POSTGRES_PASSWORD`, `DB_OWNER_PASSWORD`, `DB_APP_PASSWORD`, `JWT_SECRET`, `PGADMIN_PASSWORD`.

Garder ces clés **à part** des sauvegardes (une sauvegarde volée sans la clé reste illisible).

## Sauvegardes

Service `backup` (`docker/backup/`) :

- chaque jour à `BACKUP_HOUR` : base (`pg_dump`) + fichiers stockés, chiffrés (AES-256, OpenSSL/PBKDF2),
  dans `BACKUP_PATH` (par défaut `./backups/AAAAMMJJ-HHMMSS/`), avec empreintes SHA-256 ;
- rétention `BACKUP_RETENTION_DAYS` jours (les 3 dernières sont toujours gardées) ;
- chaque semaine (`RESTORE_TEST_WEEKDAY`, 7 = dimanche) : **test de restauration** automatique — empreintes,
  restauration complète de la base dans une base temporaire, contrôle du schéma et des données,
  présence du fichier de chaque document dans l'archive. Résultats : `backups/restore-tests.log`.

Copier régulièrement `BACKUP_PATH` hors de la machine (autre serveur, stockage objet).

```powershell
docker compose exec backup backup.sh          # sauvegarde immédiate
docker compose exec backup restore-test.sh    # test de restauration de la dernière sauvegarde
Get-Content backups\restore-tests.log -Tail 5
```

### Restauration réelle (incident)

```bash
docker compose stop backend worker frontend
B=backups/AAAAMMJJ-HHMMSS
# base
docker compose exec -T backup sh -c 'openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_ENCRYPTION_KEY' < $B/db.dump.enc > /tmp/db.dump
docker compose exec -T db dropdb -U postgres sahia_ocr
docker compose exec -T db createdb -U postgres -O sahia_owner sahia_ocr
docker compose exec -T db pg_restore -U postgres -d sahia_ocr --exit-on-error < /tmp/db.dump
# fichiers
docker compose run --rm -T --entrypoint sh -v sahia-ocr_storage:/data/storage backup -c \
  'rm -rf /data/storage/* && openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_ENCRYPTION_KEY | tar -xzf - -C /data' < $B/storage.tar.gz.enc
docker compose start backend worker frontend
```

(Le volume des fichiers est monté en lecture seule dans le service `backup` ; la commande `run` ci-dessus le remonte en écriture.)

## Données du poste de développement

La base Docker est neuve : les comptes et documents de la base locale (`localhost:5432`) ne sont pas repris.
Pour les migrer : `pg_dump` de la base locale puis `pg_restore` dans le conteneur (comme ci-dessus), et
copie du dossier `storage/` dans le volume, suivie de `docker compose exec backend python -m app.encrypt_storage`.

## HTTPS

En production, placer un reverse proxy TLS (Caddy, Traefik, Nginx + Let's Encrypt) devant le port 8080 et
renseigner `APP_URL=https://…`. Le cookie de session est `Secure` hors développement : sans HTTPS, la connexion
ne fonctionne que via `http://localhost`.

## Chiffrement d'un stockage existant

Après activation de `STORAGE_ENCRYPTION_KEY` sur des fichiers importés auparavant en clair :

```powershell
docker compose exec backend python -m app.encrypt_storage --dry-run
docker compose exec backend python -m app.encrypt_storage
```
