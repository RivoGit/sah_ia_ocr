import clsx from "clsx";
import { LANGS, t, useLang } from "@/lib/i18n";

/** Sélecteur de langue FR | EN. */
export function LangSwitch({ className }: { className?: string }) {
  const { lang, setLang } = useLang();
  return (
    <div className={clsx("inline-flex rounded-[7px] border border-line bg-paper p-0.5 text-[11.5px] font-medium", className)} role="group" aria-label={t("Langue")}>
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          onClick={() => setLang(l.code)}
          aria-pressed={lang === l.code}
          title={l.name}
          lang={l.code}
          className={clsx("rounded-[5px] px-1.5 py-0.5 transition", lang === l.code ? "bg-brand text-white" : "text-muted hover:text-ink")}
        >
          {l.label}
        </button>
      ))}
    </div>
  );
}
