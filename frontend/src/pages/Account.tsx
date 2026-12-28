import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { BadgeCheck, Download, Laptop, LogOut, MailWarning, Smartphone, Trash2 } from "lucide-react";
import { api, download } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import { plural, t } from "@/lib/i18n";
import { Alert, Modal, PageHeader, Spinner } from "@/components/ui";

interface SessionRow {
  id: string;
  current: boolean;
  ip: string;
  user_agent: string;
  created_at: string;
  last_used_at: string;
}

/** Libellé lisible d'un navigateur à partir de son User-Agent (« Chrome · Windows »). */
function device(ua: string): { label: string; mobile: boolean } {
  const browser = /Edg\//.test(ua) ? "Edge" : /OPR\//.test(ua) ? "Opera" : /Firefox\//.test(ua) ? "Firefox"
    : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "";
  const os = /Windows/.test(ua) ? "Windows" : /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iOS"
    : /Mac OS X/.test(ua) ? "macOS" : /Linux/.test(ua) ? "Linux" : "";
  const label = [browser, os].filter(Boolean).join(" · ") || t("Appareil inconnu");
  return { label, mobile: /Mobile|Android|iPhone/.test(ua) };
}

/** Section RGPD : conservation, export et suppression des données. */
function MyData() {
  const { me, isOwner, logout } = useAuth();
  const navigate = useNavigate();
  const { data: retention } = useQuery({
    queryKey: ["retention"],
    queryFn: () => api<{ plan: string; history_days: number | null }>("/account/retention"),
  });
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const word = t("SUPPRIMER");
  const remove = useMutation({
    mutationFn: () => api("/account/delete", { method: "POST", json: { password, confirm } }),
    onSuccess: async () => {
      await logout();
      navigate("/", { replace: true });
    },
  });

  async function exportData() {
    setExporting(true);
    setExportError("");
    try {
      await download("/account/export");
    } catch (e) {
      setExportError((e as Error).message);
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="mt-8 grid gap-6 lg:grid-cols-2">
      <div className="card p-6 md:p-7">
        <h3 className="mb-1 text-[23px] leading-tight">{t("Mes données")}</h3>
        <p className="mb-4 text-sm font-light text-muted">
          {!isOwner
            ? t("Les documents que vous importez appartiennent au propriétaire du compte.")
            : retention?.history_days
            ? t("Vos documents et leurs données sont conservés {n} jours avec votre plan, puis supprimés automatiquement.", { n: retention.history_days })
            : t("Vos documents et leurs données sont conservés tant que votre compte existe ; vous pouvez les supprimer à tout moment.")}
        </p>
        <button className="btn-secondary" disabled={exporting} onClick={exportData}>
          {exporting ? <Spinner /> : <Download className="h-4 w-4" />} {t("Télécharger mes données")}
        </button>
        <p className="mt-2 text-xs text-muted">{isOwner ? t("Archive ZIP : profil, documents et fichiers d'origine, données extraites, crédits, paiements, historique de sécurité.") : t("Archive ZIP : votre profil et votre historique de sécurité.")}</p>
        <p className="mt-3 text-xs"><Link to="/confidentialite" className="link">{t("Politique de confidentialité")}</Link></p>
        {exportError && <div className="mt-3"><Alert tone="error">{exportError}</Alert></div>}
      </div>
      <div className="card border-flare/30 p-6">
        <h3 className="mb-1 text-[23px] leading-tight">{t("Supprimer mon compte")}</h3>
        <p className="mb-4 text-sm font-light text-muted">
          {isOwner
            ? t("Supprime définitivement votre compte, vos documents, vos fichiers et vos crédits restants. Cette action est irréversible : téléchargez vos données avant si besoin.")
            : t("Supprime définitivement votre compte. Les documents que vous avez importés restent dans les organisations.")}
        </p>
        <button className="btn-danger" onClick={() => setOpen(true)}>
          <Trash2 className="h-4 w-4" /> {t("Supprimer mon compte")}
        </button>
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title={t("Supprimer définitivement le compte ?")}>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            remove.mutate();
          }}
        >
          <Alert tone="warning">
            {isOwner ? t("Tous vos documents et données seront effacés. Les crédits restants sont perdus.") : t("Vous n'aurez plus accès à aucune organisation.")}
            {me?.account.can_manage && ` ${t("Toutes vos organisations et tous les utilisateurs ajoutés seront supprimés aussi.")}`}
          </Alert>
          {remove.isError && <Alert tone="error">{(remove.error as Error).message}</Alert>}
          <div>
            <label className="label" htmlFor="del-pwd">{t("Mot de passe actuel")}</label>
            <input id="del-pwd" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="del-confirm">{t("Tapez {word} pour confirmer", { word })}</label>
            <input id="del-confirm" className="input" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" className="btn-secondary" onClick={() => setOpen(false)}>{t("Annuler")}</button>
            <button className="btn-danger" disabled={confirm.trim().toUpperCase() !== word || !password || remove.isPending}>
              {remove.isPending && <Spinner />} {t("Supprimer définitivement")}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export default function Account() {
  const { me } = useAuth();
  const qc = useQueryClient();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api<SessionRow[]>("/auth/sessions") });
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [sessionMsg, setSessionMsg] = useState("");

  const change = useMutation({
    mutationFn: () =>
      api<{ other_sessions_closed: number }>("/auth/change-password", {
        method: "POST",
        json: { current_password: form.current, new_password: form.next },
      }),
    onSuccess: (r) => {
      setForm({ current: "", next: "", confirm: "" });
      setMsg({
        tone: "success",
        text: `${t("Mot de passe modifié.")} ${plural(r.other_sessions_closed, "{n} autre session fermée.", "{n} autres sessions fermées.")}`,
      });
      qc.invalidateQueries({ queryKey: ["sessions"] });
    },
    onError: (e) => setMsg({ tone: "error", text: (e as Error).message }),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api(`/auth/sessions/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSessionMsg(t("Session fermée."));
      qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const revokeOthers = useMutation({
    mutationFn: () => api<{ revoked: number }>("/auth/logout-all", { method: "POST" }),
    onSuccess: (r) => {
      setSessionMsg(plural(r.revoked, "{n} session fermée.", "{n} sessions fermées."));
      qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const resend = useMutation({ mutationFn: () => api("/auth/resend-verification", { method: "POST" }) });

  function submit(e: FormEvent) {
    e.preventDefault();
    if (form.next !== form.confirm) return setMsg({ tone: "error", text: t("Les deux mots de passe ne correspondent pas.") });
    setMsg(null);
    change.mutate();
  }

  const others = (sessions.data || []).filter((s) => !s.current).length;

  return (
    <div>
      <PageHeader title={t("Mon compte")} subtitle={t("Votre adresse, votre mot de passe et les appareils connectés.")} />

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className="card p-6 md:p-7">
          <h3 className="mb-4 text-[23px] leading-tight">{t("Adresse e-mail")}</h3>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-ink">{me?.user.email}</span>
            {me?.user.email_verified ? (
              <span className="badge bg-ok/10 text-ok"><BadgeCheck className="h-3 w-3" /> {t("Confirmée")}</span>
            ) : (
              <span className="badge bg-star/15 text-warn"><MailWarning className="h-3 w-3" /> {t("Non confirmée")}</span>
            )}
          </div>
          {me && !me.user.email_verified && me.require_email_verification && (
            <div className="mt-4 space-y-3">
              <p className="text-sm font-light text-muted">{t("Confirmez votre adresse pour pouvoir lancer des traitements. Le lien est valable 3 jours.")}</p>
              {resend.isSuccess ? (
                <Alert tone="success">{t("E-mail envoyé : ouvrez le lien qu'il contient.")}</Alert>
              ) : (
                <button className="btn-secondary" disabled={resend.isPending} onClick={() => resend.mutate()}>
                  {resend.isPending && <Spinner />} {t("Renvoyer l'e-mail de confirmation")}
                </button>
              )}
              {resend.isError && <Alert tone="error">{(resend.error as Error).message}</Alert>}
            </div>
          )}
        </div>

        <form className="card space-y-4 p-6 md:p-7" onSubmit={submit}>
          <h3 className="mb-1 text-[23px] leading-tight">{t("Changer le mot de passe")}</h3>
          <p className="text-sm font-light text-muted">{t("Vos autres sessions seront fermées ; celle-ci reste ouverte.")}</p>
          {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
          <div>
            <label className="label" htmlFor="cur">{t("Mot de passe actuel")}</label>
            <input id="cur" className="input" type="password" autoComplete="current-password" required value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="new">{t("Nouveau mot de passe")}</label>
              <input id="new" className="input" type="password" autoComplete="new-password" minLength={8} required value={form.next} onChange={(e) => setForm({ ...form, next: e.target.value })} />
            </div>
            <div>
              <label className="label" htmlFor="conf">{t("Confirmer le mot de passe")}</label>
              <input id="conf" className="input" type="password" autoComplete="new-password" minLength={8} required value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} />
            </div>
          </div>
          <button className="btn-primary" disabled={change.isPending}>
            {change.isPending && <Spinner />} {t("Modifier le mot de passe")}
          </button>
        </form>
      </div>

      <div className="mt-8">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-[23px] leading-tight">{t("Sessions actives")}</h3>
            <p className="text-sm font-light text-muted">{t("Fermez une session que vous ne reconnaissez pas, puis changez votre mot de passe.")}</p>
          </div>
          <button className="btn-secondary" disabled={!others || revokeOthers.isPending} onClick={() => revokeOthers.mutate()}>
            <LogOut className="h-4 w-4" /> {t("Fermer les autres sessions")}
          </button>
        </div>
        {sessionMsg && <div className="mb-3"><Alert tone="success">{sessionMsg}</Alert></div>}
        <div className="card ui-list divide-y divide-line">
          {sessions.isLoading && <div className="p-5"><Spinner /></div>}
          {(sessions.data || []).map((s) => {
            const d = device(s.user_agent);
            const Icon = d.mobile ? Smartphone : Laptop;
            return (
              <div key={s.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
                <span className="ui-hex ui-hex-mark"><Icon className="h-5 w-5" strokeWidth={1.6} /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-[15px] text-ink">
                    {d.label}
                    {s.current && <span className="badge bg-brand-50 text-brand">{t("Cette session")}</span>}
                  </div>
                  <div className="text-xs text-muted">
                    {t("IP {ip} · ouverte le {created} · dernière activité {last}", {
                      ip: s.ip || "—",
                      created: fmtDate(s.created_at),
                      last: fmtDate(s.last_used_at, true),
                    })}
                  </div>
                </div>
                {!s.current && (
                  <button className="btn-ghost text-sm" disabled={revoke.isPending} onClick={() => revoke.mutate(s.id)}>
                    {t("Fermer")}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </div>
      <MyData />
    </div>
  );
}
