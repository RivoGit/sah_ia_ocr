import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Laptop, LogOut, MailWarning, Smartphone } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import { plural, t } from "@/lib/i18n";
import { Alert, PageHeader, Spinner } from "@/components/ui";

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
      <PageHeader eyebrow={t("Compte")} title={t("Mon compte")} subtitle={t("Votre adresse, votre mot de passe et les appareils connectés.")} />

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-6">
          <h3 className="mb-4 text-xl">{t("Adresse e-mail")}</h3>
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

        <form className="card space-y-3 p-6" onSubmit={submit}>
          <h3 className="mb-1 text-xl">{t("Changer le mot de passe")}</h3>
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
            <h3 className="text-xl">{t("Sessions actives")}</h3>
            <p className="text-sm font-light text-muted">{t("Fermez une session que vous ne reconnaissez pas, puis changez votre mot de passe.")}</p>
          </div>
          <button className="btn-secondary" disabled={!others || revokeOthers.isPending} onClick={() => revokeOthers.mutate()}>
            <LogOut className="h-4 w-4" /> {t("Fermer les autres sessions")}
          </button>
        </div>
        {sessionMsg && <div className="mb-3"><Alert tone="success">{sessionMsg}</Alert></div>}
        <div className="card divide-y divide-line">
          {sessions.isLoading && <div className="p-5"><Spinner /></div>}
          {(sessions.data || []).map((s) => {
            const d = device(s.user_agent);
            const Icon = d.mobile ? Smartphone : Laptop;
            return (
              <div key={s.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
                <Icon className="h-5 w-5 text-muted" strokeWidth={1.6} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-sm text-ink">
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
    </div>
  );
}
