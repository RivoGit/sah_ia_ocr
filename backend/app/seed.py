"""Données de référence : plans, packs de crédits et modèles d'extraction système.

Exécution : python -m app.seed  (idempotent, met à jour l'existant)
"""
from sqlalchemy import select

from app.core.database import system_session
from app.models import Plan, Template

PLANS = [
    {
        "code": "free", "name": "Gratuit", "sort_order": 0,
        "description": "Pour découvrir SAH-IA OCR.",
        "price_monthly_cents": 0, "price_yearly_cents": 0, "monthly_credits": 50, "seats": 1,
        "features": {"custom_templates": False, "accurate_mode": False, "api": False, "chatbot": False, "organizations": False,
                     "history_days": 30, "highlights": ["50 crédits / mois", "Modèles prêts à l'emploi",
                                                        "Exports CSV, Excel, JSON", "Historique 30 jours"]},
    },
    {
        "code": "starter", "name": "Starter", "sort_order": 1,
        "description": "Pour les indépendants et petites structures.",
        "price_monthly_cents": 1500, "price_yearly_cents": 14900, "monthly_credits": 500, "seats": 1,
        "features": {"custom_templates": True, "accurate_mode": False, "api": False, "chatbot": False, "organizations": False,
                     "history_days": None, "highlights": ["500 crédits / mois", "Modèles personnalisés",
                                                          "Tous les exports", "Historique illimité"]},
    },
    {
        "code": "pro", "name": "Pro", "sort_order": 2,
        "description": "Pour les équipes comptables et administratives.",
        "price_monthly_cents": 3900, "price_yearly_cents": 38900, "monthly_credits": 2000, "seats": 3,
        "features": {"custom_templates": True, "accurate_mode": True, "api": True, "chatbot": True, "organizations": True,
                     "history_days": None, "highlights": ["2 000 crédits / mois", "3 utilisateurs, organisations illimitées",
                                                          "Mode Précis (double lecture)",
                                                          "OCR Assistant (chat IA)", "API (bientôt)",
                                                          "Tout Starter inclus"]},
    },
    {
        "code": "business", "name": "Business", "sort_order": 3,
        "description": "Pour les volumes importants et les équipes.",
        "price_monthly_cents": 9900, "price_yearly_cents": 99000, "monthly_credits": 6000, "seats": 5,
        "features": {"custom_templates": True, "accurate_mode": True, "api": True, "chatbot": True, "organizations": True,
                     "history_days": None, "highlights": ["6 000 crédits / mois", "5 utilisateurs, organisations illimitées",
                                                          "Support prioritaire", "Tout Pro inclus"]},
    },
]

PACKS = [
    {"code": "pack_500", "name": "Pack 500", "credits": 500, "price_cents": 1200},
    {"code": "pack_2000", "name": "Pack 2 000", "credits": 2000, "price_cents": 4000},
    {"code": "pack_10000", "name": "Pack 10 000", "credits": 10000, "price_cents": 15000},
]


def f(key, label, type_="text", description="", required=False, columns=None):
    field = {"key": key, "label": label, "type": type_, "description": description, "required": required}
    if columns is not None:
        field["columns"] = columns
    return field


def c(key, label, type_="text", description=""):
    return {"key": key, "label": label, "type": type_, "description": description}


TEMPLATES = [
    {
        "code": "facture", "name": "Facture", "icon": "receipt",
        "description": "Factures fournisseurs ou clients : en-tête, totaux et lignes.",
        "instructions": "Document de type facture. Les montants HT, TVA et TTC sont généralement en bas.",
        "fields": [
            f("numero_facture", "N° de facture", required=True),
            f("date_facture", "Date de facture", "date", required=True),
            f("date_echeance", "Date d'échéance", "date"),
            f("fournisseur_nom", "Fournisseur", required=True),
            f("fournisseur_adresse", "Adresse fournisseur"),
            f("fournisseur_id_fiscal", "Identifiant fiscal fournisseur", description="NIF, STAT, SIRET ou n° TVA"),
            f("client_nom", "Client"),
            f("client_adresse", "Adresse client"),
            f("devise", "Devise", description="Code ISO : EUR, MGA, USD…"),
            f("total_ht", "Total HT", "amount"),
            f("total_tva", "Total TVA", "amount"),
            f("total_ttc", "Total TTC", "amount", required=True),
            f("conditions_paiement", "Conditions de paiement"),
            f("iban", "IBAN / RIB"),
            f("lignes", "Lignes", "table", columns=[
                c("description", "Désignation"), c("quantite", "Qté", "number"),
                c("prix_unitaire", "Prix unitaire", "amount"), c("taux_tva", "TVA %", "number"),
                c("montant_ht", "Montant HT", "amount"),
            ]),
        ],
        "checks": [
            {"type": "sum_equals", "table": "lignes", "column": "montant_ht", "target": "total_ht",
             "label": "Somme des lignes = Total HT"},
            {"type": "add_equals", "fields": ["total_ht", "total_tva"], "target": "total_ttc",
             "label": "HT + TVA = TTC"},
        ],
    },
    {
        "code": "recu", "name": "Reçu / Ticket", "icon": "ticket",
        "description": "Tickets de caisse et reçus de paiement.",
        "instructions": "Ticket ou reçu, souvent photographié. Le total payé est la valeur la plus importante.",
        "fields": [
            f("commercant", "Commerçant", required=True),
            f("adresse", "Adresse"),
            f("date", "Date", "date", required=True),
            f("heure", "Heure"),
            f("moyen_paiement", "Moyen de paiement"),
            f("devise", "Devise"),
            f("total_tva", "TVA", "amount"),
            f("total", "Total payé", "amount", required=True),
            f("lignes", "Articles", "table", columns=[
                c("description", "Article"), c("quantite", "Qté", "number"), c("montant", "Montant", "amount"),
            ]),
        ],
        "checks": [{"type": "sum_equals", "table": "lignes", "column": "montant", "target": "total",
                    "label": "Somme des articles = Total"}],
    },
    {
        "code": "releve_bancaire", "name": "Relevé bancaire", "icon": "landmark",
        "description": "Relevés de compte : soldes et opérations.",
        "instructions": "Relevé bancaire. Chaque opération a soit un débit soit un crédit. Ne pas inverser les colonnes.",
        "fields": [
            f("banque", "Banque", required=True),
            f("titulaire", "Titulaire"),
            f("numero_compte", "N° de compte / IBAN"),
            f("periode_debut", "Début de période", "date"),
            f("periode_fin", "Fin de période", "date"),
            f("devise", "Devise"),
            f("solde_initial", "Solde initial", "amount"),
            f("solde_final", "Solde final", "amount"),
            f("operations", "Opérations", "table", columns=[
                c("date", "Date", "date"), c("libelle", "Libellé"),
                c("debit", "Débit", "amount"), c("credit", "Crédit", "amount"),
            ]),
        ],
        "checks": [{"type": "balance", "table": "operations", "debit": "debit", "credit": "credit",
                    "start": "solde_initial", "end": "solde_final",
                    "label": "Solde initial − débits + crédits = solde final"}],
    },
    {
        "code": "grand_livre", "name": "Grand livre comptable", "icon": "book-open",
        "description": "Totaux débit / crédit par compte (repris du workflow n8n).",
        "instructions": (
            "Le document est un Grand Livre comptable avec les colonnes Date, Journal, Folio/Contrepartie, "
            "Libellé, Lettrage, Débit, Crédit, Solde débit, Solde crédit.\n"
            "Pour chaque compte ou compte auxiliaire possédant une ligne de total (« Total compte XXXX », "
            "« Totaux auxiliaire : XXXX »…), extrais le code du compte, son libellé, le total de la colonne Débit "
            "et le total de la colonne Crédit.\n"
            "Libellé : chaque compte commence par une ligne d'en-tête où le code est suivi de son libellé, "
            "alignés sur la même ligne. Le libellé est tout le texte qui suit le code sur cette ligne. "
            "Exemple : « F000516 DURANVAL Camille » donne code F000516 et libellé DURANVAL Camille ; "
            "« 40100000 Fournisseur Collectif » donne libellé Fournisseur Collectif. N'utilise jamais le libellé "
            "d'une écriture (Paiement…, Honoraires…) ni « A vérifier » si la ligne d'en-tête est lisible. "
            "Si l'en-tête du compte est sur une page précédente, reprends le libellé tel qu'il y figure ; "
            "laisse vide seulement s'il est introuvable.\n"
            "Règles : utilise uniquement les colonnes Débit et Crédit, jamais les colonnes Solde ni Cumul. "
            "Repère la colonne par sa position horizontale sous son en-tête. Si une cellule est vide, laisse vide. "
            "Ne déplace jamais un montant d'une colonne à l'autre. Ignore les comptes sans ligne de total "
            "ou dont débit et crédit sont tous deux vides. Garde le format des montants tel quel (ex : 1 234,56)."
        ),
        "fields": [
            f("societe", "Société"),
            f("periode_debut", "Début de période", "date"),
            f("periode_fin", "Fin de période", "date"),
            f("date_edition", "Date d'édition", "date"),
            f("comptes", "Comptes", "table", columns=[
                c("code", "Code compte"), c("libelle", "Libellé"),
                c("total_debit", "Total débit", "amount"), c("total_credit", "Total crédit", "amount"),
            ]),
        ],
        "checks": [],
    },
    {
        "code": "grand_livre_ecritures", "name": "Grand livre comptable écriture", "icon": "book-open",
        "description": "Détail de chaque écriture : compte, date, libellé, débit et crédit.",
        "instructions": (
            "Le document est un Grand Livre comptable avec les colonnes Date, Journal, Folio/Contrepartie, "
            "Libellé, Lettrage, Débit, Crédit, Solde débit, Solde crédit.\n"
            "Extrais toutes les écritures, une ligne par écriture (une écriture commence par une date), "
            "dans l'ordre du document, sans en oublier ni en regrouper, même si deux lignes sont identiques.\n"
            "Compte : celui de la ligne d'en-tête qui précède l'écriture, code suivi du libellé. "
            "Exemple : « 51210000 Banque Compte Séparé ». Si l'écriture est dans un compte auxiliaire, "
            "écris le code du compte collectif, le code auxiliaire puis le nom de l'auxiliaire, sans le libellé "
            "du compte collectif. Exemple : « 40100000 F000516 DURANVAL Camille ». Si les premières écritures "
            "d'une page n'ont pas d'en-tête de compte avant elles, laisse le compte vide pour celles-ci.\n"
            "Libellé : texte complet de l'écriture, y compris ses lignes de suite, réuni sur une seule ligne, "
            "sans le code journal ni le numéro de folio.\n"
            "Règles : chaque écriture a soit un débit soit un crédit ; laisse l'autre vide. Utilise uniquement les "
            "colonnes Débit et Crédit, jamais les colonnes Solde ni Cumul. Repère la colonne par sa position "
            "horizontale sous son en-tête. Ignore toutes les lignes de totaux (Totaux auxiliaire, Totaux compte, "
            "Totaux à reporter, Totaux édition). Garde les dates au format JJ/MM/AAAA et les montants tels quels "
            "(ex : 1 234,56)."
        ),
        "fields": [
            f("societe", "Société", description="Nom seul, première ligne du bloc d'adresse de la page 1 ; jamais une adresse"),
            f("adresse", "Adresse", description="Lignes de rue du bloc d'adresse de la page 1, sans le nom de la société, "
                                               "le code postal ni la ville"),
            f("code_postal", "Code postal"),
            f("ville", "Ville"),
            f("periode_debut", "Début de période", "date"),
            f("periode_fin", "Fin de période", "date"),
            f("total_debit", "Total débit", "amount", "Ligne « Totaux édition » en fin de document"),
            f("total_credit", "Total crédit", "amount", "Ligne « Totaux édition » en fin de document"),
            f("ecritures", "Écritures", "table", required=True, columns=[
                c("compte", "Compte"), {**c("date", "Date", "date"), "format": "dd/mm/yyyy"}, c("libelle", "Libellé"),
                c("debit", "Débit", "amount"), c("credit", "Crédit", "amount"),
            ]),
        ],
        "checks": [
            {"type": "sum_equals", "table": "ecritures", "column": "debit", "target": "total_debit",
             "label": "Somme des débits = Total débit"},
            {"type": "sum_equals", "table": "ecritures", "column": "credit", "target": "total_credit",
             "label": "Somme des crédits = Total crédit"},
        ],
    },
    {
        "code": "bon_commande", "name": "Bon de commande", "icon": "clipboard-list",
        "description": "Bons de commande et devis.",
        "instructions": "Bon de commande ou devis.",
        "fields": [
            f("numero", "N° de commande", required=True),
            f("date", "Date", "date", required=True),
            f("acheteur", "Acheteur"),
            f("fournisseur", "Fournisseur"),
            f("date_livraison", "Date de livraison", "date"),
            f("adresse_livraison", "Adresse de livraison"),
            f("devise", "Devise"),
            f("total_ht", "Total HT", "amount"),
            f("total_ttc", "Total TTC", "amount"),
            f("lignes", "Lignes", "table", columns=[
                c("reference", "Référence"), c("description", "Désignation"), c("quantite", "Qté", "number"),
                c("prix_unitaire", "Prix unitaire", "amount"), c("montant", "Montant", "amount"),
            ]),
        ],
        "checks": [{"type": "sum_equals", "table": "lignes", "column": "montant", "target": "total_ht",
                    "label": "Somme des lignes = Total HT"}],
    },
    {
        "code": "bulletin_paie", "name": "Bulletin de paie", "icon": "wallet",
        "description": "Fiches de paie : salarié, brut, cotisations, net.",
        "instructions": "Bulletin de salaire.",
        "fields": [
            f("employeur", "Employeur", required=True),
            f("salarie", "Salarié", required=True),
            f("matricule", "Matricule"),
            f("poste", "Poste / emploi"),
            f("periode", "Période"),
            f("date_paiement", "Date de paiement", "date"),
            f("salaire_brut", "Salaire brut", "amount", required=True),
            f("total_cotisations_salariales", "Cotisations salariales", "amount"),
            f("net_imposable", "Net imposable", "amount"),
            f("net_a_payer", "Net à payer", "amount", required=True),
            f("lignes", "Rubriques", "table", columns=[
                c("libelle", "Rubrique"), c("base", "Base", "amount"), c("taux", "Taux", "number"),
                c("montant_salarial", "Part salariale", "amount"), c("montant_patronal", "Part patronale", "amount"),
            ]),
        ],
        "checks": [],
    },
    {
        "code": "piece_identite", "name": "Pièce d'identité", "icon": "id-card",
        "description": "CIN, passeport, permis de conduire.",
        "instructions": "Pièce d'identité (CIN, passeport, permis). Recopie les noms exactement, sans traduire.",
        "fields": [
            f("type_document", "Type de document", required=True),
            f("numero", "Numéro", required=True),
            f("nom", "Nom", required=True),
            f("prenoms", "Prénoms"),
            f("date_naissance", "Date de naissance", "date"),
            f("lieu_naissance", "Lieu de naissance"),
            f("sexe", "Sexe"),
            f("nationalite", "Nationalité"),
            f("date_delivrance", "Date de délivrance", "date"),
            f("date_expiration", "Date d'expiration", "date"),
            f("adresse", "Adresse"),
        ],
        "checks": [],
    },
    {
        "code": "contrat", "name": "Contrat", "icon": "file-signature",
        "description": "Contrats : parties, dates, montants, clauses clés.",
        "instructions": "Contrat. Résume les clauses clés en une phrase chacune.",
        "fields": [
            f("titre", "Titre", required=True),
            f("type_contrat", "Type de contrat"),
            f("date_signature", "Date de signature", "date"),
            f("date_debut", "Date de début", "date"),
            f("date_fin", "Date de fin", "date"),
            f("duree", "Durée"),
            f("montant", "Montant", "amount"),
            f("devise", "Devise"),
            f("loi_applicable", "Loi applicable"),
            f("clauses_cles", "Clauses clés", description="Résumé des obligations, résiliation, pénalités"),
            f("parties", "Parties", "table", columns=[c("nom", "Nom"), c("role", "Rôle")]),
        ],
        "checks": [],
    },
    {
        "code": "generique", "name": "Document générique", "icon": "file-text",
        "description": "Tout autre document : informations principales et éléments clés.",
        "instructions": "Document de type inconnu. Identifie sa nature et extrais ses informations principales.",
        "fields": [
            f("type_document", "Type de document", required=True),
            f("titre", "Titre / objet"),
            f("date", "Date", "date"),
            f("emetteur", "Émetteur"),
            f("destinataire", "Destinataire"),
            f("reference", "Référence"),
            f("montant_total", "Montant total", "amount"),
            f("devise", "Devise"),
            f("resume", "Résumé", description="Résumé du contenu en 2 à 3 phrases"),
            f("elements", "Éléments clés", "table", columns=[c("libelle", "Libellé"), c("valeur", "Valeur")]),
        ],
        "checks": [],
    },
]


def seed(force: bool = False) -> None:
    """Ajoute les plans et modèles manquants. Avec force=True, réécrit aussi ceux modifiés depuis l'administration."""
    db = system_session()
    added = updated = 0
    try:
        for p in PLANS:
            plan = db.get(Plan, p["code"])
            if plan is None:
                db.add(Plan(**p))
                added += 1
            elif force:
                for k, v in p.items():
                    setattr(plan, k, v)
                updated += 1
        for t in TEMPLATES:
            tpl = db.scalar(select(Template).where(Template.workspace_id.is_(None), Template.code == t["code"]))
            if tpl is None:
                db.add(Template(workspace_id=None, is_system=True, **t))
                added += 1
            elif force:
                for k, v in t.items():
                    setattr(tpl, k, v)
                updated += 1
        db.commit()
        print(f"Seed OK : {added} ajout(s), {updated} réécriture(s)."
              + ("" if force else " (--force pour réécrire les plans et modèles existants)"))
    finally:
        db.close()


if __name__ == "__main__":
    import sys

    seed(force="--force" in sys.argv)
