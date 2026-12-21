# SAH-IA OCR — Proposition produit & technique

> Statut : **à valider**. Rien n'est encore créé dans le code.
> Stack : React (Vite + TypeScript) · FastAPI · PostgreSQL 18 (déjà installé sur le poste) · OpenAI · sans Docker.

---

## 1. Vision

Une plateforme SaaS qui transforme **n'importe quel document** (PDF natif, scan, photo) en **données structurées fiables**, selon des champs que l'utilisateur choisit, avec révision humaine, tableau de visualisation, exports et facturation à l'usage par crédits.

Ton workflow n8n « Grand Livre » devient ici **un modèle parmi d'autres** : le même principe (prompt strict + schéma JSON + température 0), mais généralisé, multi-utilisateurs, vérifié et facturé.

### Ce que j'ai tiré de tes échantillons
- Le PDF Grand Livre a une **couche texte native** (9 pages, texte extractible). Envoyer l'image à un modèle vision n'est pas nécessaire : on extrait le texte localement (gratuit) et on n'envoie que le texte au LLM → **3 à 10 fois moins cher**, et plus précis sur les montants.
- Le prompt n8n gère le risque principal : **montants décalés d'une colonne**. On le garde et on ajoute une **vérification automatique** (somme débits/crédits, totaux auxiliaires) pour marquer « À vérifier » au lieu de faire confiance aveuglément.
- Un grand livre peut dépasser la taille de réponse d'un modèle → **découpage par lots de pages** puis fusion.

---

## 2. Fonctionnalités (tes idées, optimisées)

### 2.1 OCR intelligente avec choix des données
Pipeline en 6 étapes, chacune visible dans l'interface :

| Étape | Ce qui se passe | Coût LLM |
|---|---|---|
| 1. Ingestion | PDF, JPG, PNG, TIFF, WEBP, import multiple / ZIP | — |
| 2. Pré-analyse | Nombre de pages, détection texte natif vs scan (PyMuPDF), rotation, qualité | gratuit |
| 3. Classification | Type détecté : facture, reçu, relevé bancaire, grand livre, bon de livraison, CNI, contrat… | très faible |
| 4. Extraction | Selon le **modèle** choisi → OpenAI Structured Outputs (schéma JSON strict) ; texte natif = mode texte, scan = mode vision | principal |
| 5. Validation | Confiance par champ, règles (totaux = somme des lignes, formats date/IBAN/NIF/TVA, débit ≠ crédit), drapeau « À vérifier » | gratuit |
| 6. Révision | Document à gauche, données à droite, clic sur un champ = surlignage dans le document, correction, validation | — |

**Les modèles d'extraction (cœur du produit)**
- **Modèles prêts** : Facture, Reçu/Ticket, Relevé bancaire, Grand livre (repris de ton n8n), Bon de commande, Bulletin de paie, Pièce d'identité, Contrat, CV.
- **Modèle personnalisé** : l'utilisateur ajoute ses champs (nom, type : texte / nombre / montant / date / booléen / liste / **tableau de lignes**, description, obligatoire).
- **Modèle généré par l'IA** : l'utilisateur décrit en français « je veux le fournisseur, la date, le total TTC et chaque ligne d'article » → l'IA propose le schéma, l'utilisateur ajuste.
- **Mode auto** : pas de modèle choisi → l'IA détecte le type et propose les champs pertinents.
- Deux qualités : **Rapide** (modèle économique) et **Précis** (modèle supérieur + double passage de vérification).

### 2.2 Tableau de visualisation
- Grille type tableur (TanStack Table) : colonnes dynamiques selon le modèle, tri, filtres, recherche, édition inline, sous-tableau pour les lignes (articles, écritures).
- Badges de confiance (vert / orange / « À vérifier »), totaux de colonnes automatiques.
- Regroupement par **lot** (un upload multiple = un lot) et par modèle.
- **Tableau de bord** : documents traités, crédits consommés dans le temps, répartition par type, taux de champs à vérifier, temps moyen de traitement.

### 2.3 Exports
- **MVP** : CSV, Excel (.xlsx mis en forme, un onglet par modèle + onglet lignes), JSON.
- **Phase 2** : XML, rapport PDF, Google Sheets (comme ton n8n), webhook, API.
- **Phase 3** : formats comptables (FEC, import Sage/Ciel…).
- Les exports sont **gratuits** (on facture l'extraction, pas la récupération de ses propres données).

### 2.4 Multi-utilisateurs et isolation des données
- Chaque utilisateur a un **espace de travail** (workspace). Toutes les tables métier portent `workspace_id`.
- Double protection : filtre systématique dans la couche d'accès FastAPI **+ Row-Level Security PostgreSQL** (même un bug de requête ne peut pas exposer les données d'un autre).
- Fichiers stockés sous `storage/<workspace_id>/<uuid>`, servis uniquement via l'API avec contrôle d'accès (jamais d'URL publique).
- Plans Pro et Business : organisations illimitées, 3 ou 5 utilisateurs, rôles Propriétaire et Utilisateur (voir README).
- Back-office **super-admin** (toi) : utilisateurs, plans, ajustements de crédits, coût OpenAI réel vs revenus.

### 2.5 Chatbot assistant (phase 2)
Deux usages dans un même panneau :
1. **Aide produit** : « comment créer un modèle ? », « pourquoi ce champ est à vérifier ? ».
2. **Discuter avec ses données** : « total des débits du compte 401 ? », « quelles factures dépassent 1 000 € en octobre ? » — l'IA interroge **uniquement les données du workspace** via des outils contrôlés (pas d'accès SQL libre). Facturé en crédits.

### 2.6 Autres idées issues de la veille
- **API publique + clés API + webhooks** (plan Pro+) : c'est ce qui fait la valeur des concurrents (Nanonets, Parseur, Mindee).
- Alertes e-mail : traitement terminé, crédits < 20 %, renouvellement.
- Rétention configurable (suppression auto des fichiers source après X jours) + journal d'audit → argument RGPD.
- Détection de langue (FR / MG / EN).
- Plus tard : import par e-mail (adresse dédiée par workspace), dossier surveillé, parrainage (crédits bonus), 2FA.

---

## 3. Système de crédits et abonnements

### 3.1 Ce que fait le marché
- **n8n** facture par **exécution de workflow**, quelle que soit sa complexité (Starter ~2 500 exécutions/mois ~20 €, Pro ~10 000, réduction ~17 % en annuel), avec des crédits IA séparés.
- **OCR / IDP** : facturation **par page en crédits**, avec un coût qui varie selon la complexité (LandingAI : 0,5 à 1 crédit/page, et un schéma plus long coûte plus ; Extend : 3 crédits/page d'extraction + 2 de parsing). Les petites équipes paient en général 9 à 99 $/mois pour 100 à 1 500 pages.
- Conclusion : **le crédit par page, pondéré par la difficulté**, est le standard. Plus juste que l'exécution n8n pour de l'OCR (1 page ≠ 50 pages).

### 3.2 Grille proposée (à ajuster après mesure des coûts réels)

| Action | Crédits |
|---|---|
| Page à texte natif (mode Rapide) | 1 / page |
| Page scannée / photo (vision) | 2 / page |
| Mode Précis (double vérification) | × 2 |
| Extraction de tableaux de lignes | + 1 / page |
| Génération de modèle par l'IA | 1 |
| Message au chatbot | 1 |
| Pré-analyse, classification, exports, révision | gratuit |
| Échec du traitement | **remboursé automatiquement** |

Exemple : ton Grand Livre de 9 pages, texte natif, avec lignes = 9 × (1 + 1) = **18 crédits**.

### 3.3 Plans (EUR, indicatifs)

| Plan | Prix/mois | Crédits/mois | Inclus |
|---|---|---|---|
| Gratuit | 0 € | 50 | 1 utilisateur, modèles prêts, CSV/Excel, historique 30 j |
| Starter | 15 € | 500 | Modèles personnalisés, tous exports MVP |
| Pro | 39 € | 2 000 | Modèle IA, chatbot, API + webhooks, mode Précis |
| Business | 99 € | 6 000 | 5 sièges, rôles, Google Sheets, support prioritaire |
| Entreprise | sur devis | sur mesure | SLA, rétention dédiée |

- **Annuel : -17 %** (comme n8n).
- **Packs de recharge** (valables 12 mois) : 500 = 12 € · 2 000 = 40 € · 10 000 = 150 €.
- Ordre de consommation : crédits du mois d'abord (ils expirent au renouvellement), puis packs.

### 3.4 Fonctionnement technique (registre interne)
- Table **`credit_ledger`** en ajout seul (jamais de modification) : `+` attribution mensuelle, pack, bonus, remboursement ; `−` consommation. Le solde = somme des lignes → audit complet.
- **Réservation** avant traitement (estimation selon pages/mode) → **règlement** du coût réel à la fin → **libération** en cas d'échec. Impossible de passer en négatif, même avec plusieurs traitements en parallèle (verrou PostgreSQL).
- Chaque traitement enregistre les **tokens OpenAI réels et leur coût** → tableau de marge dans le back-office pour ajuster la grille.
- Choix volontaire : **le registre de crédits reste chez nous**, pas dans Stripe. Stripe ne gère que l'argent (abonnements, achats). Les crédits Stripe ne s'appliquent qu'aux prix mesurés et Stripe oriente désormais les nouveaux projets à l'usage vers Metronome : trop lourd pour nous, et notre registre fonctionne en temps réel quel que soit le moyen de paiement.

---

## 4. Paiements

- **Mastercard / Visa / Amex** ne sont pas des prestataires à intégrer : ce sont des réseaux de cartes, acceptés **via Stripe** (et via PayPal).
- **Stripe** : Checkout (abonnements + packs), portail client (changer de plan, factures, carte), webhooks → crédits attribués automatiquement.
- **PayPal** : Subscriptions API + Orders API (packs).
- Architecture **`PaymentProvider`** commune → ajouter un moyen de paiement = un nouvel adaptateur.
- Développement entièrement en **mode test** (clés de test, cartes de test).

> ⚠️ **Point important — Madagascar** : d'après mes recherches, Stripe n'ouvre pas de compte marchand à une entité malgache ; il faut une société dans un pays supporté (ex. France). PayPal fonctionne à Madagascar mais avec une adoption limitée. Pour le marché local, **MVola** (plus de 10 millions d'utilisateurs, API développeurs conforme GSMA), Orange Money et Airtel Money sont les moyens de paiement réellement utilisés → je propose de les prévoir en phase 3 grâce à l'adaptateur.

---

## 5. Identité visuelle (reprise de sahaza-group.com)

Relevé directement sur le site :

| Jeton | Valeur | Usage |
|---|---|---|
| `--brand` | `#9a1d21` | Bordeaux principal, boutons, liens |
| `--brand-700` | `#74161a` | Survol / états actifs |
| `--brand-300` | `#e7b4b1` | Fonds doux, sélections |
| `--flare` | `#c42d27` | Accents, alertes |
| `--star` | `#e9a81f` | Or : badges, crédits, « Pro » |
| `--ink` | `#1b1012` | Titres, fond du mode sombre |
| `--ink-soft` | `#3c2c2e` | Texte courant |
| `--muted` | `#6a585a` | Texte secondaire |
| `--line` | `#ece2de` | Bordures |
| surface chaude | `#f6eeec` | Fonds de cartes / sidebar |

- **Typographies** : *Fraunces* (titres, graisse 300–400, élégant et léger) + *Barlow* (texte, graisse 300–400 → le côté « fin, léger, attirant » demandé). Rayons 9 / 14 / 22 px, ombres douces, courbes d'animation du site.
- **Mode clair + mode sombre** (le site utilise déjà une palette sombre `ink`).
- **Logo** : le site utilise `logo-group.svg` (Sahaza Group). Je propose un **logo produit** dérivé : monogramme « S » sur carré bordeaux arrondi (comme le favicon du site) + mot-symbole « SAH-IA OCR » en Fraunces fin, et la mention « by Sahaza Group » avec le logo officiel en pied de page et sur la page de connexion.

---

## 6. Architecture technique

```
SAH-IA OCR/
├── backend/                 FastAPI
│   ├── app/
│   │   ├── api/             routes : auth, documents, templates, extractions, exports, billing, chat, admin
│   │   ├── core/            config (.env), sécurité JWT, RLS, logs
│   │   ├── models/          SQLAlchemy 2
│   │   ├── schemas/         Pydantic v2
│   │   ├── services/
│   │   │   ├── ocr/         preanalysis, classifier, extractor, validator, chunker
│   │   │   ├── llm/         client OpenAI, prompts, suivi des tokens
│   │   │   ├── credits/     ledger, reserve/settle/release
│   │   │   ├── billing/     PaymentProvider, stripe, paypal
│   │   │   └── exports/     csv, xlsx, json
│   │   └── worker.py        worker de traitements (file d'attente PostgreSQL)
│   ├── alembic/             migrations
│   └── tests/
├── frontend/                React + Vite + TypeScript
│   └── src/  pages, components, theme (jetons Sahaza), api, hooks
├── storage/                 fichiers uploadés (hors Git)
├── samples/                 tes échantillons = jeux de test
└── docs/
```

**Choix clés**
- **Sans Docker et sans Redis** : la file de traitements est une table PostgreSQL (`SELECT … FOR UPDATE SKIP LOCKED`) lue par un **process worker** séparé. Zéro infrastructure en plus, robuste, migrable vers Celery/Redis plus tard.
- **Backend** : FastAPI, SQLAlchemy 2 (async) + Alembic, Pydantic v2, JWT (access court + refresh en cookie httpOnly), mots de passe Argon2, PyMuPDF (rendu des pages sans poppler), pdfplumber, openpyxl, SDK OpenAI, SDK Stripe.
- **Frontend** : React 18 + TypeScript, Vite, Tailwind CSS avec les jetons Sahaza, composants shadcn/ui, TanStack Query + TanStack Table, React Router, Recharts, react-pdf (visionneuse avec surlignage).
- **Modèles OpenAI** configurables dans `.env` (`OPENAI_MODEL_FAST`, `OPENAI_MODEL_ACCURATE`) : on choisit selon la grille tarifaire OpenAI du moment et on mesure sur tes documents, sans rien figer dans le code.
- Mise à jour en direct de la progression (polling léger, SSE plus tard).

**Modèle de données (principales tables)**
`users` · `workspaces` · `workspace_members` · `plans` · `subscriptions` · `credit_ledger` · `credit_reservations` · `payments` · `documents` · `document_pages` · `batches` · `templates` · `template_fields` · `jobs` · `extractions` · `extraction_fields` (valeur, confiance, position dans la page, corrigé oui/non) · `exports` · `api_keys` · `chat_conversations` · `chat_messages` · `audit_logs` · `llm_usage`.

---

## 7. Feuille de route

**Phase 1 — MVP (à construire en premier)**
1. Socle : structure, config, base PostgreSQL, migrations, thème Sahaza, mises en page.
2. Authentification + workspaces + isolation RLS.
3. Upload, pré-analyse, worker, extraction OpenAI (texte + vision), découpage des gros documents.
4. Modèles prêts (dont Grand Livre) + modèles personnalisés.
5. Écran de révision document / données.
6. Tableau de données + tableau de bord.
7. Exports CSV / Excel / JSON.
8. Registre de crédits + plans + Stripe en mode test (abonnements + packs).
9. Tests avec tes échantillons.

**Phase 2** : PayPal, chatbot, modèle généré par l'IA, API publique + clés + webhooks, équipes et rôles, Google Sheets, back-office admin complet, e-mails.

**Phase 3** : MVola / Orange Money / Airtel Money, import par e-mail, exports comptables, parrainage, 2FA.

---

## 8. Points à valider

1. **Paiements** : as-tu (ou auras-tu) une entité dans un pays supporté par Stripe ? On développe de toute façon en mode test.
2. **Devise** : EUR, USD ou MGA (ou plusieurs) ?
3. **Grille de crédits et plans** : OK comme base ?
4. **Équipes** : workspace individuel seulement au MVP (équipes en phase 2), d'accord ?
5. **Logo** : ai-je ton accord pour télécharger `logo-group.svg` depuis sahaza-group.com afin de l'intégrer ?
6. **Périmètre du MVP** : la phase 1 ci-dessus te convient-elle ?

---

### Sources
- [n8n — Plans](https://n8n.io/plans) · [Activepieces — n8n pricing 2026](https://www.activepieces.com/blog/n8n-pricing-2026-plans-free-tier-costs-explained) · [Jetadmin — n8n pricing](https://www.jetadmin.io/blog/n8n-pricing/)
- [LandingAI — tarification ADE](https://landing.ai/blog/agentic-document-extraction-pricing-core-concepts) · [Extend — fonctionnement des crédits](https://docs.extend.ai/general/how-credits-work) · [ImageToTable — prix de l'extraction 2026](https://imagetotable.ai/blog/document-extraction-pricing-breakdown-2026) · [Parseur — prix IDP 2026](https://parseur.com/blog/idp-pricing) · [Mindee — tarifs](https://mindee.com/pricing)
- [Stripe — modèle à crédits](https://docs.stripe.com/billing/subscriptions/usage-based/use-cases/credits-based-pricing-model) · [Stripe — billing credits](https://docs.stripe.com/billing/subscriptions/usage-based/billing-credits)
- [OpenAI — tarifs API](https://developers.openai.com/api/docs/pricing) · [OpenAI Community — entrée PDF dans l'API](https://community.openai.com/t/direct-pdf-file-input-now-supported-in-the-api/1146647) · [OpenAI Community — PDF tronqués](https://community.openai.com/t/pdf-files-being-cut-off-in-responses-api/1299800)
- [Doola — Stripe et Madagascar](https://www.doola.com/?p=25052) · [GSMA — MVola](https://www.gsma.com/solutions-and-impact/connectivity-for-good/mobile-for-development/uncategorized/mvola-madagascar-a-case-study-for-the-gsma-mobile-money-api-and-open-platforms/) · [Xsolla — MVola](https://xsolla.com/blog/xsolla-mvola-integration-madagascar-payments) · [PayAtlas — Madagascar](https://payatlas.com/countries/madagascar-mg)
