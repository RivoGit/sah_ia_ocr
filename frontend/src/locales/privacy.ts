/**
 * Politique de confidentialité (FR / EN).
 * Modèle rédigé à partir du fonctionnement réel de l'application : à faire relire par la personne en charge
 * de la conformité (DPO / juriste) et à compléter (raison sociale, adresse, hébergeur) — voir docs/RGPD.md.
 */
export interface PrivacySection {
  title: string;
  paragraphs?: string[];
  items?: string[];
}

export const PRIVACY_UPDATED = "2026-12-21";
export const PRIVACY_CONTACT = "contact@sahaza-group.com";

export const PRIVACY: Record<"fr" | "en", { title: string; intro: string; sections: PrivacySection[] }> = {
  fr: {
    title: "Politique de confidentialité",
    intro:
      "SAH-IA OCR est un service de Sahaza Group qui lit vos documents et en extrait les données que vous choisissez. Cette page explique quelles données nous traitons, pourquoi, avec qui, combien de temps, et comment exercer vos droits.",
    sections: [
      {
        title: "Responsable du traitement",
        paragraphs: [
          "Sahaza Group, éditeur de SAH-IA OCR, est responsable du traitement des données de votre compte. Pour les documents que vous importez, vous restez maître de leur contenu : nous les traitons uniquement pour vous fournir le service.",
          `Contact pour toute question sur vos données : ${PRIVACY_CONTACT}`,
        ],
      },
      {
        title: "Données traitées",
        items: [
          "Compte : nom, adresse e-mail, entreprise, mot de passe (stocké sous forme d'empreinte Argon2, jamais en clair).",
          "Documents importés et données extraites, y compris vos corrections.",
          "Utilisateurs ajoutés par le propriétaire d'un compte (plans Pro et Business) : nom, adresse e-mail et organisations autorisées. Le propriétaire voit tous les documents de ses organisations ; un utilisateur ne voit que celles qui lui sont attribuées.",
          "Crédits, abonnement et paiements (les données de carte bancaire sont traitées par le prestataire de paiement, jamais par nous).",
          "Sécurité : sessions de connexion, adresse IP, navigateur, journal des actions sensibles (connexions, exports, suppressions).",
        ],
      },
      {
        title: "Finalités et bases légales",
        items: [
          "Fournir le service (lecture des documents, extraction, exports) : exécution du contrat.",
          "Facturation et comptabilité : obligation légale.",
          "Sécurité du service et prévention des abus (limitation des tentatives, journal d'audit) : intérêt légitime.",
          "Aucune publicité, aucun profilage, aucune revente de données.",
        ],
      },
      {
        title: "Sous-traitants et intelligence artificielle",
        paragraphs: [
          "La lecture des documents utilise l'API d'OpenAI. Seuls le texte ou l'image des pages à traiter et les consignes d'extraction lui sont transmis, sans votre nom ni votre adresse e-mail. Les requêtes sont envoyées sans conservation dans le tableau de bord OpenAI ; selon les conditions d'OpenAI, les données transmises par son API ne servent pas à entraîner ses modèles et peuvent être conservées au plus 30 jours pour la détection des abus.",
          "OCR Assistant (chat) : vos messages, les fichiers joints et le contenu des liens que vous envoyez sont transmis à OpenAI dans les mêmes conditions, pour préparer un modèle. Nos serveurs lisent ces liens à votre demande. Ni la conversation ni ces fichiers ne sont enregistrés sur nos serveurs : la conversation reste dans l'onglet de votre navigateur et s'efface à la déconnexion ou à la fermeture de l'onglet.",
          "OpenAI étant situé aux États-Unis, ce transfert est encadré par l'accord de traitement des données (DPA) d'OpenAI et les clauses contractuelles types de la Commission européenne.",
          "Paiements : Stripe, lorsque le paiement en ligne est activé. Envoi d'e-mails : le prestataire SMTP de Sahaza Group.",
        ],
      },
      {
        title: "Durées de conservation",
        items: [
          "Documents et données extraites : 30 jours avec le plan Gratuit ; tant que le compte existe avec les plans payants. Suppression possible à tout moment.",
          "Compte : jusqu'à sa suppression, qui efface immédiatement documents, fichiers, données extraites et crédits.",
          "Journal de sécurité : 12 mois (l'adresse e-mail y est remplacée par un pseudonyme après suppression du compte).",
          "Sessions fermées : 30 jours. Liens envoyés par e-mail : 7 jours après expiration.",
          "Justificatifs de paiement : durée imposée par les obligations comptables.",
        ],
      },
      {
        title: "Sécurité",
        items: [
          "Fichiers chiffrés sur nos serveurs (AES-256), échanges chiffrés (HTTPS).",
          "Isolation des données entre clients au niveau de la base de données.",
          "Sessions révocables, limitation des tentatives de connexion, vérification du type réel des fichiers.",
          "Sauvegardes quotidiennes chiffrées, dont la restauration est testée régulièrement.",
        ],
      },
      {
        title: "Cookies et stockage local",
        paragraphs: [
          "Un seul cookie, strictement nécessaire : il maintient votre session (httpOnly, inaccessible aux scripts). Vos préférences (langue, thème, affichage) sont gardées dans votre navigateur. Aucun cookie publicitaire ou de mesure d'audience, et les polices sont hébergées avec l'application : aucune donnée n'est envoyée à des tiers lors de votre visite.",
        ],
      },
      {
        title: "Vos droits",
        paragraphs: [
          "Vous disposez des droits d'accès, de rectification, d'effacement, de portabilité, de limitation et d'opposition. Depuis « Mon compte », vous pouvez télécharger toutes vos données (archive ZIP) et supprimer votre compte vous-même.",
          `Pour toute autre demande : ${PRIVACY_CONTACT}. Vous pouvez aussi saisir l'autorité de protection des données de votre pays (par exemple la CNIL en France).`,
        ],
      },
    ],
  },
  en: {
    title: "Privacy policy",
    intro:
      "SAH-IA OCR is a Sahaza Group service that reads your documents and extracts the data you choose. This page explains what data we process, why, with whom, for how long, and how to exercise your rights.",
    sections: [
      {
        title: "Data controller",
        paragraphs: [
          "Sahaza Group, publisher of SAH-IA OCR, is the controller of your account data. You remain in control of the content of the documents you upload: we process them only to provide the service to you.",
          `Contact for any question about your data: ${PRIVACY_CONTACT}`,
        ],
      },
      {
        title: "Data we process",
        items: [
          "Account: name, email address, company, password (stored as an Argon2 hash, never in plain text).",
          "Uploaded documents and extracted data, including your corrections.",
          "Users added by the owner of an account (Pro and Business plans): name, email address and allowed organizations. The owner sees every document in their organizations; a user only sees the organizations assigned to them.",
          "Credits, subscription and payments (card details are handled by the payment provider, never by us).",
          "Security: sign-in sessions, IP address, browser, log of sensitive actions (sign-ins, exports, deletions).",
        ],
      },
      {
        title: "Purposes and legal bases",
        items: [
          "Providing the service (reading documents, extraction, exports): performance of the contract.",
          "Billing and accounting: legal obligation.",
          "Service security and abuse prevention (attempt limits, audit log): legitimate interest.",
          "No advertising, no profiling, no sale of data.",
        ],
      },
      {
        title: "Processors and artificial intelligence",
        paragraphs: [
          "Documents are read using the OpenAI API. Only the text or image of the pages to process and the extraction instructions are sent, without your name or email address. Requests are sent with storage in the OpenAI dashboard turned off; under OpenAI's terms, data sent through its API is not used to train its models and may be kept for up to 30 days for abuse monitoring.",
          "OCR Assistant (chat): your messages, attached files and the content of the links you send are passed to OpenAI under the same conditions, to prepare a template. Our servers read those links at your request. Neither the conversation nor those files are stored on our servers: the conversation stays in your browser tab and is cleared when you sign out or close the tab.",
          "As OpenAI is based in the United States, this transfer is governed by OpenAI's Data Processing Addendum (DPA) and the European Commission's standard contractual clauses.",
          "Payments: Stripe, when online payment is enabled. Emails: Sahaza Group's SMTP provider.",
        ],
      },
      {
        title: "Retention periods",
        items: [
          "Documents and extracted data: 30 days on the Free plan; as long as the account exists on paid plans. You can delete them at any time.",
          "Account: until it is deleted, which immediately erases documents, files, extracted data and credits.",
          "Security log: 12 months (the email address is replaced by a pseudonym once the account is deleted).",
          "Closed sessions: 30 days. Links sent by email: 7 days after expiry.",
          "Payment records: as long as accounting obligations require.",
        ],
      },
      {
        title: "Security",
        items: [
          "Files encrypted on our servers (AES-256), encrypted connections (HTTPS).",
          "Customer data isolated at database level.",
          "Revocable sessions, sign-in attempt limits, real file type checks.",
          "Daily encrypted backups, with restores tested regularly.",
        ],
      },
      {
        title: "Cookies and local storage",
        paragraphs: [
          "A single, strictly necessary cookie keeps you signed in (httpOnly, not readable by scripts). Your preferences (language, theme, display) are kept in your browser. No advertising or analytics cookies, and fonts are served with the application: no data is sent to third parties when you visit.",
        ],
      },
      {
        title: "Your rights",
        paragraphs: [
          "You have the rights of access, rectification, erasure, portability, restriction and objection. From “My account”, you can download all your data (ZIP archive) and delete your account yourself.",
          `For any other request: ${PRIVACY_CONTACT}. You can also contact the data protection authority of your country (for example the CNIL in France).`,
        ],
      },
    ],
  },
};
