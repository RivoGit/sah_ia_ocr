import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BellRing } from "lucide-react";
import { Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { locale, t } from "@/lib/i18n";
import { ROLES, roleLabel, type AiModels } from "./AiModels";

const usd = (n: number) => `${new Intl.NumberFormat(locale(), { maximumFractionDigits: 4 }).format(n)} $`;

function Move({ label, before, after }: { label: string; before: number; after: number }) {
  const pct = Math.round((after / before - 1) * 100);
  return (
    <div className="flex items-baseline justify-between gap-3 text-xs">
      <span className="text-muted">{label}</span>
      {before === after ? (
        <span className="text-muted">{t("inchangé ({price})", { price: usd(after) })}</span>
      ) : (
        <span className="whitespace-nowrap text-ink">
          {usd(before)} → {usd(after)}{" "}
          <span className={after > before ? "text-flare" : "text-ok"}>({pct > 0 ? "+" : ""}{pct} %)</span>
        </span>
      )}
    </div>
  );
}

/** Bandeau latéral (en haut sur petit écran) quand OpenAI change le prix d'un modèle en service. Administrateurs uniquement. */
export default function PriceAlert() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["admin", "ai-models"], queryFn: () => api<AiModels>("/admin/ai-models"), refetchInterval: 300_000 });
  const changes = data?.price_changes ?? [];
  const seen = useMutation({
    // seuls les changements affichés sont marqués comme vus, pas un autre arrivé entre-temps
    mutationFn: () => api<AiModels>("/admin/ai-models/prices/seen", { method: "POST", json: { until: changes.map((c) => c.at).sort().pop() } }),
    onSuccess: (fresh) => qc.setQueryData(["admin", "ai-models"], fresh),
  });
  if (!data || !changes.length) return null;
  return (
    <aside
      aria-label={t("Changement de prix d'OpenAI")}
      className="flex max-h-[45vh] shrink-0 flex-col overflow-y-auto border-b border-line bg-surface p-4 md:px-8 xl:order-last xl:max-h-none xl:w-[280px] xl:border-b-0 xl:border-l xl:px-5 xl:pb-44 xl:pt-10"
    >
      <div className="flex items-center gap-2.5">
        <BellRing className="h-4 w-4 shrink-0 text-flare" strokeWidth={1.8} />
        <h2 className="text-xl">{t("OpenAI a changé ses prix")}</h2>
      </div>
      <p className="mt-2 text-sm text-muted">{t("Vérifiez si vos abonnements et vos crédits restent rentables.")}</p>
      {seen.error && <p className="mt-2 text-xs text-flare xl:order-last">{(seen.error as Error).message}</p>}
      <div className="mt-3 flex shrink-0 flex-wrap gap-2 xl:order-last xl:mt-4 xl:flex-col">
        <Link to="/app/admin/plans" className="btn-primary btn-sm">
          {t("Voir les abonnements")} <ArrowRight className="h-3.5 w-3.5" />
        </Link>
        <button className="btn-ghost btn-sm" disabled={seen.isPending} onClick={() => seen.mutate()}>
          {seen.isPending && <Spinner />} {t("J'ai vu, masquer")}
        </button>
      </div>
      {/* sur petit écran, les boutons passent avant la liste pour rester visibles */}
      <ul className="mt-4 grid shrink-0 gap-3 md:grid-cols-2 xl:grid-cols-1">
        {changes.map((c) => (
          <li key={c.model} className="rounded border border-line bg-paper p-3">
            <div className="text-sm text-ink">{c.model}</div>
            <div className="mb-2 text-xs text-muted">
              {ROLES.filter((r) => c.roles.includes(r.key)).map(roleLabel).join(", ")} · {fmtDate(c.at)}
            </div>
            <Move label={t("Entrée")} before={c.before.price_in} after={c.after.price_in} />
            <Move label={t("Sortie")} before={c.before.price_out} after={c.after.price_out} />
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">
        {t("Prix par million de tokens.")}
        {!data.auto_prices && ` ${t("Le suivi automatique est désactivé : vos prix saisis à la main n'ont pas changé.")}`}
      </p>
    </aside>
  );
}
