# SAH-IA OCR

OCR intelligente multi-documents : l'utilisateur choisit les données à extraire, l'IA (OpenAI) extrait, contrôle et livre les données en tableau, Excel, CSV ou JSON. Facturation à l'usage par crédits, abonnements et packs.

**Stack** : React 18 + Vite + TypeScript + Tailwind · FastAPI · PostgreSQL 18 · OpenAI · Stripe — sans Redis. Développement local sans Docker, déploiement avec Docker Compose.

Proposition produit complète : [docs/PROPOSITION.md](docs/PROPOSITION.md)

## Docker (déploiement)

```powershell
Copy-Item .env.example .env   # remplacer chaque « change-me »
docker compose up -d --build
```

Application http://localhost:8080 · pgAdmin http://localhost:5050. Base, rôles PostgreSQL dédiés, migrations, compte
super-administrateur (depuis `dev-admin.txt`) et sauvegardes chiffrées testées sont mis en place automatiquement :
voir [docs/DOCKER.md](docs/DOCKER.md). Conformité RGPD : [docs/RGPD.md](docs/RGPD.md).

## Structure

```
backend/   API FastAPI + worker de traitements (file d'attente PostgreSQL)
  app/api/            routes : auth, documents, templates, data/exports, billing, dashboard
  app/services/ocr/   lecture PDF/images, extraction OpenAI, normalisation, contrôles
  app/services/       crédits (registre), facturation (Stripe / simulé), exports, stockage
  alembic/            migrations (dont la Row-Level Security)
frontend/  application React (thème Sahaza Group)
storage/   fichiers importés, chiffrés (AES-256-GCM) si STORAGE_ENCRYPTION_KEY (hors Git)
docker/    PostgreSQL (rôles), pgAdmin, service de sauvegarde
samples/   documents d'exemple
```

## Installation (Windows, une seule fois)

1. **Base de données** — la base `sahia_ocr` existe. Créer le rôle applicatif (recommandé, sinon la RLS est contournée par un superutilisateur) en adaptant le mot de passe dans le script :

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d sahia_ocr -f backend\scripts\create_app_role.sql
```

2. **Configuration** — compléter `backend/.env` (modèle : `backend/.env.example`) : `DATABASE_URL`, `OPENAI_API_KEY`. Sans `STRIPE_SECRET_KEY`, les paiements sont simulés (mode test).

3. **Dépendances**

```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt; cd ..
```

```powershell
cd frontend; npm install; cd ..
```

4. **Tables + données de référence** (plans, 9 modèles d'extraction)

```powershell
cd backend; .\.venv\Scripts\alembic upgrade head; .\.venv\Scripts\python -m app.seed; cd ..
```

`app.seed` n'ajoute que les plans et modèles manquants ; `--force` réécrit aussi ceux modifiés depuis l'administration.

5. **Compte super-administrateur** (le mot de passe est demandé dans le terminal)

```powershell
cd backend; .\.venv\Scripts\python -m app.create_admin vous@sahaza-group.com --name "Votre nom"; cd ..
```

Options : `--plan business` (défaut), `--credits 10000` (crédits de développement, défaut), `--reset-password` pour un compte existant.
Le menu **Administration** apparaît ensuite dans la barre latérale : vue d'ensemble (revenus, coût OpenAI, échecs),
utilisateurs (crédits, plan, désactivation, mot de passe), tous les documents, plans & tarifs, modèles système, paiements.

## Lancer (3 terminaux)

```powershell
cd backend; .\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

```powershell
cd backend; .\.venv\Scripts\python -m app.worker
```

```powershell
cd frontend; npm run dev
```

Application : http://localhost:5173 · Documentation API : http://localhost:8000/api/docs

## Stripe (quand le compte est prêt)

1. Renseigner `STRIPE_SECRET_KEY` (clé de test `sk_test_…`) : les produits et prix sont créés automatiquement au premier achat.
2. Webhook local avec la CLI Stripe, puis copier le secret `whsec_…` dans `STRIPE_WEBHOOK_SECRET` :

```powershell
stripe listen --forward-to localhost:8000/api/billing/webhook/stripe
```

3. Activer le portail client dans le tableau de bord Stripe (Paramètres → Billing → Customer portal).

## Crédits

| Action | Crédits |
|---|---|
| Page PDF à texte natif | 1 / page |
| Page scannée ou photo | 2 / page |
| Tableau de lignes | +1 / page |
| Mode Précis | × 2 |
| OCR Assistant (plans Pro et Business) | 2 / message, +1 / fichier ou lien |
| Classification, contrôles, révision, exports | gratuit |
| Échec du traitement | non débité |

Les crédits sont **réservés** à l'import, **débités au coût réel** en fin de traitement, **libérés** en cas d'échec. Registre en ajout seul (`credit_ledger`). Le compte d'un super-administrateur (organisations et utilisateurs compris) est **illimité** : sa consommation est suivie sans être débitée. Le coût OpenAI réel de chaque traitement est enregistré dans `llm_usage`.

## OCR Assistant

Chat flottant qui conçoit un modèle à partir d'une consigne, d'une capture, d'un PDF, d'un tableur (xlsx, csv), d'un
document Word ou d'un lien (page web, fichier, Google Sheets / Docs / Drive partagé par lien). Il propose le modèle ;
l'utilisateur le crée d'un clic, l'ajuste, ou demande une modification.

- Accès : option « OCR Assistant » du plan (Administration → Plans), active pour Pro et Business.
- Crédits : réservés à l'envoi, débités seulement si une réponse est rendue (`app/services/credits.py`).
- Liens : adresses publiques uniquement, 10 Mo et 25 s maximum (`app/services/assistant/links.py`).
- IA : modèle « OCR Assistant » de l'administration (voir ci-dessous) ; coût réel dans `llm_usage` (`purpose = assistant`).

## Modèles OpenAI

Administration → Vue d'ensemble → **Choisir les modèles** : un modèle pour le mode Rapide (et la détection du type de
document), un pour le mode Précis, un pour OCR Assistant, avec leurs prix par million de tokens. Un nouveau modèle est
essayé pour de vrai avant l'enregistrement (`probe` dans `app/services/ocr/llm.py`) ; l'API et le worker l'utilisent ensuite
sans redémarrage. Le choix est gardé en base (`app_settings`) et remplace alors les variables `OPENAI_MODEL_*` et
`OPENAI_PRICE_*` de `.env`, qui ne servent que de valeurs de départ. La clé reste dans `.env`.

Les prix suivent OpenAI automatiquement (`app/services/ai_prices.py`) : le worker relit chaque jour la version texte de la
[page officielle des prix](https://developers.openai.com/api/docs/pricing) (niveau Standard) et les garde en base. Un nouveau prix
s'applique aux traitements suivants, les coûts déjà enregistrés ne changent pas, et le journal d'audit note tout changement qui
touche un modèle en service. Un bandeau latéral, visible des seuls administrateurs, montre alors l'ancien et le nouveau prix avec
un lien vers les abonnements, jusqu'à ce que l'un d'eux le masque. Si la page est injoignable ou change de forme, les derniers prix connus restent utilisés,
l'administration l'affiche et un nouvel essai a lieu chaque heure. Dans la même fenêtre : « Relire les prix » les relit
tout de suite, et décocher le suivi permet de les saisir à la main. Les crédits demandés aux clients ne changent jamais seuls.

## Organisations et utilisateurs (plans Pro et Business)

La personne qui s'inscrit est **propriétaire** du compte : abonnement, crédits et paiements lui appartiennent. Elle crée
autant d'organisations qu'elle veut et ajoute des utilisateurs, propriétaire compris : **3** avec Pro, **5** avec Business.

- Chaque organisation a ses documents, données et modèles ; un utilisateur ne voit que celles cochées pour lui.
- Les crédits sont communs au compte, avec le détail par organisation et par utilisateur dans l'historique.
- Invitation : lien valable 7 jours, à usage unique, envoyé par e-mail ; sans `SMTP_HOST`, le propriétaire copie le lien.
  L'utilisateur choisit son mot de passe. Une adresse e-mail = un seul compte.
- Limites : option « Organisations et utilisateurs » et nombre d'utilisateurs du plan (Administration → Plans).
- Passage à un plan inférieur : utilisateurs en trop bloqués, organisations en plus en lecture seule, rien n'est supprimé.
- API : l'en-tête `X-Organization-Id` choisit l'organisation ; l'accès est vérifié à chaque requête (`app/api/deps.py`).
  En base : `accounts` (client) → `workspaces` (organisations), `account_members`, `workspace_members`.

## Tests

```powershell
cd backend; .\.venv\Scripts\python -m pytest -q
```
