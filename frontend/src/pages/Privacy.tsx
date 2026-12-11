import { Link } from "react-router-dom";
import { Logo } from "@/components/Logo";
import { LangSwitch } from "@/components/LangSwitch";
import { fmtDate } from "@/lib/format";
import { t, useLang } from "@/lib/i18n";
import { PRIVACY, PRIVACY_UPDATED } from "@/locales/privacy";

/** Politique de confidentialité (page publique). */
export default function Privacy() {
  const { lang } = useLang();
  const doc = PRIVACY[lang];
  return (
    <div className="min-h-full bg-surface">
      <header className="border-b border-line bg-paper">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-4 py-4 md:px-8">
          <Link to="/"><Logo /></Link>
          <LangSwitch />
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-12 md:px-8">
        <h1 className="text-4xl font-light">{doc.title}</h1>
        <p className="mt-2 text-sm text-muted">{t("Mise à jour le {date}", { date: fmtDate(PRIVACY_UPDATED) })}</p>
        <p className="mt-6 font-light leading-relaxed text-ink-soft">{doc.intro}</p>
        {doc.sections.map((s) => (
          <section key={s.title} className="mt-9">
            <h2 className="mb-3 text-2xl">{s.title}</h2>
            {s.paragraphs?.map((p) => (
              <p key={p} className="mb-3 font-light leading-relaxed text-ink-soft">{p}</p>
            ))}
            {s.items && (
              <ul className="list-disc space-y-1.5 pl-5 font-light leading-relaxed text-ink-soft">
                {s.items.map((i) => <li key={i}>{i}</li>)}
              </ul>
            )}
          </section>
        ))}
        <p className="mt-12 border-t border-line pt-6 text-sm">
          <Link to="/" className="link">{t("Retour à l'accueil")}</Link>
        </p>
      </main>
    </div>
  );
}
