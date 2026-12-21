import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Coins, Cpu, Euro, Users } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDate, fmtInt, fmtMoney } from "@/lib/format";
import type { Doc } from "@/lib/types";
import { Alert, Spinner, StatCard } from "@/components/ui";
import { locale, plural, t } from "@/lib/i18n";
import { AiModelsSettings } from "./AiModels";

interface Overview {
  users_total: number;
  users_30d: number;
  active_subscriptions: Record<string, number>;
  documents_total: number;
  documents_by_status: Record<string, number>;
  pages_30d: number;
  credits_used_30d: number;
  openai_cost_30d_usd: number;
  revenue_30d_cents: number;
  simulated_30d_cents: number;
  by_model: { model: string; calls: number; tokens: number; cost_usd: number }[];
  daily: { date: string; credits: number; cost_usd: number; signups: number }[];
  recent_failures: (Doc & { user_email: string | null })[];
}

const usd = (n: number) => new Intl.NumberFormat(locale(), { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(n);
const tooltipStyle = { background: "rgb(var(--paper))", border: "1px solid rgb(var(--line))", borderRadius: 9, fontSize: 13 };

export default function AdminOverview() {
  const { data } = useQuery({ queryKey: ["admin", "overview"], queryFn: () => api<Overview>("/admin/overview"), refetchInterval: 30_000 });
  if (!data)
    return (
      <div className="grid h-64 place-items-center text-muted">
        <Spinner className="h-6 w-6" />
      </div>
    );
  const subs = Object.entries(data.active_subscriptions).sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label={t("Utilisateurs")} value={fmtInt(data.users_total)} hint={t("+{n} sur 30 jours", { n: data.users_30d })} icon={<Users className="h-4 w-4" />} />
        <StatCard label={t("Crédits consommés (30 j)")} value={fmtInt(data.credits_used_30d)} hint={plural(data.pages_30d, "{n} page importée", "{n} pages importées", { n: fmtInt(data.pages_30d) })} icon={<Coins className="h-4 w-4" />} />
        <StatCard
          label={t("Revenus encaissés (30 j)")}
          value={fmtMoney(data.revenue_30d_cents)}
          hint={data.simulated_30d_cents ? t("+ {amount} simulés (mode test)", { amount: fmtMoney(data.simulated_30d_cents) }) : t("Paiements réels uniquement")}
          icon={<Euro className="h-4 w-4" />}
        />
        <StatCard label={t("Coût OpenAI (30 j)")} value={usd(data.openai_cost_30d_usd)} hint={t("Tokens réels × prix configurés")} icon={<Cpu className="h-4 w-4" />} />
      </div>

      <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
        <div className="card p-6">
          <h2 className="mb-4 text-2xl">{t("Activité quotidienne")}</h2>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.daily} margin={{ left: -20, right: 8, top: 8 }}>
                <CartesianGrid stroke="rgb(var(--line))" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(8, 10) + "/" + d.slice(5, 7)} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} interval={4} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={tooltipStyle}
                  labelFormatter={(d) => fmtDate(String(d))}
                  formatter={(v, name) => (name === "credits" ? [plural(Number(v), "{n} crédit", "{n} crédits"), t("Consommés")] : [`${v}`, t("Inscriptions")])}
                />
                <Bar dataKey="credits" fill="rgb(var(--brand))" radius={[3, 3, 0, 0]} />
                <Bar dataKey="signups" fill="rgb(var(--star))" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex gap-4 text-xs text-muted">
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-brand" /> {t("Crédits consommés")}</span>
            <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-star" /> {t("Inscriptions")}</span>
          </div>
        </div>

        <div className="space-y-6">
          <div className="card p-6">
            <h2 className="mb-3 text-2xl">{t("Abonnements actifs")}</h2>
            {subs.length === 0 ? (
              <p className="text-sm text-muted">{t("Aucun abonnement.")}</p>
            ) : (
              <div className="space-y-2 text-sm">
                {subs.map(([code, n]) => (
                  <div key={code} className="flex justify-between">
                    <span className="capitalize">{code}</span>
                    <span className="font-medium text-ink">{n}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="card p-6">
            <h2 className="mb-3 text-2xl">{t("Modèles OpenAI")}</h2>
            <AiModelsSettings />
            <h3 className="mb-2 mt-5 border-t border-line pt-4 text-sm font-medium text-ink">{t("Utilisation (30 j)")}</h3>
            {data.by_model.length === 0 ? (
              <p className="text-sm text-muted">{t("Aucun appel pour l'instant.")}</p>
            ) : (
              <div className="space-y-2 text-sm">
                {data.by_model.map((m) => (
                  <div key={m.model} className="flex justify-between gap-3">
                    <span className="truncate">{m.model}</span>
                    <span className="shrink-0 text-muted">
                      {plural(m.calls, "{n} appel", "{n} appels", { n: fmtInt(m.calls) })} · <span className="text-ink">{usd(m.cost_usd)}</span>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <div>
        <h2 className="mb-3 text-2xl">{t("Derniers échecs")}</h2>
        {data.recent_failures.length === 0 ? (
          <Alert tone="success">{t("Aucun traitement en échec.")}</Alert>
        ) : (
          <div className="card divide-y divide-line">
            {data.recent_failures.map((d) => (
              <div key={d.id} className="px-5 py-3 text-sm">
                <div className="flex justify-between gap-4">
                  <span className="truncate text-ink">{d.filename}</span>
                  <span className="shrink-0 text-xs text-muted">{fmtDate(d.created_at, true)}</span>
                </div>
                <div className="text-xs text-muted">{d.user_email}</div>
                <div className="truncate text-xs text-flare" title={d.error || ""}>{d.error}</div>
              </div>
            ))}
          </div>
        )}
        <Link to="/app/admin/documents" className="link mt-2 inline-block text-sm">{t("Tous les documents →")}</Link>
      </div>
    </div>
  );
}
