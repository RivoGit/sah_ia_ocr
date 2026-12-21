import { locale, t } from "./i18n";

export const fmtMoney = (cents: number, currency = "eur") =>
  new Intl.NumberFormat(locale(), { style: "currency", currency: currency.toUpperCase(), maximumFractionDigits: cents % 100 ? 2 : 0 }).format(
    cents / 100,
  );

export const fmtInt = (n: number) => new Intl.NumberFormat(locale()).format(n);

export const fmtDate = (iso?: string | null, withTime = false) =>
  iso
    ? new Intl.DateTimeFormat(locale(), {
        day: "2-digit",
        month: "short",
        year: "numeric",
        ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
      }).format(new Date(iso))
    : "—";

export const fmtSize = (bytes: number) =>
  bytes > 1024 * 1024
    ? `${new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 }).format(bytes / 1024 / 1024)} ${t("Mo")}`
    : `${Math.max(1, Math.round(bytes / 1024))} ${t("Ko")}`;

/** "1 234,56" | "1,234.56" → 1234.56 (même logique que le backend). */
export function parseAmount(raw: unknown): number | null {
  if (raw === null || raw === undefined || raw === "") return null;
  if (typeof raw === "number") return raw;
  let s = String(raw).trim();
  let neg = false;
  if (s.startsWith("(") && s.endsWith(")")) {
    neg = true;
    s = s.slice(1, -1);
  }
  s = s.replace(/[€$£]|EUR|USD|MGA|Ar\b/gi, "").replace(/[\s  ']/g, "");
  if (s.endsWith("-")) {
    neg = true;
    s = s.slice(0, -1);
  }
  if (s.startsWith("-")) {
    neg = true;
    s = s.slice(1);
  }
  if (s.includes(",") && s.includes(".")) {
    s = s.lastIndexOf(",") > s.lastIndexOf(".") ? s.replace(/\./g, "").replace(",", ".") : s.replace(/,/g, "");
  } else if (s.includes(",")) {
    s = (s.match(/,/g) || []).length > 1 ? s.replace(/,/g, "") : s.replace(",", ".");
  } else if ((s.match(/\./g) || []).length > 1) {
    s = s.replace(/\./g, "");
  }
  const v = Number(s);
  if (!s || Number.isNaN(v)) return null;
  return neg ? -v : v;
}

/** Valeur de tri d'un champ numérique : accepte un taux écrit « 20 % ». */
export const parseNumeric = (raw: unknown) => parseAmount(typeof raw === "string" ? raw.replace(/\s*%\s*$/, "") : raw);

export const fmtAmount = (n: number) =>
  new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(n);
