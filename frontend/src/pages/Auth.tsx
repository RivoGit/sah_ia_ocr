import { useEffect, useRef, useState, type FormEvent, type InputHTMLAttributes, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Building2, Eye, EyeOff, Lock, Mail, ShieldCheck, User } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Logo } from "@/components/Logo";
import HeroDemo from "@/components/landing/HeroDemo";
import { Alert, Spinner } from "@/components/ui";
import { LangSwitch } from "@/components/LangSwitch";
import { rich, t } from "@/lib/i18n";

/** Connexion, inscription, mot de passe : le formulaire, et sur grand écran la démonstration de l'accueil. */
function Shell({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="grid min-h-full xl:grid-cols-[1fr_1.3fr]">
      <div className="relative flex flex-col px-5 py-6 md:px-12 md:py-8">
        <div className="flex items-center justify-between gap-4">
          <Link to="/">
            <Logo />
          </Link>
          <LangSwitch />
        </div>
        <div className="ui-page mx-auto flex w-full max-w-[420px] flex-1 flex-col justify-center py-14">
          <h1 className="text-[46px] leading-[1.04] tracking-[-.025em] md:text-[56px]">{title}</h1>
          <p className="mb-10 mt-3 text-[17px] font-light leading-relaxed text-muted">{subtitle}</p>
          {children}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] font-light text-muted">
          <span>© {new Date().getFullYear()} Sahaza Group · <Link to="/confidentialite" className="hover:text-brand">{t("Confidentialité")}</Link></span>
          <a href="https://www.sahaza-group.com/" target="_blank" rel="noreferrer" className="hover:text-brand">sahaza-group.com</a>
        </div>
      </div>
      <aside className="relative hidden overflow-hidden border-l border-line bg-brand-50 xl:block">
        <div className="lp-hex -inset-x-40 -inset-y-32" />
        <div className="relative mx-auto flex h-full max-w-[760px] flex-col justify-center gap-10 px-12 py-12 [@media(max-height:820px)]:gap-4 [@media(max-height:820px)]:py-6">
          <p className="max-w-[560px] text-balance font-title text-[40px] font-extralight leading-[1.1] [@media(max-height:820px)]:text-[30px] tracking-[-.02em] text-ink">
            {rich(t("Vos documents deviennent des données <em>fiables</em>, en quelques secondes."), { em: (c) => <em className="text-brand">{c}</em> })}
          </p>
          <HeroDemo />
          <p className="flex items-center gap-2.5 text-[15px] font-light text-ink-soft">
            <ShieldCheck className="h-[18px] w-[18px] shrink-0 text-brand" strokeWidth={1.6} /> {t("Vos documents restent privés à votre espace")}
          </p>
        </div>
      </aside>
    </div>
  );
}

/** Champ avec icône à gauche ; affichage du mot de passe pour type="password". */
function Field({ label, icon: Icon, hint, ...props }: { label: ReactNode; icon: typeof Mail; hint?: string } & InputHTMLAttributes<HTMLInputElement>) {
  const [show, setShow] = useState(false);
  const isPwd = props.type === "password";
  return (
    <div>
      <label className="label" htmlFor={props.id}>{label}</label>
      <div className="relative">
        <Icon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" strokeWidth={1.6} />
        <input {...props} type={isPwd && show ? "text" : props.type} className="input h-12 pl-10 pr-10 text-[15px]" />
        {isPwd && (
          <button
            type="button"
            tabIndex={-1}
            onClick={() => setShow(!show)}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:text-ink"
            aria-label={show ? t("Masquer le mot de passe") : t("Afficher le mot de passe")}
          >
            {show ? <EyeOff className="h-4 w-4" strokeWidth={1.6} /> : <Eye className="h-4 w-4" strokeWidth={1.6} />}
          </button>
        )}
      </div>
      {hint && <p className="mt-1 text-xs font-light text-muted">{hint}</p>}
    </div>
  );
}


/** Retour après connexion : uniquement une page interne de l'application (jamais un autre site). */
function safeRedirect(from: string | undefined): string {
  if (!from || !from.startsWith("/app") || /[\\\s]|\/\/|%2f|%5c/i.test(from)) return "/app";
  return from;
}

export function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      navigate(safeRedirect((location.state as { from?: string })?.from), { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={t("Bon retour")} subtitle={t("Connectez-vous à votre espace SAH-IA OCR.")}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert tone="error">{error}</Alert>}
        <Field id="email" label={t("E-mail")} icon={Mail} type="email" autoComplete="email" placeholder={t("vous@entreprise.com")} required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field id="password" label={t("Mot de passe")} icon={Lock} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <div className="text-right text-sm">
          <Link to="/forgot-password" className="link font-light">{t("Mot de passe oublié ?")}</Link>
        </div>
        <button className="btn-primary h-12 w-full text-[15.5px] !mt-6" disabled={busy}>
          {busy && <Spinner />} {t("Se connecter")}
        </button>
      </form>
      <p className="mt-8 border-t border-line pt-6 text-center text-sm font-light text-muted">
        {t("Pas encore de compte ?")} <Link to="/register" className="link">{t("Créer un compte gratuit")}</Link>
      </p>
    </Shell>
  );
}

export function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", company: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await register(form);
      navigate("/app", { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={t("Créer un compte")} subtitle={t("50 crédits offerts chaque mois, sans carte bancaire.")}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert tone="error">{error}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="full_name" label={t("Nom complet")} icon={User} autoComplete="name" required value={form.full_name} onChange={set("full_name")} />
          <Field id="company" label={<>{t("Entreprise")} <span className="font-light text-muted">{t("(optionnel)")}</span></>} icon={Building2} autoComplete="organization" value={form.company} onChange={set("company")} />
        </div>
        <Field id="email" label={t("E-mail professionnel")} icon={Mail} type="email" autoComplete="email" placeholder={t("vous@entreprise.com")} required value={form.email} onChange={set("email")} />
        <Field id="password" label={t("Mot de passe")} icon={Lock} type="password" autoComplete="new-password" minLength={8} required value={form.password} onChange={set("password")} hint={t("8 caractères minimum.")} />
        <p className="text-xs font-light text-muted">
          {rich(t("En créant un compte, vous acceptez notre <a>politique de confidentialité</a>."), {
            a: (c) => <Link to="/confidentialite" target="_blank" className="link">{c}</Link>,
          })}
        </p>
        <button className="btn-primary h-12 w-full text-[15.5px] !mt-4" disabled={busy}>
          {busy && <Spinner />} {t("Créer mon compte")}
        </button>
      </form>
      <p className="mt-8 border-t border-line pt-6 text-center text-sm font-light text-muted">
        {t("Déjà inscrit ?")} <Link to="/login" className="link">{t("Se connecter")}</Link>
      </p>
    </Shell>
  );
}

function BackToLogin() {
  return (
    <p className="mt-8 border-t border-line pt-6 text-center text-sm font-light text-muted">
      <Link to="/login" className="link">{t("Retour à la connexion")}</Link>
    </p>
  );
}

export function ForgotPassword() {
  const { data: config } = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ mail_enabled: boolean }>("/auth/config") });
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/auth/forgot-password", { method: "POST", json: { email } });
      setSent(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={t("Mot de passe oublié")} subtitle={t("Recevez un lien pour choisir un nouveau mot de passe.")}>
      {!config ? (
        <Spinner />
      ) : !config.mail_enabled ? (
        <Alert tone="info">
          {t("L'envoi d'e-mails n'est pas encore disponible. Contactez votre administrateur : il peut vous transmettre un lien de réinitialisation.")}
        </Alert>
      ) : sent ? (
        <Alert tone="success">
          {t("Si un compte existe pour cette adresse, un e-mail avec un lien de réinitialisation vient d'être envoyé. Le lien est valable 1 heure ; pensez à vérifier vos courriers indésirables.")}
        </Alert>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert tone="error">{error}</Alert>}
          <Field id="email" label={t("E-mail")} icon={Mail} type="email" autoComplete="email" placeholder={t("vous@entreprise.com")} required value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className="btn-primary h-12 w-full text-[15.5px] !mt-6" disabled={busy}>
            {busy && <Spinner />} {t("Envoyer le lien")}
          </button>
        </form>
      )}
      <BackToLogin />
    </Shell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password !== confirm) return setError(t("Les deux mots de passe ne correspondent pas."));
    setBusy(true);
    setError("");
    try {
      await api("/auth/reset-password", { method: "POST", json: { token, password } });
      setDone(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell title={t("Nouveau mot de passe")} subtitle={t("Choisissez le mot de passe de votre compte SAH-IA OCR.")}>
      {!token ? (
        <Alert tone="error">{t("Lien incomplet : ouvrez le lien reçu en entier, ou refaites une demande.")}</Alert>
      ) : done ? (
        <>
          <Alert tone="success">{t("Mot de passe modifié. Toutes vos sessions ont été fermées : connectez-vous avec le nouveau mot de passe.")}</Alert>
          <Link to="/login" className="btn-primary mt-6 h-12 w-full text-[15.5px]">{t("Se connecter")}</Link>
        </>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert tone="error">{error}</Alert>}
          <Field id="password" label={t("Nouveau mot de passe")} icon={Lock} type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} hint={t("8 caractères minimum.")} />
          <Field id="confirm" label={t("Confirmer le mot de passe")} icon={Lock} type="password" autoComplete="new-password" minLength={8} required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          <button className="btn-primary h-12 w-full text-[15.5px] !mt-6" disabled={busy}>
            {busy && <Spinner />} {t("Enregistrer le mot de passe")}
          </button>
        </form>
      )}
      <BackToLogin />
    </Shell>
  );
}

export function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const { authed } = useAuth();
  const [state, setState] = useState<"pending" | "ok" | "error">(token ? "pending" : "error");
  const [error, setError] = useState(token ? "" : t("Lien incomplet : ouvrez le lien reçu en entier."));
  const sent = useRef(false);

  useEffect(() => {
    if (!token || sent.current) return;
    sent.current = true; // une seule tentative (le lien ne sert qu'une fois)
    api("/auth/verify-email", { method: "POST", json: { token } })
      .then(() => setState("ok"))
      .catch((err) => {
        setState("error");
        setError((err as Error).message);
      });
  }, [token]);

  return (
    <Shell title={t("Confirmation de l'adresse")} subtitle={t("Dernière étape avant vos premiers traitements.")}>
      {state === "pending" && <Spinner />}
      {state === "ok" && <Alert tone="success">{t("Adresse e-mail confirmée. Vous pouvez lancer vos traitements.")}</Alert>}
      {state === "error" && <Alert tone="error">{error}</Alert>}
      {state !== "pending" && (
        <Link to={authed ? "/app" : "/login"} className="btn-primary mt-6 h-12 w-full text-[15.5px]">
          {authed ? t("Aller à mon espace") : t("Se connecter")}
        </Link>
      )}
    </Shell>
  );
}

/** Activation d'un compte créé par le propriétaire : l'utilisateur choisit son mot de passe et entre aussitôt. */
export function AcceptInvitation() {
  const { acceptInvite } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const info = useQuery({
    queryKey: ["auth-config", "invitation", token],
    queryFn: () => api<{ email: string; full_name: string; invited_by: string }>("/auth/invitation", { method: "POST", json: { token } }),
    enabled: !!token,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const [name, setName] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password !== confirm) return setError(t("Les deux mots de passe ne correspondent pas."));
    setBusy(true);
    setError("");
    try {
      await acceptInvite({ token, password, full_name: name ?? info.data?.full_name ?? "" });
      navigate("/app", { replace: true });
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <Shell
      title={t("Activer votre compte")}
      subtitle={info.data ? t("{name} vous donne accès à ses organisations sur SAH-IA OCR.", { name: info.data.invited_by }) : t("Choisissez le mot de passe de votre compte SAH-IA OCR.")}
    >
      {!token ? (
        <Alert tone="error">{t("Lien incomplet : ouvrez le lien reçu en entier.")}</Alert>
      ) : info.isError ? (
        <Alert tone="error">{(info.error as Error).message}</Alert>
      ) : !info.data ? (
        <Spinner />
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert tone="error">{error}</Alert>}
          <Field id="email" label={t("E-mail")} icon={Mail} type="email" autoComplete="username" readOnly value={info.data.email} hint={t("Vous vous connecterez avec cette adresse.")} />
          <Field id="full_name" label={t("Nom complet")} icon={User} autoComplete="name" value={name ?? info.data.full_name} onChange={(e) => setName(e.target.value)} />
          <Field id="password" label={t("Mot de passe")} icon={Lock} type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} hint={t("8 caractères minimum.")} />
          <Field id="confirm" label={t("Confirmer le mot de passe")} icon={Lock} type="password" autoComplete="new-password" minLength={8} required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          <p className="text-xs font-light text-muted">
            {rich(t("En activant votre compte, vous acceptez notre <a>politique de confidentialité</a>."), {
              a: (c) => <Link to="/confidentialite" target="_blank" className="link">{c}</Link>,
            })}
          </p>
          <button className="btn-primary h-12 w-full text-[15.5px] !mt-6" disabled={busy}>
            {busy && <Spinner />} {t("Activer mon compte")}
          </button>
        </form>
      )}
      <BackToLogin />
    </Shell>
  );
}
