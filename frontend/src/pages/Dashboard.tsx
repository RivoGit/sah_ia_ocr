import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertTriangle, ArrowRight, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtInt } from "@/lib/format";
import { reducedMotion } from "@/lib/motion";
import type { Credits, Doc } from "@/lib/types";
import { EmptyState, StatusBadge } from "@/components/ui";
import { plural, t } from "@/lib/i18n";
import { CreditGauge, Num, UNLIMITED_NOTE } from "@/components/CreditGauge";

interface DashboardData {
  credits: Credits;
  plan: string;
  monthly_credits: number;
  documents_total: number;
  documents_30d: number;
  pages_30d: number;
  by_status: Partial<Record<Doc["status"], number>>;
  to_review: number;
  credits_used_30d: number;
  usage: { date: string; credits: number }[];
  by_template: { name: string; count: number }[];
  extractions: number;
  with_issues: number;
  avg_processing_seconds: number | null;
  recent: Doc[];
}

function Skeleton() {
  return (
    <div aria-busy="true" aria-label={t("Chargement")}>
      <div className="ui-skel h-14 w-80 max-w-full" />
      <div className="mt-10 grid gap-5 xl:grid-cols-[330px_1fr]">
        <div className="ui-skel h-[340px]" />
        <div className="ui-skel h-[340px]" />
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-[2fr_1fr]">
        <div className="ui-skel h-[330px]" />
        <div className="ui-skel h-[330px]" />
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { me } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["dashboard"], queryFn: () => api<DashboardData>("/dashboard"), refetchInterval: 15_000 });
  const firstName = (me?.user.full_name || "").split(" ")[0];

  if (isLoading || !data) return <Skeleton />;

  const s = data.by_status;
  const running = (s.uploaded || 0) + (s.queued || 0) + (s.processing || 0);
  const errors = (s.failed || 0) + (s.insufficient_credits || 0);
  const maxTemplate = Math.max(1, ...data.by_template.map((x) => x.count));
  const peak = Math.max(0, ...data.usage.map((u) => u.credits));
  const peakAt = data.usage.findIndex((u) => u.credits === peak);
  const issueRate = data.extractions ? Math.round((data.with_issues / data.extractions) * 100) : 0;
  const animate = !reducedMotion();
  const summary = data.to_review
    ? plural(data.to_review, "{n} document attend votre vérification.", "{n} documents attendent votre vérification.", { n: fmtInt(data.to_review) })
    : running
      ? plural(running, "{n} document est en cours de lecture.", "{n} documents sont en cours de lecture.", { n: fmtInt(running) })
      : data.documents_total
        ? t("Tout est à jour, rien n'attend votre vérification.")
        : t("Importez un premier document pour voir vos données prendre forme.");

  return (
    <div>
      <div className="mb-9 flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="ui-hello">{firstName ? t("Bonjour {name}", { name: firstName }) : t("Bonjour")}</h1>
          <p className="mt-3 text-[17px] font-light text-muted">{summary}</p>
        </div>
        <Link to="/app/documents" className="btn-primary self-start px-5 py-3 text-[15px] md:self-auto">
          <Upload className="h-4 w-4" /> {t("Importer des documents")}
        </Link>
      </div>

      <div className="grid gap-5 xl:grid-cols-[330px_1fr]">
        <section className="card order-2 flex flex-col items-center p-6 xl:order-1">
          <div className="flex w-full items-baseline justify-between">
            <h2 className="text-[22px]">{t("Crédits")}</h2>
            <span className="text-sm text-muted">{t("Plan {name}", { name: data.plan })}</span>
          </div>
          <div className="my-auto py-5">
            <CreditGauge credits={data.credits} monthly={data.monthly_credits} />
          </div>
          {data.credits.unlimited ? (
            <p className="text-center text-[13.5px] text-muted">{t(UNLIMITED_NOTE)}</p>
          ) : (
            <dl className="w-full space-y-1.5 text-[13.5px]">
              <div className="flex justify-between">
                <dt className="text-muted">{t("Abonnement")}</dt>
                <dd className="tabular-nums text-ink">{t("{n} sur {total}", { n: fmtInt(Math.max(data.credits.monthly, 0)), total: fmtInt(data.monthly_credits) })}</dd>
              </div>
              {data.credits.pack > 0 && (
                <div className="flex justify-between">
                  <dt className="text-muted">{t("Packs")}</dt>
                  <dd className="tabular-nums text-ink">{fmtInt(data.credits.pack)}</dd>
                </div>
              )}
              {data.credits.held > 0 && (
                <div className="flex justify-between">
                  <dt className="text-muted">{t("Réservés en cours")}</dt>
                  <dd className="tabular-nums text-ink">{fmtInt(data.credits.held)}</dd>
                </div>
              )}
            </dl>
          )}
        </section>

        <section className="card order-1 flex flex-col overflow-hidden xl:order-2">
          <h2 className="px-7 pb-4 pt-6 text-[22px]">{t("Parcours de vos documents")}</h2>
          <div className="ui-flow flex-1 border-y border-line">
            <Link to="/app/documents?statut=queued,processing" className="ui-stage">
              <Num value={running} className="text-[46px]" />
              <span className="mt-2 text-[14.5px] text-ink-soft">{t("En cours de lecture")}</span>
            </Link>
            <Link to="/app/documents?statut=review" className={`ui-stage group ${data.to_review ? "ui-stage-main" : ""}`}>
              <Num value={data.to_review} className={data.to_review ? "text-[76px]" : "text-[46px]"} />
              <span className="mt-2 text-[14.5px] text-ink-soft">{t("À vérifier")}</span>
              {data.to_review > 0 && (
                <span className="mt-3 inline-flex items-center gap-1.5 text-[14.5px] font-normal text-brand">
                  {t("Vérifier maintenant")} <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1" />
                </span>
              )}
            </Link>
            <Link to="/app/documents?statut=validated" className="ui-stage">
              <Num value={s.validated || 0} className="text-[46px]" />
              <span className="mt-2 text-[14.5px] text-ink-soft">{t("Validés")}</span>
            </Link>
          </div>
          <div className="flex flex-wrap items-center gap-x-8 gap-y-2 px-7 py-4 text-[13.5px] text-muted">
            <span>{plural(data.pages_30d, "{n} page lue en 30 jours", "{n} pages lues en 30 jours", { n: fmtInt(data.pages_30d) })}</span>
            {!!data.avg_processing_seconds && <span>{t("{n} s en moyenne, de l'import au résultat", { n: Math.round(data.avg_processing_seconds) })}</span>}
            {data.extractions > 0 && <span>{t("{p} % des extractions ont un signalement", { p: issueRate })}</span>}
            {errors > 0 && (
              <Link to="/app/documents?statut=failed,insufficient_credits" className="inline-flex items-center gap-1.5 font-normal text-flare hover:underline">
                <AlertTriangle className="h-4 w-4" strokeWidth={1.8} /> {plural(errors, "{n} document en erreur", "{n} documents en erreur", { n: fmtInt(errors) })}
              </Link>
            )}
          </div>
        </section>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-[2fr_1fr]">
        <section className="card min-w-0 p-6">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-4">
            <h2 className="text-[22px]">{t("Crédits consommés")}</h2>
            <span className="text-sm text-muted">{t("{n} sur 30 jours", { n: fmtInt(data.credits_used_30d) })}</span>
          </div>
          {peak === 0 ? (
            <div className="grid h-[240px] place-items-center rounded-sm bg-surface/60 px-6 text-center text-sm text-muted">{t("Votre consommation, jour par jour, apparaîtra ici.")}</div>
          ) : (
            <div className="h-[240px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.usage} margin={{ left: -18, right: 4, top: 22 }} barCategoryGap="16%">
                  <CartesianGrid stroke="rgb(var(--line))" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={(d: string) => d.slice(8, 10) + "/" + d.slice(5, 7)}
                    tick={{ fontSize: 12, fill: "rgb(var(--muted))" }}
                    axisLine={{ stroke: "rgb(var(--line))" }}
                    tickLine={false}
                    interval="preserveStartEnd"
                    minTickGap={34}
                  />
                  <YAxis allowDecimals={false} tickCount={4} tickFormatter={(v: number) => fmtInt(v)} tick={{ fontSize: 12, fill: "rgb(var(--muted))" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: "rgb(var(--brand) / 0.07)" }}
                    contentStyle={{ background: "rgb(var(--paper))", border: "1px solid rgb(var(--line))", borderRadius: 9, fontSize: 13, boxShadow: "0 14px 30px -18px rgba(20,16,25,.45)" }}
                    labelStyle={{ color: "rgb(var(--muted))" }}
                    itemStyle={{ color: "rgb(var(--ink))" }}
                    labelFormatter={(d) => fmtDate(String(d))}
                    formatter={(v) => [plural(Number(v), "{n} crédit", "{n} crédits"), t("Consommés")]}
                  />
                  <Bar dataKey="credits" fill="rgb(var(--brand))" maxBarSize={20} radius={[4, 4, 0, 0]} isAnimationActive={animate} animationDuration={800}>
                    {/* seule la journée la plus forte porte son chiffre ; les autres sont dans l'infobulle */}
                    <LabelList
                      dataKey="credits"
                      content={({ x, y, width, value, index }) =>
                        index === peakAt ? (
                          <text x={Number(x) + Number(width) / 2} y={Number(y) - 8} textAnchor="middle" fontSize={13} fontWeight={400} fill="rgb(var(--ink))">
                            {fmtInt(Number(value))}
                          </text>
                        ) : null
                      }
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <table className="sr-only">
                <caption>{t("Crédits consommés")}</caption>
                <tbody>
                  {data.usage.filter((u) => u.credits > 0).map((u) => (
                    <tr key={u.date}><th scope="row">{fmtDate(u.date)}</th><td>{fmtInt(u.credits)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card p-6">
          <h2 className="mb-5 text-[22px]">{t("Par modèle")}</h2>
          {data.by_template.length === 0 ? (
            <p className="text-sm text-muted">{t("Les types de documents traités apparaîtront ici.")}</p>
          ) : (
            <div className="space-y-4">
              {data.by_template.map((x, i) => (
                <div key={x.name}>
                  <div className="mb-1.5 flex justify-between gap-3 text-[14.5px]">
                    <span className="truncate text-ink-soft">{x.name}</span>
                    <span className="tabular-nums text-ink">{fmtInt(x.count)}</span>
                  </div>
                  <div className="h-2 rounded-full bg-brand/10">
                    <div className="ui-bar h-2 rounded-full bg-brand" style={{ width: `${(x.count / maxTemplate) * 100}%`, animationDelay: `${i * 60}ms` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="mt-10">
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="text-[26px]">{t("Documents récents")}</h2>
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
          <div className="card divide-y divide-line overflow-hidden">
            {data.recent.map((d) => (
              <Link key={d.id} to={`/app/documents/${d.id}`} className="ui-row flex items-center gap-4 px-5 py-3.5">
                <span className={`ui-sheet ${d.status === "processing" || d.status === "queued" ? "is-reading" : ""}`} aria-hidden="true"><i /><i /><i /><i /></span>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[15px] text-ink">{d.filename}</div>
                  <div className="mt-0.5 truncate text-[13px] text-muted">
                    {d.template_name || t("Détection automatique")} · {t("{n} p.", { n: d.page_count })} · {fmtDate(d.created_at, true)}
                  </div>
                </div>
                <StatusBadge status={d.status} label={d.status_label} />
                <ArrowRight className="ui-go hidden h-4 w-4 shrink-0 text-brand sm:block" />
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
