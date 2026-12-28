import clsx from "clsx";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CreditCard } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDate, fmtInt, fmtMoney } from "@/lib/format";
import type { Credits, Plan, PlansResponse } from "@/lib/types";
import { Alert, Loading, PageHeader, StatCard, StatStrip } from "@/components/ui";
import { CreditGauge, Num, UNLIMITED_NOTE } from "@/components/CreditGauge";
import { CreditRules, PricingCards } from "@/components/Pricing";
import { t } from "@/lib/i18n";

interface Summary {
  subscription: {
    plan_code: string;
    interval: "month" | "year";
    status: string;
    provider: string;
    cancel_at_period_end: boolean;
    credits_renew_at: string | null;
  };
  plan: Plan;
  credits: Credits;
  ledger: { id: number; amount: number; bucket: string; kind: string; description: string; organization: string | null; user: string | null; created_at: string }[];
  payments: { id: string; provider: string; description: string; amount_cents: number; currency: string; credits: number; created_at: string }[];
  simulated: boolean;
}

export default function Billing() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [message, setMessage] = useState<{ tone: "success" | "error" | "info"; text: string } | null>(null);
  const plans = useQuery({ queryKey: ["plans"], queryFn: () => api<PlansResponse>("/billing/plans") });
  const summary = useQuery({ queryKey: ["billing"], queryFn: () => api<Summary>("/billing/summary") });

  useEffect(() => {
    const c = params.get("checkout");
    if (c === "success") setMessage({ tone: "success", text: t("Paiement confirmé. Vos crédits sont ajoutés dans quelques secondes.") });
    if (c === "cancel") setMessage({ tone: "info", text: t("Paiement annulé.") });
    if (c) {
      setParams({}, { replace: true });
      setTimeout(() => qc.invalidateQueries(), 2500);
    }
  }, [params, setParams, qc]);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["billing"] });
    qc.invalidateQueries({ queryKey: ["me"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };

  const checkout = useMutation({
    mutationFn: (body: { kind: "plan" | "pack"; code: string; interval?: string }) =>
      api<{ url?: string; simulated?: boolean; updated?: boolean }>("/billing/checkout", { method: "POST", json: body }),
    onSuccess: (r) => {
      if (r.url) window.location.href = r.url;
      else {
        setMessage({ tone: "success", text: r.simulated ? t("Achat simulé appliqué (mode test, aucun paiement réel).") : t("Abonnement mis à jour.") });
        refresh();
      }
    },
    onError: (e) => setMessage({ tone: "error", text: (e as Error).message }),
  });
  const portal = useMutation({
    mutationFn: () => api<{ url: string }>("/billing/portal", { method: "POST" }),
    onSuccess: (r) => (window.location.href = r.url),
    onError: (e) => setMessage({ tone: "error", text: (e as Error).message }),
  });
  const cancel = useMutation({
    mutationFn: () => api("/billing/cancel", { method: "POST" }),
    onSuccess: () => {
      setMessage({ tone: "info", text: t("Abonnement résilié : retour au plan Gratuit au prochain renouvellement.") });
      refresh();
    },
  });

  if (!summary.data || !plans.data)
    return (
      <Loading page />
    );
  const s = summary.data;
  const p = plans.data;
  const paid = s.subscription.plan_code !== "free";
  const hasOrganizations = !!s.plan.features?.organizations;
  const freeWarning = hasOrganizations
    ? t("Au retour au plan Gratuit : les documents de plus de 30 jours sont effacés dans toutes vos organisations, les utilisateurs ajoutés n'ont plus accès et seule la première organisation reste modifiable. Exportez vos données avant si besoin.")
    : t("Au retour au plan Gratuit, les documents de plus de 30 jours sont effacés. Exportez vos données avant si besoin.");
  /** Passage à un plan qui réduit les organisations ou les utilisateurs : on prévient avant. */
  const confirmPlan = (plan: Plan) =>
    !hasOrganizations ||
    (!plan.features?.organizations
      ? confirm(t("Avec le plan {name}, les utilisateurs ajoutés n'auront plus accès et seule votre première organisation restera modifiable ; les autres passeront en lecture seule. Rien n'est supprimé. Continuer ?", { name: plan.name }))
      : plan.seats >= s.plan.seats ||
        confirm(t("Le plan {name} est limité à {n} utilisateurs, vous compris : au-delà, les derniers ajoutés seront bloqués. Continuer ?", { name: plan.name, n: plan.seats })));

  return (
    <div>
      <PageHeader
        title={t("Votre consommation")}
        subtitle={t("Les crédits mensuels sont utilisés en premier et se renouvellent chaque mois. Les packs restent valables 12 mois.")}
        actions={
          paid && s.subscription.provider === "stripe" ? (
            <button className="btn-secondary" onClick={() => portal.mutate()} disabled={portal.isPending}>
              <CreditCard className="h-4 w-4" /> {t("Gérer le paiement et les factures")}
            </button>
          ) : paid && s.subscription.provider === "simulated" && s.subscription.status === "active" ? (
            <button className="btn-ghost" onClick={() => confirm(`${t("Résilier l'abonnement ?")}\n\n${freeWarning}`) && cancel.mutate()}>
              {t("Résilier")}
            </button>
          ) : null
        }
      />

      {s.simulated && (
        <div className="mb-4">
          <Alert tone="warning">
            {t("Mode test : Stripe n'est pas configuré, les achats sont simulés et aucun paiement n'est encaissé.")}
          </Alert>
        </div>
      )}
      {message && (
        <div className="mb-4">
          <Alert tone={message.tone}>{message.text}</Alert>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[330px_1fr]">
        <div className="card grid place-items-center p-7"><CreditGauge credits={s.credits} monthly={s.plan.monthly_credits} /></div>
        {s.credits.unlimited ? (
          <div className="card flex flex-col justify-center gap-2 p-8">
            <h2 className="text-[30px] leading-tight">{t("Crédits illimités")}</h2>
            <p className="max-w-xl text-[15px] font-light text-ink-soft">{t(UNLIMITED_NOTE)}</p>
          </div>
        ) : (
          <StatStrip className="sm:grid-cols-2">
            <StatCard
              label={t("Crédits mensuels · {plan}", { plan: s.plan.name })}
              value={<Num value={Math.max(s.credits.monthly, 0)} />}
              hint={s.subscription.credits_renew_at ? t("Renouvellement : {n} le {date}", { n: fmtInt(s.plan.monthly_credits), date: fmtDate(s.subscription.credits_renew_at) }) : undefined}
            />
            <StatCard label={t("Crédits de packs")} value={<Num value={s.credits.pack} />} hint={t("Valables 12 mois après l'achat")} />
            <div className="flex items-center px-6 py-5 text-[15px] font-light text-ink-soft sm:col-span-2">
              {s.credits.held ? t("{n} réservés pour des traitements en cours", { n: fmtInt(s.credits.held) }) : t("Aucun crédit réservé : tout est prêt à l'emploi.")}
            </div>
          </StatStrip>
        )}
      </div>
      {s.subscription.status !== "active" && (
        <div className="mt-4">
          <Alert tone="warning">
            {s.subscription.status === "past_due"
              ? t("Le dernier paiement a échoué : mettez à jour votre moyen de paiement pour continuer à recevoir vos crédits.")
              : `${t("Abonnement résilié : vous repasserez au plan Gratuit au prochain renouvellement.")} ${freeWarning}`}
          </Alert>
        </div>
      )}

      {paid && s.subscription.provider === "stripe" && s.subscription.status === "active" && (
        <p className="mt-4 text-xs text-muted">{t("Avant de résilier :")} {freeWarning}</p>
      )}

      <h2 className="mb-6 mt-16 text-center text-[38px] leading-tight tracking-[-.02em]">{t("Changer de plan")}</h2>
      <PricingCards
        plans={p.plans}
        currency={p.currency}
        currentCode={s.subscription.plan_code}
        renderAction={(plan, interval) =>
          plan.code === "free" ? (
            <button className="btn-secondary w-full" disabled>
              {s.subscription.plan_code === "free" ? t("Plan actuel") : t("Inclus par défaut")}
            </button>
          ) : (
            <button
              className={clsx(plan.code === "pro" ? "btn-primary" : "btn-secondary", "w-full")}
              disabled={checkout.isPending || (plan.code === s.subscription.plan_code && interval === s.subscription.interval && s.subscription.status === "active")}
              onClick={() => confirmPlan(plan) && checkout.mutate({ kind: "plan", code: plan.code, interval })}
            >
              {plan.code === s.subscription.plan_code && interval === s.subscription.interval && s.subscription.status === "active"
                ? t("Plan actuel")
                : t("Passer à {name}", { name: plan.name })}
            </button>
          )
        }
      />

      <div className="mt-16 grid gap-8 lg:grid-cols-2">
        <div>
          <h2 className="mb-4 text-[26px]">{t("Packs de crédits")}</h2>
          <div className="ui-plans grid gap-3 sm:grid-cols-3">
            {p.packs.map((pack) => (
              <div key={pack.code} className="card flex flex-col p-5">
                <div className="ui-num text-[36px]">{fmtInt(pack.credits)}</div>
                <div className="text-sm text-muted">{t("crédits")}</div>
                <div className="mt-3 text-lg text-ink">{fmtMoney(pack.price_cents, p.currency)}</div>
                <div className="text-xs text-muted">{t("{price} / 1 000 crédits", { price: fmtMoney(Math.round((pack.price_cents / pack.credits) * 1000), p.currency) })}</div>
                <button className="btn-secondary btn-sm mt-4" disabled={checkout.isPending} onClick={() => checkout.mutate({ kind: "pack", code: pack.code })}>
                  {t("Acheter")}
                </button>
              </div>
            ))}
          </div>
          <h2 className="mb-4 mt-8 text-[26px]">{t("Décompte des crédits")}</h2>
          <CreditRules />
        </div>

        <div>
          <h2 className="mb-4 text-[26px]">{t("Historique des crédits")}</h2>
          <div className="card ui-list max-h-[560px] divide-y divide-line overflow-y-auto">
            {s.ledger.length === 0 && <div className="p-5 text-sm text-muted">{t("Aucun mouvement.")}</div>}
            {s.ledger.map((e) => (
              <div key={e.id} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
                <div className="min-w-0">
                  <div className="truncate text-ink">{e.description}</div>
                  <div className="text-xs text-muted">
                    {fmtDate(e.created_at, true)} · {e.bucket === "unlimited" ? t("non débité") : e.bucket === "pack" ? t("pack") : t("mensuel")}
                    {[e.organization, e.user].filter(Boolean).map((x) => ` · ${x}`)}
                  </div>
                </div>
                <span className={clsx("shrink-0 tabular-nums font-normal", e.amount > 0 ? "text-ok" : "text-ink-soft")}>
                  {e.amount > 0 ? "+" : ""}
                  {fmtInt(e.amount)}
                </span>
              </div>
            ))}
          </div>
          {s.payments.length > 0 && (
            <>
              <h2 className="mb-4 mt-8 text-[26px]">{t("Paiements")}</h2>
              <div className="card ui-list divide-y divide-line">
                {s.payments.map((pay) => (
                  <div key={pay.id} className="flex items-center justify-between gap-4 px-5 py-3 text-sm">
                    <div>
                      <div className="text-ink">{pay.description}</div>
                      <div className="text-xs text-muted">
                        {fmtDate(pay.created_at, true)} · {pay.provider === "simulated" ? t("simulé") : pay.provider}
                      </div>
                    </div>
                    <span className="tabular-nums text-ink">{fmtMoney(pay.amount_cents, pay.currency)}</span>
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
