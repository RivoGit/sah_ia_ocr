"""Multilingue FR / EN côté API.

La langue de chaque requête vient de l'en-tête Accept-Language (envoyé par l'interface) ; le français reste
la langue de référence : les textes sont écrits en français dans le code et en base, et tr() renvoie leur
traduction anglaise quand la requête est en anglais.

Traduit à l'affichage : messages d'erreur, statuts, contrôles, historique des crédits, modèles système et
plans (nom, description, libellés). Jamais traduit : les données extraites des documents, les modèles
personnalisés des clients, les consignes envoyées à l'IA, et les écrans d'administration (données sources).
"""
import contextvars
import re

LANGS = ("fr", "en")
_lang: contextvars.ContextVar[str] = contextvars.ContextVar("lang", default="fr")


def get_lang() -> str:
    return _lang.get()


def set_lang(lang: str) -> contextvars.Token:
    return _lang.set(lang if lang in LANGS else "fr")


def parse_accept_language(header: str | None) -> str:
    """Première langue reconnue de l'en-tête (« en-GB,en;q=0.9,fr;q=0.8 » -> en). Défaut : fr."""
    for part in (header or "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in LANGS:
            return code
    return "fr"


class LanguageMiddleware:
    """Middleware ASGI : fixe la langue de la requête (Accept-Language ou ?lang=fr|en)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        lang = parse_accept_language(headers.get(b"accept-language", b"").decode("latin-1"))
        query = scope.get("query_string", b"").decode("latin-1")
        m = re.search(r"(?:^|&)lang=(fr|en)(?:&|$)", query)
        if m:
            lang = m.group(1)
        token = set_lang(lang)
        try:
            await self.app(scope, receive, send)
        finally:
            _lang.reset(token)


# ---------------------------------------------------------------- textes fixes

EN: dict[str, str] = {
    # statuts des documents
    "Importé": "Uploaded",
    "En file d'attente": "Queued",
    "En cours": "Processing",
    "À vérifier": "To review",
    "Validé": "Validated",
    "Échec": "Failed",
    "Crédits insuffisants": "Insufficient credits",
    # erreurs de l'API
    "50 fichiers maximum par envoi": "50 files maximum per upload",
    "Aucun espace de travail": "No workspace",
    "Réservé au propriétaire du compte": "Reserved for the account owner",
    "Organisation introuvable": "Organization not found",
    "Aucune organisation ne vous a été attribuée : contactez le propriétaire du compte": "No organization has been assigned to you: contact the account owner",
    "Cette organisation est en lecture seule : les organisations supplémentaires demandent le plan Pro": "This organization is read-only: additional organizations require the Pro plan",
    "Le plan de votre organisation ne comprend plus d'utilisateurs supplémentaires : contactez le propriétaire du compte": "Your organization's plan no longer includes additional users: contact the account owner",
    "Le nombre d'utilisateurs du plan est dépassé : contactez le propriétaire du compte": "The plan's number of users has been exceeded: contact the account owner",
    "Votre accès a été suspendu par le propriétaire du compte": "Your access has been suspended by the account owner",
    "Le compte de votre organisation est désactivé": "Your organization's account is disabled",
    "Donnez un nom à l'organisation": "Give the organization a name",
    "Une organisation porte déjà ce nom": "An organization already has this name",
    "Votre compte doit garder au moins une organisation": "Your account must keep at least one organization",
    "Un document de cette organisation est en cours de traitement : réessayez dans un instant": "A document of this organization is being processed: try again in a moment",
    "Cette adresse e-mail a déjà un compte SAH-IA OCR": "This email address already has a SAH-IA OCR account",
    "Les organisations et les utilisateurs sont disponibles à partir du plan Pro": "Organizations and users are available from the Pro plan",
    "Le propriétaire a toujours accès à toutes les organisations": "The owner always has access to all organizations",
    "Tapez le nom exact de l'organisation pour confirmer": "Type the exact name of the organization to confirm",
    "Cet utilisateur a déjà activé son compte": "This user has already activated their account",
    "Cet utilisateur est super-administrateur : retirez d'abord ce droit": "This user is a super administrator: remove that right first",
    "Un utilisateur de votre compte est super-administrateur : retirez d'abord ce droit": "A user of your account is a super administrator: remove that right first",
    "Invitation invalide ou expirée : demandez un nouveau lien au propriétaire du compte": "Invalid or expired invitation: ask the account owner for a new link",
    "3 utilisateurs, organisations illimitées": "3 users, unlimited organizations",
    "5 utilisateurs, organisations illimitées": "5 users, unlimited organizations",
    "Invitation acceptée": "Invitation accepted",
    "Création d'une organisation": "Organization created",
    "Organisation renommée": "Organization renamed",
    "Suppression d'une organisation": "Organization deleted",
    "Invitation d'un utilisateur": "User invited",
    "Modification des accès d'un utilisateur": "User access changed",
    "Retrait d'un utilisateur": "User removed",
    "Aucune extraction pour ce document": "No extraction for this document",
    "Authentification requise": "Authentication required",
    "Ce document est déjà en cours de traitement": "This document is already being processed",
    "Compte désactivé": "Account disabled",
    "Document introuvable": "Document not found",
    "E-mail ou mot de passe incorrect": "Incorrect email or password",
    "Identifiants invalides": "Invalid identifiers",
    "Impossible de supprimer un document en cours de traitement": "A document being processed cannot be deleted",
    "Le modèle générique sert de repli à la détection automatique": "The generic template is the fallback for automatic detection",
    "Les modèles système ne sont pas modifiables : dupliquez-le": "System templates cannot be edited: duplicate it",
    "Modèle introuvable": "Template not found",
    "Modèle invalide": "Invalid template",
    "Modèle système introuvable": "System template not found",
    "Les prix d'OpenAI n'ont pas pu être lus : les derniers prix connus restent utilisés":
        "OpenAI prices could not be read: the last known prices stay in use",
    "Montant nul": "Amount is zero",
    "Page introuvable": "Page not found",
    "Plan introuvable": "Plan not found",
    "Réservé aux administrateurs": "Administrators only",
    "Session expirée": "Session expired",
    "Session invalide ou expirée": "Invalid or expired session",
    "Un compte existe déjà avec cet e-mail": "An account already exists with this email",
    "Utilisateur introuvable": "User not found",
    "Utilisateur sans espace de travail": "User has no workspace",
    "Vous ne pouvez pas retirer vos propres droits ni vous désactiver": "You cannot remove your own rights or disable yourself",
    "Le mode Précis est disponible à partir du plan Pro": "Accurate mode is available from the Pro plan",
    "Les modèles personnalisés sont disponibles à partir du plan Starter": "Custom templates are available from the Starter plan",
    "Pack inconnu": "Unknown pack",
    "Plan inconnu": "Unknown plan",
    "Plan invalide": "Invalid plan",
    "Périodicité invalide": "Invalid billing period",
    "Paiement indisponible : Stripe n'est pas configuré": "Payment unavailable: Stripe is not configured",
    "Aucun abonnement Stripe à gérer": "No Stripe subscription to manage",
    "Utilisez le portail de paiement pour gérer cet abonnement": "Use the payment portal to manage this subscription",
    "Chemin de stockage invalide": "Invalid storage path",
    "Session introuvable": "Session not found",
    "Mot de passe actuel incorrect": "Current password is incorrect",
    "Lien invalide ou expiré : refaites une demande": "Invalid or expired link: please request a new one",
    "Lien invalide ou expiré : demandez un nouvel e-mail": "Invalid or expired link: request a new email",
    "Confirmez votre adresse e-mail pour lancer des traitements (lien envoyé par e-mail)":
        "Confirm your email address to start processing (link sent by email)",
    "Tapez SUPPRIMER pour confirmer": "Type DELETE to confirm",
    "Dernier super-administrateur : nommez-en un autre avant de supprimer ce compte":
        "Last super-administrator: appoint another one before deleting this account",
    "Résiliez d'abord votre abonnement payant": "Cancel your paid subscription first",
    "Export des données personnelles": "Personal data export",
    "Suppression du compte": "Account deleted",
    # journal d'audit
    "Création de compte": "Account created",
    "Connexion": "Sign-in",
    "Échec de connexion": "Failed sign-in",
    "Connexion bloquée (trop de tentatives)": "Sign-in blocked (too many attempts)",
    "Déconnexion": "Sign-out",
    "Déconnexion de tous les appareils": "Signed out of all devices",
    "Session révoquée": "Session revoked",
    "Réutilisation suspecte d'une session": "Suspicious session reuse",
    "Adresse e-mail confirmée": "Email address confirmed",
    "Mot de passe modifié": "Password changed",
    "Demande de réinitialisation du mot de passe": "Password reset requested",
    "Mot de passe réinitialisé": "Password reset",
    "Suppression d'un document": "Document deleted",
    "Suppression d'un modèle": "Template deleted",
    "Export de données": "Data export",
    "Achat ou changement d'abonnement": "Purchase or subscription change",
    "Admin : modification d'un utilisateur": "Admin: user updated",
    "Admin : lien de réinitialisation du mot de passe": "Admin: password reset link",
    "Admin : choix des modèles OpenAI": "Admin: OpenAI models chosen",
    "Admin : ajustement de crédits": "Admin: credit adjustment",
    "Admin : changement de plan": "Admin: plan change",
    "Automatique : nouveaux prix OpenAI": "Automatic: new OpenAI prices",
    "Admin : modification d'un plan": "Admin: plan edited",
    "Admin : création d'un modèle système": "Admin: system template created",
    "Admin : modification d'un modèle système": "Admin: system template edited",
    "Admin : suppression d'un modèle système": "Admin: system template deleted",
    # import et traitement
    "Format non pris en charge (PDF, JPG, PNG, TIFF, WEBP)": "Unsupported format (PDF, JPG, PNG, TIFF, WEBP)",
    "Fichier illisible ou corrompu": "Unreadable or corrupted file",
    "Délai de traitement dépassé": "Processing timed out",
    "Clé OpenAI manquante : renseignez OPENAI_API_KEY dans backend/.env": "Missing OpenAI key: set OPENAI_API_KEY in backend/.env",
    # OCR Assistant
    "OCR Assistant est disponible à partir du plan Pro": "OCR Assistant is available from the Pro plan",
    "OCR Assistant n'a pas pu répondre. Aucun crédit n'a été débité, réessayez dans un instant":
        "OCR Assistant could not reply. No credits were charged, please try again in a moment",
    "Message trop long ou invalide": "Message too long or invalid",
    "Écrivez un message ou joignez un fichier": "Write a message or attach a file",
    "Lien invalide": "Invalid link",
    "Lien refusé": "Link refused",
    "Lien illisible (encodage non pris en charge)": "Unreadable link (unsupported encoding)",
    # historique des crédits
    "Crédits de bienvenue — plan Gratuit": "Welcome credits — Free plan",
    "Expiration des crédits du cycle précédent": "Expiry of previous cycle credits",
    "Crédits de développement (administrateur)": "Development credits (administrator)",
    "Bonus": "Bonus",
    "Retrait": "Withdrawal",
    "annuel": "yearly",
    "mensuel": "monthly",
    # exports
    "Document": "Document",
    "Statut": "Status",
    "N°": "No.",
    "Aucune donnée": "No data",
    # plans
    "Gratuit": "Free",
    "Pour découvrir SAH-IA OCR.": "To discover SAH-IA OCR.",
    "Pour les indépendants et petites structures.": "For freelancers and small businesses.",
    "Pour les équipes comptables et administratives.": "For accounting and administrative teams.",
    "Pour les volumes importants et les équipes.": "For large volumes and teams.",
    "50 crédits / mois": "50 credits / month",
    "500 crédits / mois": "500 credits / month",
    "2 000 crédits / mois": "2,000 credits / month",
    "6 000 crédits / mois": "6,000 credits / month",
    "Modèles prêts à l'emploi": "Ready-made templates",
    "Exports CSV, Excel, JSON": "CSV, Excel, JSON exports",
    "Historique 30 jours": "30-day history",
    "Modèles personnalisés": "Custom templates",
    "Tous les exports": "All exports",
    "Historique illimité": "Unlimited history",
    "Mode Précis (double lecture)": "Accurate mode (double read)",
    "Assistant IA et API (bientôt)": "AI assistant and API (coming soon)",
    "OCR Assistant (chat IA)": "OCR Assistant (AI chat)",
    "API (bientôt)": "API (coming soon)",
    "Tout Starter inclus": "Everything in Starter",
    "Support prioritaire": "Priority support",
    "Tout Pro inclus": "Everything in Pro",
    # modèles système : noms et descriptions
    "Facture": "Invoice",
    "Factures fournisseurs ou clients : en-tête, totaux et lignes.": "Supplier or customer invoices: header, totals and lines.",
    "Reçu / Ticket": "Receipt",
    "Tickets de caisse et reçus de paiement.": "Till receipts and payment receipts.",
    "Relevé bancaire": "Bank statement",
    "Relevés de compte : soldes et opérations.": "Account statements: balances and transactions.",
    "Grand livre comptable": "General ledger",
    "Totaux débit / crédit par compte (repris du workflow n8n).": "Debit / credit totals per account (from the n8n workflow).",
    "Grand livre comptable écriture": "General ledger entries",
    "Détail de chaque écriture : compte, date, libellé, débit et crédit.": "Every entry in detail: account, date, label, debit and credit.",
    "Nom seul, première ligne du bloc d'adresse de la page 1 ; jamais une adresse": "Name only, first line of the address block on page 1; never an address",
    "Lignes de rue du bloc d'adresse de la page 1, sans le nom de la société, le code postal ni la ville":
        "Street lines of the address block on page 1, without the company name, postcode or city",
    "Code postal": "Postcode",
    "Ville": "City",
    "Ligne « Totaux édition » en fin de document": "“Totaux édition” line at the end of the document",
    "Écritures": "Entries",
    "Compte": "Account",
    "Somme des débits = Total débit": "Sum of debits = Total debit",
    "Somme des crédits = Total crédit": "Sum of credits = Total credit",
    "Bulletin de paie": "Payslip",
    "Fiches de paie : salarié, brut, cotisations, net.": "Payslips: employee, gross, contributions, net.",
    "Bon de commande": "Purchase order",
    "Bons de commande et devis.": "Purchase orders and quotes.",
    "Pièce d'identité": "ID document",
    "CIN, passeport, permis de conduire.": "National ID card, passport, driving licence.",
    "Contrat": "Contract",
    "Contrats : parties, dates, montants, clauses clés.": "Contracts: parties, dates, amounts, key clauses.",
    "Document générique": "Generic document",
    "Tout autre document : informations principales et éléments clés.": "Any other document: main information and key elements.",
    # modèles système : champs, colonnes, aides et contrôles
    "Acheteur": "Buyer",
    "Adresse": "Address",
    "Adresse client": "Customer address",
    "Adresse de livraison": "Delivery address",
    "Adresse fournisseur": "Supplier address",
    "Article": "Item",
    "Articles": "Items",
    "Banque": "Bank",
    "Base": "Base",
    "Clauses clés": "Key clauses",
    "Client": "Customer",
    "Code ISO : EUR, MGA, USD…": "ISO code: EUR, MGA, USD…",
    "Code compte": "Account code",
    "Commerçant": "Merchant",
    "Comptes": "Accounts",
    "Conditions de paiement": "Payment terms",
    "Cotisations salariales": "Employee contributions",
    "Crédit": "Credit",
    "Date": "Date",
    "Date d'expiration": "Expiry date",
    "Date d'échéance": "Due date",
    "Date d'édition": "Print date",
    "Date de début": "Start date",
    "Date de délivrance": "Issue date",
    "Date de facture": "Invoice date",
    "Date de fin": "End date",
    "Date de livraison": "Delivery date",
    "Date de naissance": "Date of birth",
    "Date de paiement": "Payment date",
    "Date de signature": "Signature date",
    "Destinataire": "Recipient",
    "Devise": "Currency",
    "Durée": "Duration",
    "Débit": "Debit",
    "Début de période": "Period start",
    "Désignation": "Description",
    "Employeur": "Employer",
    "Fin de période": "Period end",
    "Fournisseur": "Supplier",
    "HT + TVA = TTC": "Net + VAT = Gross",
    "Heure": "Time",
    "IBAN / RIB": "IBAN / bank details",
    "Identifiant fiscal fournisseur": "Supplier tax ID",
    "Libellé": "Label",
    "Lieu de naissance": "Place of birth",
    "Lignes": "Lines",
    "Loi applicable": "Governing law",
    "Matricule": "Employee ID",
    "Montant": "Amount",
    "Montant HT": "Net amount",
    "Montant total": "Total amount",
    "Moyen de paiement": "Payment method",
    "NIF, STAT, SIRET ou n° TVA": "NIF, STAT, SIRET or VAT no.",
    "Nationalité": "Nationality",
    "Net imposable": "Taxable net",
    "Net à payer": "Net pay",
    "Nom": "Last name",
    "Numéro": "Number",
    "N° de commande": "Order no.",
    "N° de compte / IBAN": "Account no. / IBAN",
    "N° de facture": "Invoice no.",
    "Opérations": "Transactions",
    "Part patronale": "Employer share",
    "Part salariale": "Employee share",
    "Parties": "Parties",
    "Poste / emploi": "Position / job",
    "Prix unitaire": "Unit price",
    "Prénoms": "First names",
    "Période": "Period",
    "Qté": "Qty",
    "Rubrique": "Item",
    "Rubriques": "Pay items",
    "Référence": "Reference",
    "Résumé": "Summary",
    "Résumé des obligations, résiliation, pénalités": "Summary of obligations, termination, penalties",
    "Résumé du contenu en 2 à 3 phrases": "Summary of the content in 2 to 3 sentences",
    "Rôle": "Role",
    "Salaire brut": "Gross salary",
    "Salarié": "Employee",
    "Sexe": "Sex",
    "Société": "Company",
    "Solde final": "Closing balance",
    "Solde initial": "Opening balance",
    "Solde initial − débits + crédits = solde final": "Opening balance − debits + credits = closing balance",
    "Somme des articles = Total": "Sum of items = Total",
    "Somme des lignes = Total HT": "Sum of lines = Net total",
    "TVA": "VAT",
    "TVA %": "VAT %",
    "Taux": "Rate",
    "Titre": "Title",
    "Titre / objet": "Title / subject",
    "Titulaire": "Account holder",
    "Total HT": "Net total",
    "Total TTC": "Total incl. tax",
    "Total TVA": "VAT total",
    "Total crédit": "Total credit",
    "Total débit": "Total debit",
    "Total payé": "Total paid",
    "Type de contrat": "Contract type",
    "Type de document": "Document type",
    "Valeur": "Value",
    "Éléments clés": "Key elements",
    "Émetteur": "Issuer",
}

# ---------------------------------------------------------------- textes avec variables
# (motif, gabarit anglais, indices des groupes à traduire eux-mêmes — les autres sont repris tels quels)

_Pattern = tuple[re.Pattern, str, tuple[int, ...]]
PATTERNS: list[_Pattern] = [
    (re.compile(r"Votre plan (.+) est limité à (\d+) utilisateur\(s\), propriétaire compris"),
     "Your {0} plan is limited to {1} user(s), owner included", (0,)),
    (re.compile(r"Cet utilisateur dépend du compte de (.+) : faites ce changement sur la fiche du propriétaire"),
     "This user belongs to the account of {0}: make this change on the owner's page", ()),
    (re.compile(r"Le tableau « (.+) » doit avoir des colonnes"), "The table “{0}” must have columns", ()),
    (re.compile(r"Type de champ invalide : (.+)"), "Invalid field type: {0}", ()),
    (re.compile(r"Type de colonne invalide : (.+)"), "Invalid column type: {0}", ()),
    (re.compile(r"Solde (\w+) insuffisant \((.+)\)"), "Insufficient {0} balance ({1})", ()),
    (re.compile(r"Webhook refusé : (.+)", re.S), "Webhook rejected: {0}", ()),
    (re.compile(r"(\d+) crédits nécessaires"), "{0} credits required", ()),
    (re.compile(r"Crédits insuffisants : (\d+) crédits nécessaires"), "Not enough credits: {0} credits required", ()),
    (re.compile(r"(\d+) fichiers et (\d+) liens maximum par message"), "{0} files and {1} links maximum per message", ()),
    (re.compile(r"Lien introuvable : (.+)"), "Link not found: {0}", ()),
    (re.compile(r"Lien refusé \(adresse non publique\) : (.+)"), "Link refused (non-public address): {0}", ()),
    (re.compile(r"Lien illisible \((.+), erreur (\d+)\)"), "Unreadable link ({0}, error {1})", ()),
    (re.compile(r"Lien illisible : (.+)"), "Unreadable link: {0}", ()),
    (re.compile(r"Lien trop lent à répondre : (.+)"), "Link too slow to respond: {0}", ()),
    (re.compile(r"Trop de redirections : (.+)"), "Too many redirects: {0}", ()),
    (re.compile(r"Lien privé \((.+)\) : partagez-le avec .+"),
     "Private link ({0}): share it with “Anyone with the link”, or send a screenshot", ()),
    (re.compile(r"Ce site refuse la lecture automatique \((.+)\) : envoyez plutôt une capture"),
     "This site refuses automatic reading ({0}): send a screenshot instead", ()),
    (re.compile(r"PDF protégé par un mot de passe : (.+)"), "Password-protected PDF: {0}", ()),
    (re.compile(r"Image trop grande : (.+)"), "Image too large: {0}", ()),
    (re.compile(r"Format non pris en charge : (.+)"), "Unsupported format: {0}", ()),
    (re.compile(r"Fichier vide : (.+)"), "Empty file: {0}", ()),
    (re.compile(r"Fichier illisible ou corrompu : (.+)"), "Unreadable or corrupted file: {0}", ()),
    (re.compile(r"Page sans texte lisible : (.+)\. Envoyez plutôt une capture"), "Page without readable text: {0}. Send a screenshot instead", ()),
    (re.compile(r"Trop de tentatives : réessayez dans (\d+) min"), "Too many attempts: try again in {0} min", ()),
    (re.compile(r"Fichier trop volumineux \(> (\d+) Mo\)"), "File too large (> {0} MB)", ()),
    (re.compile(r"Le modèle « (.+) » ne convient pas : il ne sait pas lire un document et rendre un résultat structuré"),
     "The model “{0}” is not suitable: it cannot read a document and return a structured result", ()),
    (re.compile(r"Le modèle « (.+) » n'existe pas ou n'est pas utilisable avec votre clé OpenAI"),
     "The model “{0}” does not exist or cannot be used with your OpenAI key", ()),
    (re.compile(r"Votre clé OpenAI ne donne pas accès au modèle « (.+) »"), "Your OpenAI key does not give access to the model “{0}”", ()),
    (re.compile(r"OpenAI n'a pas répondu au test du modèle « (.+) » : réessayez dans un instant"),
     "OpenAI did not answer the test of the model “{0}”: try again in a moment", ()),
    (re.compile(r"Le modèle « (.+) » n'a pas su lire l'image de test"), "The model “{0}” could not read the test image", ()),
    (re.compile(r"Le modèle a refusé : (.+)", re.S), "The model refused: {0}", ()),
    (re.compile(r"JSON invalide renvoyé par le modèle : (.*)", re.S), "Invalid JSON returned by the model: {0}", ()),
    # historique des crédits et paiements
    (re.compile(r"Extraction « (.+) » \((.+)\)"), "Extraction “{0}” ({1})", (1,)),
    (re.compile(r"(.+) — ajustement par (.+)"), "{0} — adjustment by {1}", (0,)),
    (re.compile(r"Crédits mensuels — plan (.+)"), "Monthly credits — {0} plan", (0,)),
    (re.compile(r"Achat (.+)"), "Purchase: {0}", (0,)),
    (re.compile(r"Abonnement (.+) \((annuel|mensuel)\)"), "{0} subscription ({1})", (0, 1)),
    (re.compile(r"Abonnement (.+)"), "{0} subscription", (0,)),
]


def tr(text: str | None) -> str | None:
    """Traduction du texte français dans la langue de la requête (inchangé en français ou si inconnu)."""
    if not text or get_lang() == "fr":
        return text
    if text in EN:
        return EN[text]
    for pat, template, translate in PATTERNS:
        m = pat.fullmatch(text)
        if m:
            groups = [tr(g) if i in translate else g for i, g in enumerate(m.groups())]
            return template.format(*groups)
    return text


# ---------------------------------------------------------------- modèles système et plans

def localize_fields(fields: list[dict]) -> list[dict]:
    """Copie des champs d'un modèle système avec libellés et aides traduits (clés inchangées)."""
    if get_lang() == "fr":
        return fields
    out = []
    for f in fields or []:
        g = {**f, "label": tr(f.get("label")), "description": tr(f.get("description"))}
        if f.get("columns"):
            g["columns"] = [{**c, "label": tr(c.get("label")), "description": tr(c.get("description"))} for c in f["columns"]]
        out.append(g)
    return out


def localize_checks(checks: list[dict]) -> list[dict]:
    if get_lang() == "fr":
        return checks
    return [{**c, "label": tr(c.get("label"))} for c in checks or []]


def localize_template_dict(d: dict) -> dict:
    """Modèle système sérialisé (template_out) : nom, description, champs et contrôles traduits."""
    if get_lang() == "fr" or not d.get("is_system", True):
        return d
    return {**d, "name": tr(d.get("name")), "description": tr(d.get("description")),
            "fields": localize_fields(d.get("fields") or []), "checks": localize_checks(d.get("checks") or [])}


def localize_plan_dict(d: dict) -> dict:
    if get_lang() == "fr":
        return d
    features = dict(d.get("features") or {})
    if features.get("highlights"):
        features["highlights"] = [tr(h) for h in features["highlights"]]
    return {**d, "name": tr(d.get("name")), "description": tr(d.get("description")), "features": features}


