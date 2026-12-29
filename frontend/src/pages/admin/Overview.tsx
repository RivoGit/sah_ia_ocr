import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { fmtDate, fmtInt, fmtMoney } from "@/lib/format";
import type { Doc } from "@/lib/types";
import { Alert, Loading, StatCard, StatStrip } from "@/components/ui";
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
      <Loading />
    );
  const subs = Object.entries(data.active_subscriptions).sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-5">
      <StatStrip className="sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label={t("Utilisateurs")} value={fmtInt(data.users_total)} hint={t("+{n} sur 30 jours", { n: data.users_30d })} />
        <StatCard label={t("Crédits consommés (30 j)")} value={fmtInt(data.credits_used_30d)} hint={plural(data.pages_30d, "{n} page importée", "{n} pages importées", { n: fmtInt(data.pages_30d) })} />
        <StatCard
          label={t("Revenus encaissés (30 j)")}
          value={fmtMoney(data.revenue_30d_cents)}
          hint={data.simulated_30d_cents ? t("+ {amount} simulés (mode test)", { amount: fmtMoney(data.simulated_30d_cents) }) : t("Paiements réels uniquement")}
        />
        <StatCard label={t("Coût OpenAI (30 j)")} value={usd(data.openai_cost_30d_usd)} hint={t("Tokens réels × prix configurés")} />
      </StatStrip>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="card flex flex-col p-5">
          <h2 className="mb-1">{t("Activité quotidienne")}</h2>
          <p className="mb-3 text-[13px] text-muted">{t("Crédits consommés")}</p>
          <div className="min-h-[240px] flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.daily} margin={{ left: -20, right: 8, top: 8 }} barCategoryGap="16%">
                <CartesianGrid stroke="rgb(var(--line))" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(8, 10) + "/" + d.slice(5, 7)} tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} interval={4} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: "rgb(var(--brand) / 0.07)" }}
                  contentStyle={tooltipStyle}
                  labelFormatter={(d) => fmtDate(String(d))}
                  formatter={(v) => [plural(Number(v), "{n} crédit", "{n} crédits"), t("Consommés")]}
                />
                <Bar dataKey="credits" fill="rgb(var(--brand))" maxBarSize={20} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          {/* own scale: a few sign-ups would be invisible next to hundreds of credits */}
          <p className="mb-2 mt-4 border-t border-line pt-4 text-[13px] text-muted">{t("Inscriptions")}</p>
          <div className="h-[90px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.daily} margin={{ left: -20, right: 8, top: 4 }} barCategoryGap="16%">
                <XAxis dataKey="date" hide />
                <YAxis allowDecimals={false} tickCount={2} tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: "rgb(var(--brand) / 0.07)" }} contentStyle={tooltipStyle} labelFormatter={(d) => fmtDate(String(d))} formatter={(v) => [`${v}`, t("Inscriptions")]} />
                <Bar dataKey="signups" fill="rgb(var(--muted))" maxBarSize={20} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="space-y-5">
          <div className="card p-5">
            <h2 className="mb-3">{t("Abonnements actifs")}</h2>
            {subs.length === 0 ? (
              <p className="text-sm text-muted">{t("Aucun abonnement.")}</p>
            ) : (
              <div className="space-y-2 text-sm">
                {subs.map(([code, n]) => (
                  <div key={code} className="grid grid-cols-[80px_1fr_32px] items-center gap-3">
                    <span className="capitalize">{code}</span>
                    <span className="h-1.5 rounded-full bg-brand/10"><span className="block h-full rounded-full bg-brand" style={{ width: `${(n / subs[0][1]) * 100}%` }} /></span>
                    <span className="text-right font-normal tabular-nums text-ink">{n}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="card p-5">
            <h2 className="mb-3">{t("Modèles OpenAI")}</h2>
            <AiModelsSettings />
            <h3 className="mb-2 mt-5 border-t border-line pt-4 text-sm font-normal text-ink">{t("Utilisation (30 j)")}</h3>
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
        <h2 className="mb-3">{t("Derniers échecs")}</h2>
        {data.recent_failures.length === 0 ? (
          <Alert tone="success">{t("Aucun traitement en échec.")}</Alert>
        ) : (
          <div className="card overflow-x-auto">
            <table className="ui-table w-full min-w-[760px] text-sm">
              <thead>
                <tr className="border-b border-line text-left">
                  <th className="px-5">{t("Fichier")}</th>
                  <th className="px-3">{t("Utilisateur")}</th>
                  <th className="px-3">{t("Erreur")}</th>
                  <th className="px-3">{t("Date")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.recent_failures.map((d) => (
                  <tr key={d.id}>
                    <td className="max-w-[260px] truncate px-5 text-ink">{d.filename}</td>
                    <td className="px-3">{d.user_email}</td>
                    <td className="max-w-[420px] truncate px-3 text-flare" title={d.error || ""}>{d.error || d.status_label}</td>
                    <td className="whitespace-nowrap px-3 text-muted">{fmtDate(d.created_at, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Link to="/app/admin/documents" className="link mt-2 inline-block text-sm">{t("Tous les documents →")}</Link>
      </div>
    </div>
  );
}
