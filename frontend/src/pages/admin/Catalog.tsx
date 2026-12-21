import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDate, fmtInt, fmtMoney } from "@/lib/format";
import type { Doc, Template } from "@/lib/types";
import { Alert, Segmented, Spinner, StatusBadge } from "@/components/ui";
import { TemplateEditor, type TemplateDraft } from "@/pages/Templates";
import { locale, t, tk } from "@/lib/i18n";

const Loading = () => (
  <div className="grid h-40 place-items-center text-muted">
    <Spinner className="h-6 w-6" />
  </div>
);

// ---------------------------------------------------------------- documents

export function AdminDocuments() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["admin", "documents", q, status],
    queryFn: () =>
      api<{ items: (Doc & { user_email: string | null; cost_usd: number })[] }>(
        `/admin/documents?q=${encodeURIComponent(q)}${status ? `&status_filter=${status}` : ""}`,
      ),
  });
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl">{t("Tous les documents")}</h2>
        <div className="flex flex-wrap gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input className="input w-60 pl-9" placeholder={t("Fichier ou e-mail…")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Segmented
            value={status}
            onChange={setStatus}
            options={[
              { value: "", label: t("Tous") },
              { value: "queued,processing", label: t("En cours") },
              { value: "review,validated", label: t("Traités") },
              { value: "failed,insufficient_credits", label: t("Erreurs") },
            ]}
          />
        </div>
      </div>
      {isLoading ? (
        <Loading />
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs uppercase tracking-wider text-muted">
                <th className="px-5 py-3 font-medium">{t("Fichier")}</th>
                <th className="px-3 py-3 font-medium">{t("Utilisateur")}</th>
                <th className="px-3 py-3 font-medium">{t("Modèle")}</th>
                <th className="px-3 py-3 text-right font-medium">{t("Pages")}</th>
                <th className="px-3 py-3 text-right font-medium">{t("Crédits")}</th>
                <th className="px-3 py-3 text-right font-medium">{t("Coût IA")}</th>
                <th className="px-3 py-3 font-medium">{t("Statut")}</th>
                <th className="px-3 py-3 font-medium">{t("Date")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data?.items.length === 0 && (
                <tr><td colSpan={8} className="px-5 py-10 text-center text-muted">{t("Aucun document.")}</td></tr>
              )}
              {data?.items.map((d) => (
                <tr key={d.id}>
                  <td className="max-w-[260px] px-5 py-3">
                    <div className="truncate text-ink">{d.filename}</div>
                    {d.error && <div className="truncate text-xs text-flare" title={d.error}>{d.error}</div>}
                  </td>
                  <td className="px-3 py-3 text-muted">{d.user_email}</td>
                  <td className="px-3 py-3">{d.template_name || t("Auto")}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{d.page_count}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{d.credits_charged}</td>
                  <td className="px-3 py-3 text-right tabular-nums text-muted">{d.cost_usd ? new Intl.NumberFormat(locale(), { style: "currency", currency: "USD", minimumFractionDigits: 3 }).format(d.cost_usd) : "—"}</td>
                  <td className="px-3 py-3"><StatusBadge status={d.status} label={d.status_label} /></td>
                  <td className="px-3 py-3 text-muted">{fmtDate(d.created_at, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- plans

interface AdminPlan {
  code: string;
  name: string;
  description: string;
  price_monthly_cents: number;
  price_yearly_cents: number;
  monthly_credits: number;
  seats: number;
  is_public: boolean;
  features: { custom_templates?: boolean; accurate_mode?: boolean; api?: boolean; chatbot?: boolean; organizations?: boolean; highlights?: string[] };
}

const FEATURES: { key: "custom_templates" | "accurate_mode" | "api" | "chatbot" | "organizations"; label: string }[] = [
  { key: "custom_templates", label: tk("Modèles personnalisés") },
  { key: "accurate_mode", label: tk("Mode Précis") },
  { key: "api", label: tk("API (bientôt)") },
  { key: "chatbot", label: "OCR Assistant" },
  { key: "organizations", label: tk("Organisations et utilisateurs") },
];

function PlanCard({ plan }: { plan: AdminPlan }) {
  const qc = useQueryClient();
  const [p, setP] = useState({
    name: plan.name,
    description: plan.description,
    monthly: (plan.price_monthly_cents / 100).toString(),
    yearly: (plan.price_yearly_cents / 100).toString(),
    credits: plan.monthly_credits.toString(),
    seats: plan.seats.toString(),
    is_public: plan.is_public,
    custom_templates: !!plan.features.custom_templates,
    accurate_mode: !!plan.features.accurate_mode,
    api: !!plan.features.api,
    chatbot: !!plan.features.chatbot,
    organizations: !!plan.features.organizations,
    highlights: (plan.features.highlights || []).join("\n"),
  });
  const save = useMutation({
    mutationFn: () =>
      api(`/admin/plans/${plan.code}`, {
        method: "PUT",
        json: {
          name: p.name,
          description: p.description,
          price_monthly_cents: Math.round(Number(p.monthly.replace(",", ".")) * 100),
          price_yearly_cents: Math.round(Number(p.yearly.replace(",", ".")) * 100),
          monthly_credits: Number(p.credits),
          seats: Number(p.seats),
          is_public: p.is_public,
          custom_templates: p.custom_templates,
          accurate_mode: p.accurate_mode,
          api: p.api,
          chatbot: p.chatbot,
          organizations: p.organizations,
          highlights: p.highlights.split("\n"),
        },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "plans"] });
      qc.invalidateQueries({ queryKey: ["plans"] });
    },
  });
  const set = (k: keyof typeof p) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setP({ ...p, [k]: e.target.type === "checkbox" ? (e.target as HTMLInputElement).checked : e.target.value });

  return (
    <div className="card p-5">
      <div className="mb-3 flex items-center justify-between">
        <span className="badge bg-surface font-mono text-muted">{plan.code}</span>
        <label className="flex items-center gap-1.5 text-xs text-muted">
          <input type="checkbox" checked={p.is_public} onChange={set("is_public")} className="accent-[rgb(var(--brand))]" /> {t("Visible")}
        </label>
      </div>
      <div className="space-y-3">
        <input className="input font-title text-lg" value={p.name} onChange={set("name")} />
        <input className="input" placeholder={t("Description")} value={p.description} onChange={set("description")} />
        <div className="grid grid-cols-2 gap-2">
          <div><label className="label">{t("€ / mois")}</label><input className="input" value={p.monthly} onChange={set("monthly")} /></div>
          <div><label className="label">{t("€ / an")}</label><input className="input" value={p.yearly} onChange={set("yearly")} /></div>
          <div><label className="label">{t("Crédits / mois")}</label><input className="input" type="number" value={p.credits} onChange={set("credits")} /></div>
          <div><label className="label">{t("Utilisateurs")}</label><input className="input" type="number" min={1} value={p.seats} onChange={set("seats")} /></div>
        </div>
        <div className="grid grid-cols-2 gap-1.5 text-sm">
          {FEATURES.map((f) => (
            <label key={f.key} className="flex items-center gap-2">
              <input type="checkbox" checked={p[f.key]} onChange={set(f.key)} className="accent-[rgb(var(--brand))]" /> {t(f.label)}
            </label>
          ))}
        </div>
        <div>
          <label className="label">{t("Arguments affichés (un par ligne)")}</label>
          <textarea className="input min-h-[96px]" value={p.highlights} onChange={set("highlights")} />
        </div>
        {save.error && <Alert tone="error">{(save.error as Error).message}</Alert>}
        {save.isSuccess && <Alert tone="success">{t("Plan enregistré.")}</Alert>}
        <button className="btn-primary w-full" disabled={save.isPending} onClick={() => save.mutate()}>
          {save.isPending && <Spinner />} {t("Enregistrer")}
        </button>
      </div>
    </div>
  );
}

export function AdminPlans() {
  const { data } = useQuery({ queryKey: ["admin", "plans"], queryFn: () => api<AdminPlan[]>("/admin/plans") });
  if (!data) return <Loading />;
  return (
    <div>
      <h2 className="mb-1 text-2xl">{t("Plans & tarifs")}</h2>
      <p className="mb-5 text-sm font-light text-muted">
        {t("Les changements s'appliquent immédiatement à la page de tarifs. Les crédits mensuels modifiés s'appliquent au prochain renouvellement de chaque abonné. Avec Stripe, un nouveau prix crée automatiquement un nouveau tarif Stripe au prochain achat.")}
        {" "}{t("Les textes des plans sont saisis en français ; la traduction anglaise affichée aux clients se gère dans le code (backend/app/i18n.py).")}
      </p>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.map((p) => <PlanCard key={p.code} plan={p} />)}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- modèles système

export function AdminTemplates() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["admin", "templates"], queryFn: () => api<(Template & { usage: number })[]>("/admin/templates") });
  const [editing, setEditing] = useState<TemplateDraft | null>(null);
  const del = useMutation({
    mutationFn: (id: string) => api(`/admin/templates/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "templates"] });
      qc.invalidateQueries({ queryKey: ["templates"] });
    },
    onError: (e) => alert((e as Error).message),
  });
  if (!data) return <Loading />;
  return (
    <div>
      <div className="mb-5 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl">{t("Modèles système")}</h2>
          <p className="text-sm font-light text-muted">{t("Visibles par tous les utilisateurs et utilisés par la détection automatique.")}</p>
        </div>
        <button className="btn-primary" onClick={() => setEditing({ name: "", description: "", instructions: "", fields: [{ key: "", label: "", type: "text" }] })}>
          <Plus className="h-4 w-4" /> {t("Nouveau modèle système")}
        </button>
      </div>
      <div className="card divide-y divide-line">
        {data.map((tpl) => (
          <div key={tpl.id} className="flex items-center gap-4 px-5 py-3.5">
            <div className="min-w-0 flex-1">
              <div className="text-ink">{tpl.name} <span className="ml-1 font-mono text-xs text-muted">{tpl.code}</span></div>
              <div className="truncate text-xs text-muted">
                {t("{f} champs · {c} contrôles · utilisé {n} fois", { f: tpl.fields.length, c: tpl.checks.length, n: fmtInt(tpl.usage) })}
              </div>
            </div>
            <button className="btn-ghost btn-sm" onClick={() => setEditing({ id: tpl.id, name: tpl.name, description: tpl.description, instructions: tpl.instructions, fields: tpl.fields })}>
              <Pencil className="h-3.5 w-3.5" /> {t("Modifier")}
            </button>
            <button
              className="btn-ghost btn-sm hover:text-flare"
              disabled={tpl.code === "generique"}
              onClick={() => confirm(t("Supprimer le modèle système « {name} » ? Les documents existants le perdront comme référence.", { name: tpl.name })) && del.mutate(tpl.id)}
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
      {editing && <TemplateEditor draft={editing} endpoint="/admin/templates" onClose={() => setEditing(null)} />}
    </div>
  );
}

// ---------------------------------------------------------------- paiements

export function AdminPayments() {
  const { data } = useQuery({
    queryKey: ["admin", "payments"],
    queryFn: () =>
      api<{ id: string; customer: string; provider: string; kind: string; description: string; amount_cents: number; currency: string; credits: number; created_at: string }[]>(
        "/admin/payments",
      ),
  });
  if (!data) return <Loading />;
  return (
    <div>
      <h2 className="mb-4 text-2xl">{t("Paiements")}</h2>
      {data.length === 0 ? (
        <Alert>{t("Aucun paiement pour l'instant.")}</Alert>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs uppercase tracking-wider text-muted">
                <th className="px-5 py-3 font-medium">{t("Date")}</th>
                <th className="px-3 py-3 font-medium">{t("Espace")}</th>
                <th className="px-3 py-3 font-medium">{t("Objet")}</th>
                <th className="px-3 py-3 font-medium">{t("Moyen")}</th>
                <th className="px-3 py-3 text-right font-medium">{t("Montant")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.map((p) => (
                <tr key={p.id}>
                  <td className="px-5 py-3 text-muted">{fmtDate(p.created_at, true)}</td>
                  <td className="px-3 py-3">{p.customer}</td>
                  <td className="px-3 py-3">{p.description}</td>
                  <td className="px-3 py-3">{p.provider === "simulated" ? <span className="badge bg-star/15 text-warn">{t("simulé")}</span> : p.provider}</td>
                  <td className="px-3 py-3 text-right tabular-nums text-ink">{fmtMoney(p.amount_cents, p.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
