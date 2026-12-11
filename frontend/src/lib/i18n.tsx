/**
 * Multilingue FR / EN.
 *
 * Le texte français sert de clé : t("Tableau de bord") renvoie le texte tel quel en français et sa
 * traduction (src/locales/en.ts) en anglais. Variables : t("{n} crédits", { n: 12 }).
 * Pluriel : plural(n, "{n} ligne", "{n} lignes").
 * tk("…") marque un texte traduit plus tard (ex. constante de module), sans le traduire.
 * Mise en forme dans une phrase : rich(t("Des données <em>fiables</em>"), { em: (c) => <em>{c}</em> }) ; <br/> = saut de ligne.
 * Vérification des traductions manquantes : npm run i18n:check
 */
import { createContext, Fragment, useCallback, useContext, useEffect, useState, type ReactElement, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { EN } from "@/locales/en";

export type Lang = "fr" | "en";
export const LANGS: { code: Lang; label: string; name: string }[] = [
  { code: "fr", label: "FR", name: "Français" },
  { code: "en", label: "EN", name: "English" },
];
const STORAGE_KEY = "sahia.lang";

function detect(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "fr" || saved === "en") return saved;
  } catch {
    /* stockage indisponible */
  }
  return (navigator.language || "fr").toLowerCase().startsWith("fr") ? "fr" : navigator.language ? "en" : "fr";
}

let current: Lang = detect();
document.documentElement.lang = current;
const listeners = new Set<(l: Lang) => void>();

export const getLang = () => current;
/** Locale Intl utilisée pour les dates, nombres et montants. */
export const locale = () => (current === "en" ? "en-GB" : "fr-FR");

export function setLang(l: Lang) {
  if (l === current) return;
  current = l;
  document.documentElement.lang = l;
  try {
    localStorage.setItem(STORAGE_KEY, l);
  } catch {
    /* stockage indisponible */
  }
  listeners.forEach((fn) => fn(l));
}

type Vars = Record<string, string | number | null | undefined>;

function fill(s: string, vars?: Vars) {
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] === undefined || vars[k] === null ? m : String(vars[k]))) : s;
}

export function t(fr: string, vars?: Vars): string {
  return fill(current === "en" ? EN[fr] ?? fr : fr, vars);
}

/** Pluriel : en français 0 et 1 sont au singulier, en anglais seul 1 l'est. */
export function plural(n: number, one: string, other: string, vars?: Vars): string {
  const single = current === "en" ? n === 1 : Math.abs(n) < 2;
  return t(single ? one : other, { n, ...vars });
}

/** Remplace les balises <x>…</x> d'un texte traduit par des éléments React ; <br/> devient un saut de ligne. */
export function rich(text: string, tags: Record<string, (content: string) => ReactElement> = {}): ReactNode {
  const parts: ReactNode[] = [];
  const re = /<(\w+)>(.*?)<\/\1>|<br\s*\/?>/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push(text.slice(last, m.index));
    if (m[1] && tags[m[1]]) parts.push(<Fragment key={m.index}>{tags[m[1]](m[2])}</Fragment>);
    else if (m[1]) parts.push(m[2]);
    else parts.push(<br key={m.index} />);
    last = re.lastIndex;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}

/** Marqueur pour l'outil de vérification : le texte sera traduit à l'affichage avec t(). */
export const tk = <T extends string>(fr: T): T => fr;

const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void } | null>(null);

/** Fournit la langue ; tout le contenu est recréé au changement de langue (key) et les données serveur rechargées. */
export function I18nProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [lang, setState] = useState<Lang>(current);
  useEffect(() => {
    const fn = (l: Lang) => {
      setState(l);
      qc.invalidateQueries(); // libellés renvoyés par l'API (statuts, contrôles, modèles système…)
    };
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  }, [qc]);
  const change = useCallback((l: Lang) => setLang(l), []);
  return (
    <LangContext.Provider value={{ lang, setLang: change }}>
      <Fragment key={lang}>{children}</Fragment>
    </LangContext.Provider>
  );
}

export function useLang() {
  const ctx = useContext(LangContext);
  if (!ctx) throw new Error("useLang hors I18nProvider");
  return ctx;
}
