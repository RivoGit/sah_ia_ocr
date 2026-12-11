import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, FileCheck2, FileSpreadsheet, ScanText, ShieldCheck, Sparkles, Table2 } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { PlansResponse } from "@/lib/types";
import { Logo } from "@/components/Logo";
import { LangSwitch } from "@/components/LangSwitch";
import { fmtMoney } from "@/lib/format";
import { CreditRules, PricingCards } from "@/components/Pricing";
import { rich, t, tk } from "@/lib/i18n";

const FEATURES = [
  { icon: ScanText, title: tk("Tout document"), text: tk("PDF natifs, scans, photos : factures, relevés, grands livres, bulletins, pièces d'identité, contrats.") },
  { icon: Sparkles, title: tk("Vous choisissez les données"), text: tk("Modèles prêts à l'emploi ou personnalisés : champs simples et tableaux de lignes, extraits selon vos règles.") },
  { icon: ShieldCheck, title: tk("Contrôlé automatiquement"), text: tk("Totaux recalculés, formats vérifiés, niveau de confiance par champ : ce qui doit être vérifié est signalé.") },
  { icon: FileCheck2, title: tk("Révision côte à côte"), text: tk("Le document à gauche, les données à droite. Un clic sur une valeur la retrouve dans la page.") },
  { icon: Table2, title: tk("Tableau de données"), text: tk("Toutes vos extractions dans une grille : tri, filtres, totaux, correction directe.") },
  { icon: FileSpreadsheet, title: tk("Exports en un clic"), text: tk("Excel mis en forme, CSV, JSON. Vos données partent là où vous travaillez.") },
];

export default function Landing() {
  const { authed } = useAuth();
  const { data } = useQuery({ queryKey: ["plans"], queryFn: () => api<PlansResponse>("/billing/plans") });

  return (
    <div className="min-h-full bg-canvas">
      <header className="sticky top-0 z-30 border-b border-line/70 bg-canvas/85 backdrop-blur">
        <div className="mx-auto flex max-w-[1240px] items-center justify-between px-4 py-4 md:px-8">
          <Logo />
          <nav className="flex items-center gap-2">
            <LangSwitch className="mr-1" />
            <a href="#tarifs" className="btn-ghost hidden sm:inline-flex">{t("Tarifs")}</a>
            {authed ? (
              <Link to="/app" className="btn-primary">{t("Mon espace")} <ArrowRight className="h-4 w-4" /></Link>
            ) : (
              <>
                <Link to="/login" className="btn-ghost">{t("Connexion")}</Link>
                <Link to="/register" className="btn-primary">{t("Essai gratuit")}</Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute -right-40 -top-40 h-[520px] w-[520px] rounded-full bg-brand/10 blur-3xl" />
        <div className="mx-auto grid max-w-[1240px] items-center gap-12 px-4 py-16 md:px-8 md:py-24 lg:grid-cols-[1.1fr_1fr]">
          <div>
            <div className="eyebrow mb-4">{t("OCR intelligente · propulsée par l'IA")}</div>
            <h1 className="text-[44px] leading-[1.08] md:text-[64px]">
              {rich(t("Vos documents, <br/>enfin <em>lisibles</em> par vos outils."), { em: (c) => <em className="font-light text-brand">{c}</em> })}
            </h1>
            <p className="mt-6 max-w-xl text-[17px] font-light leading-relaxed text-muted">
              {t("SAH-IA OCR lit n'importe quel document, extrait exactement les données que vous choisissez, les contrôle et vous les livre en tableau, Excel ou CSV.")}
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={authed ? "/app/documents" : "/register"} className="btn-primary px-6 py-3 text-[15px]">
                {t("Commencer gratuitement")} <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#fonctionnalites" className="btn-secondary px-6 py-3 text-[15px]">{t("Découvrir")}</a>
            </div>
            <p className="mt-4 text-sm text-muted">{t("50 crédits offerts chaque mois · sans carte bancaire")}</p>
          </div>

          <div className="card relative overflow-hidden p-0 shadow-lift">
            <div className="flex items-center gap-1.5 border-b border-line bg-surface px-4 py-3">
              <span className="h-2.5 w-2.5 rounded-full bg-flare/60" />
              <span className="h-2.5 w-2.5 rounded-full bg-star/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-ok/60" />
              <span className="ml-3 text-xs text-muted">facture_fournisseur.pdf</span>
            </div>
            <div className="grid grid-cols-2">
              <div className="space-y-2 border-r border-line p-5">
                <div className="h-3 w-24 rounded bg-ink/10" />
                <div className="h-2 w-32 rounded bg-ink/5" />
                <div className="h-2 w-28 rounded bg-ink/5" />
                <div className="mt-5 h-2 w-full rounded bg-ink/5" />
                <div className="h-2 w-full rounded bg-ink/5" />
                <div className="h-2 w-3/4 rounded bg-ink/5" />
                <div className="mt-5 ml-auto h-3 w-20 rounded bg-brand/30 ring-2 ring-brand/40" />
              </div>
              <div className="space-y-3 p-5 text-[13px]">
                {[
                  [t("Fournisseur"), "Atelier Ravo SARL", 0.97],
                  [t("N° facture"), "F-2026-0412", 0.99],
                  [t("Date"), "2026-11-28", 0.95],
                  [t("Total TTC"), fmtMoney(124500, "eur"), 0.93],
                ].map(([k, v, c]) => (
                  <div key={k as string}>
                    <div className="text-[11px] uppercase tracking-wider text-muted">{k}</div>
                    <div className="flex items-center gap-2 text-ink">
                      <span className={`h-1.5 w-1.5 rounded-full ${(c as number) > 0.94 ? "bg-ok" : "bg-star"}`} />
                      {v}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section id="fonctionnalites" className="border-y border-line bg-paper">
        <div className="mx-auto max-w-[1240px] px-4 py-20 md:px-8">
          <div className="eyebrow mb-3">{t("Fonctionnalités")}</div>
          <h2 className="max-w-2xl text-[36px] leading-tight md:text-[44px]">{t("De la page à la donnée validée, sans ressaisie.")}</h2>
          <div className="mt-12 grid gap-x-10 gap-y-10 md:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title}>
                <div className="mb-4 grid h-11 w-11 place-items-center rounded-sm bg-brand-50 text-brand">
                  <Icon className="h-5 w-5" strokeWidth={1.6} />
                </div>
                <h3 className="text-[22px]">{t(title)}</h3>
                <p className="mt-2 text-[15px] font-light leading-relaxed text-muted">{t(text)}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="tarifs" className="mx-auto max-w-[1240px] px-4 py-20 md:px-8">
        <div className="mb-10 text-center">
          <div className="eyebrow mb-3">{t("Tarifs")}</div>
          <h2 className="text-[36px] md:text-[44px]">{t("Vous payez ce que vous traitez.")}</h2>
          <p className="mx-auto mt-3 max-w-xl font-light text-muted">
            {t("Un abonnement inclut des crédits chaque mois. Besoin de plus ? Ajoutez un pack, valable 12 mois.")}
          </p>
        </div>
        {data && (
          <PricingCards
            plans={data.plans}
            currency={data.currency}
            renderAction={(p) => (
              <Link to={authed ? "/app/billing" : "/register"} className={p.code === "pro" ? "btn-primary w-full" : "btn-secondary w-full"}>
                {p.code === "free" ? t("Commencer") : t("Choisir {name}", { name: p.name })}
              </Link>
            )}
          />
        )}
        <div className="mx-auto mt-14 max-w-2xl">
          <h3 className="mb-4 text-center text-2xl">{t("Comment les crédits sont décomptés")}</h3>
          <CreditRules />
        </div>
      </section>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-[1240px] flex-col items-start justify-between gap-4 px-4 py-8 text-sm text-muted md:flex-row md:items-center md:px-8">
          <Logo />
          <span className="flex flex-wrap items-center gap-x-5 gap-y-1">
            <Link to="/confidentialite" className="hover:text-brand">{t("Confidentialité")}</Link>
            <span>© {new Date().getFullYear()} Sahaza Group — SAH-IA OCR</span>
          </span>
        </div>
      </footer>
    </div>
  );
}
