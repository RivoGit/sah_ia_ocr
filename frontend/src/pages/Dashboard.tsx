import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, Clock, Coins, FileStack, ScanSearch, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtInt } from "@/lib/format";
import type { Credits, Doc } from "@/lib/types";
import { EmptyState, PageHeader, Spinner, StatCard, StatusBadge } from "@/components/ui";
import { plural, t } from "@/lib/i18n";

interface DashboardData {
  credits: Credits;
  plan: string;
  documents_total: number;
  documents_30d: number;
  pages_30d: number;
  to_review: number;
  credits_used_30d: number;
  usage: { date: string; credits: number }[];
  by_template: { name: string; count: number }[];
  extractions: number;
  with_issues: number;
  avg_processing_seconds: number | null;
  recent: Doc[];
}

export default function Dashboard() {
  const { me } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["dashboard"], queryFn: () => api<DashboardData>("/dashboard"), refetchInterval: 15_000 });
  const firstName = (me?.user.full_name || "").split(" ")[0];

  if (isLoading || !data)
    return (
      <div className="grid h-64 place-items-center text-muted">
        <Spinner className="h-6 w-6" />
      </div>
    );

  const maxTemplate = Math.max(1, ...data.by_template.map((t) => t.count));
  const issueRate = data.extractions ? Math.round((data.with_issues / data.extractions) * 100) : 0;

  return (
    <div>
      <PageHeader
        eyebrow={t("Tableau de bord")}
        title={firstName ? t("Bonjour {name}", { name: firstName }) : t("Bonjour")}
        subtitle={t("Vue d'ensemble de vos traitements et de votre consommation sur les 30 derniers jours.")}
        actions={
          <Link to="/app/documents" className="btn-primary">
            <Upload className="h-4 w-4" /> {t("Importer des documents")}
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label={t("Crédits disponibles")} value={fmtInt(Math.max(data.credits.available, 0))} hint={t("Plan {name}", { name: data.plan })} icon={<Coins className="h-4 w-4" />} />
        <StatCard label={t("Documents (30 j)")} value={fmtInt(data.documents_30d)} hint={plural(data.pages_30d, "{n} page traitée", "{n} pages traitées", { n: fmtInt(data.pages_30d) })} icon={<FileStack className="h-4 w-4" />} />
        <StatCard
          label={t("À vérifier")}
          value={fmtInt(data.to_review)}
          hint={data.extractions ? t("{p} % des extractions ont un signalement", { p: issueRate }) : t("Aucune extraction pour l'instant")}
          icon={<ScanSearch className="h-4 w-4" />}
        />
        <StatCard
          label={t("Temps moyen")}
          value={data.avg_processing_seconds ? `${Math.round(data.avg_processing_seconds)} s` : "—"}
          hint={t("De l'import au résultat")}
          icon={<Clock className="h-4 w-4" />}
        />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[2fr_1fr]">
        <div className="card p-6">
          <div className="mb-4 flex items-baseline justify-between">
            <h2 className="text-2xl">{t("Crédits consommés")}</h2>
            <span className="text-sm text-muted">{t("{n} sur 30 jours", { n: fmtInt(data.credits_used_30d) })}</span>
          </div>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.usage} margin={{ left: -20, right: 8, top: 8 }}>
                <defs>
                  <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="rgb(var(--brand))" stopOpacity={0.25} />
                    <stop offset="100%" stopColor="rgb(var(--brand))" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgb(var(--line))" vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={(d: string) => d.slice(8, 10) + "/" + d.slice(5, 7)}
                  tick={{ fontSize: 11, fill: "rgb(var(--muted))" }}
                  axisLine={false}
                  tickLine={false}
                  interval={4}
                />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} />
                <Tooltip
                  contentStyle={{ background: "rgb(var(--paper))", border: "1px solid rgb(var(--line))", borderRadius: 9, fontSize: 13 }}
                  labelFormatter={(d) => fmtDate(String(d))}
                  formatter={(v) => [plural(Number(v), "{n} crédit", "{n} crédits"), t("Consommés")]}
                />
                <Area type="monotone" dataKey="credits" stroke="rgb(var(--brand))" strokeWidth={1.8} fill="url(#g)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-6">
          <h2 className="mb-4 text-2xl">{t("Par modèle")}</h2>
          {data.by_template.length === 0 ? (
            <p className="text-sm text-muted">{t("Les types de documents traités apparaîtront ici.")}</p>
          ) : (
            <div className="space-y-3.5">
              {data.by_template.map((t) => (
                <div key={t.name}>
                  <div className="mb-1 flex justify-between text-sm">
                    <span>{t.name}</span>
                    <span className="text-muted">{t.count}</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-surface">
                    <div className="h-1.5 rounded-full bg-brand" style={{ width: `${(t.count / maxTemplate) * 100}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="mt-6">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-2xl">{t("Documents récents")}</h2>
          <Link to="/app/documents" className="link inline-flex items-center gap-1 text-sm">
            {t("Tout voir")} <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {data.recent.length === 0 ? (
          <EmptyState
            icon={<Upload className="h-6 w-6" />}
            title={t("Votre premier document")}
            text={t("Importez une facture, un relevé ou un grand livre : l'IA détecte le type et extrait les données.")}
            action={<Link to="/app/documents" className="btn-primary">{t("Importer un document")}</Link>}
          />
        ) : (
          <div className="card divide-y divide-line">
            {data.recent.map((d) => (
              <Link key={d.id} to={`/app/documents/${d.id}`} className="flex items-center gap-4 px-5 py-3.5 transition hover:bg-surface/60">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm text-ink">{d.filename}</div>
                  <div className="text-xs text-muted">
                    {d.template_name || t("Détection automatique")} · {t("{n} p.", { n: d.page_count })} · {fmtDate(d.created_at, true)}
                  </div>
                </div>
                <StatusBadge status={d.status} label={d.status_label} />
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
