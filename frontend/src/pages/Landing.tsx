import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { PlansResponse } from "@/lib/types";
import { Logo } from "@/components/Logo";
import { LangSwitch } from "@/components/LangSwitch";
import HeroDemo from "@/components/landing/HeroDemo";
import { AnyDocument, CheckTotals, ExportFormats, PickFields, SideBySide, SortGrid } from "@/components/landing/Scenes";
import { CreditRules, PricingCards } from "@/components/Pricing";
import { rich, t, tk } from "@/lib/i18n";

/** Pas de « : » seul en début de ligne. */
const nb = (s: string) => s.replace(/ ([:;?!»])/g, "\u00a0$1");

/** Chaque fonction est montrée par une petite scène ; span : largeur sur 12 colonnes. */
const FEATURES = [
  { scene: PickFields, span: "lg:col-span-7", title: tk("Vous choisissez les données"), text: tk("Modèles prêts à l'emploi ou personnalisés : champs simples et tableaux de lignes, extraits selon vos règles.") },
  { scene: AnyDocument, span: "lg:col-span-5", title: tk("Tout document"), text: tk("PDF natifs, scans, photos : factures, relevés, grands livres, bulletins, pièces d'identité, contrats.") },
  { scene: CheckTotals, span: "lg:col-span-5", title: tk("Contrôlé automatiquement"), text: tk("Totaux recalculés, formats vérifiés, niveau de confiance par champ : ce qui doit être vérifié est signalé.") },
  { scene: SideBySide, span: "lg:col-span-7", title: tk("Révision côte à côte"), text: tk("Le document à gauche, les données à droite. Un clic sur une valeur la retrouve dans la page.") },
  { scene: SortGrid, span: "lg:col-span-7", title: tk("Tableau de données"), text: tk("Toutes vos extractions dans une grille : tri, filtres, totaux, correction directe.") },
  { scene: ExportFormats, span: "lg:col-span-5", title: tk("Exports en un clic"), text: tk("Excel mis en forme, CSV, JSON. Vos données partent là où vous travaillez.") },
];

export default function Landing() {
  const { authed } = useAuth();
  const { data } = useQuery({ queryKey: ["plans"], queryFn: () => api<PlansResponse>("/billing/plans") });

  return (
    <div className="min-h-full bg-canvas">
      <header className="sticky top-0 z-30 border-b border-line/70 bg-canvas/85 backdrop-blur">
        <div className="mx-auto flex max-w-[1320px] items-center justify-between px-4 py-3 sm:py-4 md:px-8">
          <Logo className="hidden shrink-0 sm:inline-flex" />
          <Logo compact className="shrink-0 whitespace-nowrap sm:hidden" />
          <nav className="flex items-center gap-1 sm:gap-2">
            <LangSwitch className="mr-1" />
            <a href="#tarifs" className="btn-ghost hidden sm:inline-flex">{t("Tarifs")}</a>
            {authed ? (
              <Link to="/app" className="btn-primary">{t("Mon espace")} <ArrowRight className="h-4 w-4" /></Link>
            ) : (
              <>
                <Link to="/login" className="btn-ghost">{t("Connexion")}</Link>
                <Link to="/register" className="btn-primary hidden sm:inline-flex">{t("Essai gratuit")}</Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <section className="relative overflow-hidden">
        <div className="lp-hex left-auto h-[900px] w-[1100px] -right-48 -top-40" />
        <div className="relative mx-auto grid max-w-[1320px] items-center gap-x-12 gap-y-14 px-4 pb-20 pt-14 md:px-8 md:pb-28 md:pt-20 xl:grid-cols-[1fr_1.28fr]">
          <div>
            <h1 className="lp-title">
              {rich(t("Vos documents, <br/>enfin <em>lisibles</em> par vos outils."), { em: (c) => <em className="lp-focus font-light text-brand">{c}</em> })}
            </h1>
            <p className="mt-7 max-w-[34rem] text-[18px] font-light leading-relaxed text-muted">
              {t("SAH-IA OCR lit n'importe quel document, extrait exactement les données que vous choisissez, les contrôle et vous les livre en tableau, Excel ou CSV.")}
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Link to={authed ? "/app/documents" : "/register"} className="btn-primary group px-6 py-3.5 text-[16px]">
                {t("Commencer gratuitement")} <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1" />
              </Link>
              <a href="#fonctionnalites" className="btn-secondary px-6 py-3.5 text-[16px]">{t("Découvrir")}</a>
            </div>
            <p className="mt-5 text-sm text-muted">{t("50 crédits offerts chaque mois · sans carte bancaire")}</p>
          </div>
          <HeroDemo />
        </div>
      </section>

      <section id="fonctionnalites" className="scroll-mt-20 border-t border-line bg-paper">
        <div className="mx-auto max-w-[1320px] px-4 py-20 md:px-8 md:py-28">
          <h2 className="max-w-3xl text-[38px] leading-[1.08] tracking-[-.02em] md:text-[56px]">{t("De la page à la donnée validée, sans ressaisie.")}</h2>
          <div className="mt-12 grid gap-4 md:mt-16 md:gap-5 lg:grid-cols-12">
            {FEATURES.map(({ scene: Scene, span, title, text }) => (
              <article key={title} className={`lp-feature min-w-0 ${span}`}>
                <div className="lp-scene"><Scene /></div>
                <div className="px-5 pb-7 pt-5 sm:px-7">
                  <h3 className="text-[25px] leading-tight">{t(title)}</h3>
                  <p className="mt-2 max-w-[52ch] text-[15.5px] font-light leading-relaxed text-muted">{nb(t(text))}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section id="tarifs" className="mx-auto max-w-[1320px] scroll-mt-20 px-4 py-20 md:px-8 md:py-28">
        <div className="mb-10 text-center">
          <h2 className="text-[38px] leading-[1.08] tracking-[-.02em] md:text-[56px]">{t("Vous payez ce que vous traitez.")}</h2>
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

      <section className="relative overflow-hidden border-t border-line bg-brand-50">
        <div className="lp-hex left-1/2 h-[620px] w-[1200px] -translate-x-1/2 -top-20" />
        <div className="relative mx-auto max-w-[1320px] px-4 py-24 text-center md:px-8 md:py-32">
          <h2 className="mx-auto max-w-4xl text-balance text-[40px] leading-[1.06] tracking-[-.02em] md:text-[64px]">{t("Votre prochaine facture se lira toute seule.")}</h2>
          <Link to={authed ? "/app/documents" : "/register"} className="btn-primary group mt-10 px-7 py-4 text-[17px]">
            {authed ? t("Importer un document") : t("Commencer gratuitement")} <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-[1320px] flex-col items-start justify-between gap-4 px-4 py-8 text-sm text-muted md:flex-row md:items-center md:px-8">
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
