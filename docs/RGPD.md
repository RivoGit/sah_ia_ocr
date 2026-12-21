# RGPD — mise en œuvre et actions restant à faire

## Dans l'application

| Exigence | Mise en œuvre |
|---|---|
| Droit d'accès et portabilité (art. 15, 20) | « Mon compte » → *Télécharger mes données* : archive ZIP (profil, documents et fichiers d'origine, données extraites, crédits, paiements, sessions et historique de sécurité), pour toutes les organisations du compte. Un utilisateur ajouté reçoit seulement son profil et son historique. `GET /api/account/export` |
| Droit à l'effacement (art. 17) | « Mon compte » → *Supprimer mon compte* (mot de passe + saisie de SUPPRIMER) : toutes les organisations, documents, fichiers, données extraites, crédits, sessions, utilisateurs ajoutés et compte. Un utilisateur ajouté ne supprime que son compte : ses documents restent au propriétaire, sans son nom. Le journal d'audit garde la trace avec une adresse pseudonymisée. `POST /api/account/delete` |
| Limitation de la conservation (art. 5-1-e) | Purge automatique (worker, toutes les heures, `app/services/gdpr.py`) : documents au-delà de `history_days` du plan (Gratuit : 30 jours), sessions fermées > 30 jours, liens e-mail > 7 jours, tâches > 30 jours, journal d'audit > 12 mois |
| Sécurité (art. 32) | Fichiers chiffrés au repos (AES-256-GCM), RLS PostgreSQL avec rôle applicatif dédié, accès par organisation vérifié à chaque requête, sauvegardes chiffrées testées chaque semaine, sessions révocables, limitation des tentatives, journal d'audit |
| Information (art. 13) | Page `/confidentialite` (FR/EN), liée depuis l'accueil, la connexion, l'inscription et « Mon compte » |
| Pas de transfert à des tiers à la visite | Polices hébergées avec l'application (plus de Google Fonts), aucun traceur |

## OpenAI (sous-traitant, transfert hors UE)

Côté code : les requêtes sont envoyées avec `store=False` (pas de conservation dans les « stored completions »
du tableau de bord) ; seul le contenu des pages et les consignes sont transmis, jamais le nom ni l'e-mail du client.

**OCR Assistant** : messages, fichiers joints et contenu des liens envoyés par l'utilisateur sont transmis à OpenAI dans
les mêmes conditions. Rien n'est enregistré côté serveur (seuls le nombre de tokens, le coût et les crédits débités le
sont) ; la conversation reste dans l'onglet du navigateur (`sessionStorage`), effacée à la déconnexion.

**À faire par Sahaza Group (organisation OpenAI) :**

1. Accepter le **Data Processing Addendum** d'OpenAI (Paramètres de l'organisation → *Legal / Data processing addendum*).
   Il inclut les clauses contractuelles types pour le transfert vers les États-Unis.
2. Vérifier dans *Data controls* que le partage des données pour l'entraînement est **désactivé**
   (c'est le défaut pour l'API).
3. Demander la **Zero Data Retention** (ZDR) à OpenAI (commercial / support) pour supprimer la conservation de
   30 jours liée à la détection des abus. Si elle est accordée, mettre à jour la politique de confidentialité
   (section « Sous-traitants »).
4. Envisager un projet OpenAI avec **résidence des données en Europe** si l'offre est disponible pour le compte.
5. Inscrire OpenAI, Stripe, l'hébergeur et le prestataire e-mail au **registre des traitements**.

## Avant mise en production

- Faire relire `frontend/src/locales/privacy.ts` (politique de confidentialité) par la personne en charge de la
  conformité ; compléter raison sociale, adresse du siège, hébergeur et, le cas échéant, le DPO.
- Ajouter des CGU / CGV (non couvertes ici) ; y préciser que le propriétaire d'un compte est responsable des
  utilisateurs qu'il ajoute et voit tous les documents de ses organisations.
- Vérifier la durée de conservation des justificatifs de paiement imposée par la comptabilité.
