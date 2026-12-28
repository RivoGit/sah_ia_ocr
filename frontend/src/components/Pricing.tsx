import clsx from "clsx";
import { Check } from "lucide-react";
import { useState, type ReactNode } from "react";
import { fmtInt, fmtMoney } from "@/lib/format";
import type { Plan } from "@/lib/types";
import { Segmented } from "./ui";
import { t } from "@/lib/i18n";

export function PricingCards({
  plans,
  currency,
  currentCode,
  renderAction,
}: {
  plans: Plan[];
  currency: string;
  currentCode?: string;
  renderAction: (plan: Plan, interval: "month" | "year") => ReactNode;
}) {
  const [interval, setInterval] = useState<"month" | "year">("month");
  return (
    <div>
      <div className="mb-6 flex items-center justify-center gap-3">
        <Segmented
          value={interval}
          onChange={setInterval}
          options={[
            { value: "month", label: t("Mensuel") },
            { value: "year", label: <span>{t("Annuel")} <span className="text-ok">−17 %</span></span> },
          ]}
        />
      </div>
      <div className="ui-plans grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {plans.map((p) => {
          const featured = p.code === "pro";
          const price = interval === "year" ? p.price_yearly_cents : p.price_monthly_cents;
          return (
            <div
              key={p.code}
              className={clsx(
                "card relative flex flex-col p-6",
                featured && "plan-featured border-brand/40 shadow-card",
                currentCode === p.code && "ring-2 ring-brand/30",
              )}
            >
              {featured && <span className="badge absolute -top-3 left-6 bg-brand-700 text-white dark:bg-brand">{t("Le plus choisi")}</span>}
              <div className="flex items-center justify-between">
                <h3 className="text-2xl">{p.name}</h3>
                {currentCode === p.code && <span className="badge bg-brand-50 text-brand">{t("Plan actuel")}</span>}
              </div>
              <p className="mt-1 min-h-[40px] text-sm font-light text-muted">{p.description}</p>
              <div className="mt-4 flex items-baseline gap-1">
                <span className="font-title text-[40px] font-extralight text-ink">{fmtMoney(price || 0, currency)}</span>
                <span className="text-sm text-muted">{price ? (interval === "year" ? t("/ an") : t("/ mois")) : ""}</span>
              </div>
              <div className="mt-1 text-sm text-brand">{t("{n} crédits / mois", { n: fmtInt(p.monthly_credits) })}</div>
              <ul className="mt-5 flex-1 space-y-2.5 text-sm">
                {(p.features.highlights || []).map((h) => (
                  <li key={h} className="flex gap-2">
                    <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand" strokeWidth={1.8} />
                    <span>{h}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-6">{renderAction(p, interval)}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function CreditRules() {
  const rules = [
    [t("Page PDF à texte natif"), t("1 crédit")],
    [t("Page scannée ou photo"), t("2 crédits")],
    [t("Tableau de lignes extrait"), t("+1 / page")],
    [t("Mode Précis (double lecture)"), "× 2"],
    [t("OCR Assistant, par message (plans Pro et Business)"), t("2 crédits")],
    [t("Fichier ou lien envoyé à OCR Assistant"), t("+1 chacun")],
    [t("Classification, contrôles, révision, exports"), t("Gratuit")],
    [t("Traitement en échec"), t("Remboursé")],
  ];
  return (
    <div className="card ui-list divide-y divide-line">
      {rules.map(([a, b]) => (
        <div key={a} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
          <span>{a}</span>
          <span className="font-normal text-ink">{b}</span>
        </div>
      ))}
    </div>
  );
}
