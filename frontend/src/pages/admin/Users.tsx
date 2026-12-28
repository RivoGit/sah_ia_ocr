import clsx from "clsx";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Search, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtInt, fmtMoney } from "@/lib/format";
import type { Credits, Doc } from "@/lib/types";
import { Alert, Loading, StatCard, StatStrip, StatusBadge } from "@/components/ui";
import { locale, plural, t } from "@/lib/i18n";

interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superadmin: boolean;
  email_verified: boolean;
  created_at: string;
  role: "owner" | "member" | null;
  owner_email: string | null;
  organizations: { id: string; name: string }[];
  plan_code: string | null;
  subscription_status: string | null;
  provider: string | null;
  credits: Credits | null;
  documents: number;
}

interface AdminUserDetail extends AdminUser {
  subscription: { plan_code: string; interval: string; status: string; provider: string; credits_renew_at: string | null };
  openai_cost_usd: number;
  seats: number;
  members: { id: string; email: string; full_name: string; role: "owner" | "member"; suspended: boolean; joined: boolean }[];
  ledger: { id: number; amount: number; bucket: string; kind: string; description: string; created_at: string }[];
  recent_documents: Doc[];
  payments: { id: string; provider: string; description: string; amount_cents: number; currency: string; created_at: string }[];
}

const PLAN_CODES = ["free", "starter", "pro", "business"];

export function AdminUsers() {
  const [q, setQ] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["admin", "users", q],
    queryFn: () => api<{ total: number; items: AdminUser[] }>(`/admin/users?q=${encodeURIComponent(q)}`),
  });
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl">{t("Utilisateurs")} {data && <span className="text-base text-muted">({data.total})</span>}</h2>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
          <input className="input w-64 pl-9" placeholder={t("E-mail ou nom…")} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </div>
      {isLoading ? (
        <Loading />
      ) : (
        <div className="card overflow-x-auto">
          <table className="ui-table w-full min-w-[820px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-[13px] text-muted">
                <th className="px-5 py-3 font-normal">{t("Utilisateur")}</th>
                <th className="px-3 py-3 font-normal">{t("Organisations")}</th>
                <th className="px-3 py-3 font-normal">{t("Plan")}</th>
                <th className="px-3 py-3 text-right font-normal">{t("Crédits")}</th>
                <th className="px-3 py-3 text-right font-normal">{t("Docs")}</th>
                <th className="px-3 py-3 font-normal">{t("Inscrit")}</th>
                <th className="px-3 py-3 font-normal">{t("État")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data?.items.map((u) => (
                <tr key={u.id} className="hover:bg-surface/60">
                  <td className="px-5 py-3">
                    <Link to={`/app/admin/users/${u.id}`} className="block text-ink hover:text-brand">
                      {u.full_name || u.email}
                      {u.is_superadmin && <ShieldCheck className="ml-1.5 inline h-3.5 w-3.5 text-brand" />}
                    </Link>
                    <div className="text-xs text-muted">{u.email}</div>
                  </td>
                  <td className="px-3 py-3 text-ink-soft">
                    <div className="max-w-[220px] truncate" title={u.organizations.map((o) => o.name).join(", ")}>
                      {u.organizations[0]?.name || "—"}{u.organizations.length > 1 && ` +${u.organizations.length - 1}`}
                    </div>
                    {u.owner_email && <div className="max-w-[220px] truncate text-xs text-muted">{t("Compte de {email}", { email: u.owner_email })}</div>}
                  </td>
                  <td className="px-3 py-3 capitalize">{u.plan_code}{u.provider === "admin" && <span className="ml-1 text-xs text-muted">{t("(offert)")}</span>}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{u.credits?.unlimited ? t("Illimités") : fmtInt(Math.max(u.credits?.available ?? 0, 0))}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{u.documents}</td>
                  <td className="px-3 py-3 text-muted">{fmtDate(u.created_at)}</td>
                  <td className="px-3 py-3">
                    <span className={clsx("badge", u.is_active ? "bg-ok/10 text-ok" : "bg-flare/10 text-flare")}>{u.is_active ? t("Actif") : t("Désactivé")}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function AdminUserDetail() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const { me } = useAuth();
  const { data } = useQuery({ queryKey: ["admin", "user", id], queryFn: () => api<AdminUserDetail>(`/admin/users/${id}`) });
  const [amount, setAmount] = useState("");
  const [bucket, setBucket] = useState<"pack" | "monthly">("pack");
  const [reason, setReason] = useState("");
  const [plan, setPlan] = useState("");
  const [password, setPassword] = useState("");
  const [resetUrl, setResetUrl] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  const done = (text: string) => {
    setMsg({ tone: "success", text });
    qc.invalidateQueries({ queryKey: ["admin"] });
    qc.invalidateQueries({ queryKey: ["me"] });
  };
  const fail = (e: unknown) => setMsg({ tone: "error", text: (e as Error).message });

  const credit = useMutation({
    mutationFn: () => api(`/admin/users/${id}/credits`, { method: "POST", json: { amount: Number(amount), bucket, description: reason } }),
    onSuccess: () => {
      done(Number(amount) > 0 ? t("{n} crédits ajoutés.", { n: Math.abs(Number(amount)) }) : t("{n} crédits retirés.", { n: Math.abs(Number(amount)) }));
      setAmount("");
      setReason("");
    },
    onError: fail,
  });
  const setPlanM = useMutation({
    mutationFn: () => api(`/admin/users/${id}/plan`, { method: "POST", json: { plan_code: plan } }),
    onSuccess: () => done(t("Plan {plan} attribué (sans paiement).", { plan })),
    onError: fail,
  });
  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) => api(`/admin/users/${id}`, { method: "PATCH", json: body }),
    onSuccess: (_r, body) => {
      if ("new_password" in body) setPassword("");
      done(t("Compte mis à jour."));
    },
    onError: fail,
  });

  const resetLink = useMutation({
    mutationFn: () => api<{ url: string }>(`/admin/users/${id}/reset-link`, { method: "POST" }),
    onSuccess: (r) => setResetUrl(r.url),
    onError: fail,
  });

  if (!data) return <Loading />;
  const self = me?.user.id === data.id;
  const owner = data.members.find((m) => m.role === "owner");

  return (
    <div>
      <Link to="/app/admin/users" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-brand">
        <ArrowLeft className="h-3.5 w-3.5" /> {t("Utilisateurs")}
      </Link>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <h2 className="text-[38px] leading-tight tracking-[-.02em]">{data.full_name || data.email}</h2>
        {data.is_superadmin && <span className="badge bg-brand-50 text-brand"><ShieldCheck className="h-3 w-3" /> {t("Super-admin")}</span>}
        {!data.is_active && <span className="badge bg-flare/10 text-flare">{t("Désactivé")}</span>}
        {!data.email_verified && <span className="badge bg-star/15 text-warn">{t("Adresse non confirmée")}</span>}
      </div>
      <p className="-mt-4 mb-6 text-sm text-muted">
        {t("{email} · inscrit le {date}", { email: data.email, date: fmtDate(data.created_at) })} · {data.organizations.map((o) => o.name).join(", ") || t("Aucune organisation")}
      </p>
      {msg && <div className="mb-4"><Alert tone={msg.tone}>{msg.text}</Alert></div>}

      <StatStrip className="sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label={t("Crédits disponibles")} value={data.credits?.unlimited ? t("Illimités") : fmtInt(Math.max(data.credits?.available ?? 0, 0))} hint={t("{m} mensuels · {p} packs", { m: fmtInt(data.credits?.monthly ?? 0), p: fmtInt(data.credits?.pack ?? 0) })} />
        <StatCard label={t("Plan")} value={<span className="capitalize">{data.subscription.plan_code}</span>} hint={`${data.subscription.status} · ${data.subscription.provider}`} />
        <StatCard label={t("Documents")} value={fmtInt(data.documents)} />
        <StatCard label={t("Coût OpenAI total")} value={new Intl.NumberFormat(locale(), { style: "currency", currency: "USD" }).format(data.openai_cost_usd)} />
      </StatStrip>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        {data.role === "member" ? (
        <div className="lg:col-span-2">
          <Alert tone="info">
            {t("Cet utilisateur a été ajouté par un client : plan et crédits se règlent sur la fiche du propriétaire.")}{" "}
            {owner && <Link to={`/app/admin/users/${owner.id}`} className="link">{owner.full_name || owner.email}</Link>}
          </Alert>
        </div>
        ) : (
        <>
        <div className="card p-5">
          <h3 className="mb-3 text-xl">{t("Ajuster les crédits")}</h3>
          <div className="space-y-3">
            <div className="flex gap-2">
              <input className="input" type="number" placeholder={t("ex : 500 ou -100")} value={amount} onChange={(e) => setAmount(e.target.value)} />
              <select className="input w-32" value={bucket} onChange={(e) => setBucket(e.target.value as "pack" | "monthly")}>
                <option value="pack">{t("Pack")}</option>
                <option value="monthly">{t("Mensuel")}</option>
              </select>
            </div>
            <input className="input" placeholder={t("Motif (geste commercial, test…)")} value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className="btn-primary w-full" disabled={!amount || Number(amount) === 0 || credit.isPending} onClick={() => credit.mutate()}>
              {t("Appliquer")}
            </button>
            <p className="text-xs text-muted">{t("Les crédits « mensuels » expirent au prochain renouvellement, les « packs » après 12 mois.")}</p>
          </div>
        </div>

        <div className="card p-5">
          <h3 className="mb-3 text-xl">{t("Changer de plan")}</h3>
          <div className="space-y-3">
            <select className="input" value={plan || data.subscription.plan_code} onChange={(e) => setPlan(e.target.value)}>
              {PLAN_CODES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <button className="btn-primary w-full" disabled={!plan || plan === data.subscription.plan_code || setPlanM.isPending} onClick={() => setPlanM.mutate()}>
              {t("Attribuer sans paiement")}
            </button>
            <p className="text-xs text-muted">{t("Les crédits mensuels du nouveau plan sont attribués immédiatement.")}</p>
          </div>
        </div>
        </>
        )}

        <div className="card p-5">
          <h3 className="mb-3 text-xl">{t("Compte")}</h3>
          <div className="space-y-3">
            <div className="flex gap-2">
              <button className={data.is_active ? "btn-danger flex-1" : "btn-secondary flex-1"} disabled={self} onClick={() => patch.mutate({ is_active: !data.is_active })}>
                {data.is_active ? t("Désactiver") : t("Réactiver")}
              </button>
              <button className="btn-secondary flex-1" disabled={self} onClick={() => patch.mutate({ is_superadmin: !data.is_superadmin })}>
                {data.is_superadmin ? t("Retirer admin") : t("Rendre admin")}
              </button>
            </div>
            <div className="flex gap-2">
              <input className="input" type="password" autoComplete="new-password" placeholder={t("Nouveau mot de passe")} value={password} onChange={(e) => setPassword(e.target.value)} />
              <button className="btn-secondary" disabled={password.length < 8} onClick={() => patch.mutate({ new_password: password })}>
                {t("Définir")}
              </button>
            </div>
            {!data.email_verified && (
              <button className="btn-secondary w-full" onClick={() => patch.mutate({ email_verified: true })}>
                {t("Marquer l'adresse comme confirmée")}
              </button>
            )}
            <button className="btn-secondary w-full" disabled={resetLink.isPending} onClick={() => resetLink.mutate()}>
              {t("Créer un lien de réinitialisation")}
            </button>
            {resetUrl && (
              <div className="space-y-1.5">
                <div className="flex gap-2">
                  <input className="input text-xs" readOnly value={resetUrl} onFocus={(e) => e.target.select()} aria-label={t("Lien de réinitialisation")} />
                  <button className="btn-secondary" onClick={() => navigator.clipboard?.writeText(resetUrl)}>{t("Copier")}</button>
                </div>
                <p className="text-xs text-muted">{t("Valable 1 heure, usage unique. Transmettez-le à l'utilisateur par un canal sûr.")}</p>
              </div>
            )}
            <p className="text-xs text-muted">{t("Changer le mot de passe ou désactiver le compte ferme toutes ses sessions.")}</p>
            {self && <p className="text-xs text-muted">{t("Vous ne pouvez pas désactiver votre propre compte ni retirer vos droits.")}</p>}
          </div>
        </div>
      </div>

      {data.role === "owner" && data.members.length > 1 && (
        <div className="mt-6">
          <h3 className="mb-3 text-xl">{t("Utilisateurs du compte")} <span className="text-base text-muted">({data.members.filter((m) => !m.suspended).length} / {data.seats})</span></h3>
          <div className="card ui-list divide-y divide-line">
            {data.members.map((m) => (
              <div key={m.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5 text-sm">
                <Link to={`/app/admin/users/${m.id}`} className="min-w-0 break-all text-ink hover:text-brand">{m.full_name || m.email} <span className="text-xs text-muted">· {m.email}</span></Link>
                <span className="text-xs text-muted">{m.role === "owner" ? t("Propriétaire") : m.suspended ? t("Suspendu") : m.joined ? t("Actif") : t("Invitation en attente")}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h3 className="mb-3 text-xl">{t("Mouvements de crédits")}</h3>
          <div className="card ui-list max-h-[420px] divide-y divide-line overflow-y-auto">
            {data.ledger.map((e) => (
              <div key={e.id} className="flex items-center justify-between gap-4 px-5 py-2.5 text-sm">
                <div className="min-w-0">
                  <div className="truncate text-ink">{e.description}</div>
                  <div className="text-xs text-muted">{fmtDate(e.created_at, true)} · {e.kind} · {e.bucket}</div>
                </div>
                <span className={clsx("shrink-0 tabular-nums font-normal", e.amount > 0 ? "text-ok" : "text-ink-soft")}>
                  {e.amount > 0 ? "+" : ""}{fmtInt(e.amount)}
                </span>
              </div>
            ))}
          </div>
        </div>
        <div>
          <h3 className="mb-3 text-xl">{t("Documents récents")}</h3>
          <div className="card ui-list max-h-[420px] divide-y divide-line overflow-y-auto">
            {data.recent_documents.length === 0 && <div className="p-5 text-sm text-muted">{t("Aucun document.")}</div>}
            {data.recent_documents.map((d) => (
              <div key={d.id} className="flex items-center justify-between gap-3 px-5 py-2.5 text-sm">
                <div className="min-w-0">
                  <div className="truncate text-ink">{d.filename}</div>
                  <div className="text-xs text-muted">{d.template_name || t("Auto")} · {t("{n} p.", { n: d.page_count })} · {plural(d.credits_charged, "{n} crédit", "{n} crédits")}</div>
                </div>
                <StatusBadge status={d.status} label={d.status_label} />
              </div>
            ))}
          </div>
          {data.payments.length > 0 && (
            <>
              <h3 className="mb-3 mt-6 text-xl">{t("Paiements")}</h3>
              <div className="card ui-list divide-y divide-line">
                {data.payments.map((p) => (
                  <div key={p.id} className="flex justify-between px-5 py-2.5 text-sm">
                    <span>{p.description} <span className="text-xs text-muted">· {p.provider} · {fmtDate(p.created_at)}</span></span>
                    <span className="tabular-nums text-ink">{fmtMoney(p.amount_cents, p.currency)}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
