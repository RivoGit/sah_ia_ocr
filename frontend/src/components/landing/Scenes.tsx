/** Petites scènes de l'accueil : chacune montre une fonction, et se manipule quand c'est utile. Données fictives. */
import clsx from "clsx";
import { AlertTriangle, ArrowDown, ArrowUp, Check, CheckCircle2, FileSpreadsheet } from "lucide-react";
import { useRef, useState } from "react";
import { fmtAmount } from "@/lib/format";
import { useInView } from "@/lib/motion";
import { t, tk } from "@/lib/i18n";

const INVOICES = [
  { sup: "Atelier Ravo SARL", no: "F-2026-0412", date: "28/11/2026", vat: 207.5, ttc: 1245 },
  { sup: "Papeterie Lova", no: "PL-8841", date: "21/11/2026", vat: 31.6, ttc: 189.6 },
  { sup: "Transport Mira", no: "TM-0097", date: "14/11/2026", vat: 84, ttc: 504 },
];
type Col = keyof (typeof INVOICES)[number];
const COLS: { key: Col; label: string; num?: boolean }[] = [
  { key: "sup", label: tk("Fournisseur") },
  { key: "no", label: tk("N° facture") },
  { key: "date", label: tk("Date") },
  { key: "vat", label: tk("TVA"), num: true },
  { key: "ttc", label: tk("Total TTC"), num: true },
];
const show = (v: string | number) => (typeof v === "number" ? fmtAmount(v) : v);

/** Le visiteur choisit les champs, le tableau suit. */
export function PickFields() {
  const [on, setOn] = useState<Set<Col>>(new Set(["sup", "date", "ttc"]));
  const toggle = (k: Col) =>
    setOn((s) => {
      const n = new Set(s);
      if (n.has(k) && n.size > 1) n.delete(k);
      else n.add(k);
      return n;
    });
  const cols = COLS.filter((c) => on.has(c.key));
  return (
    <div className="flex h-full flex-col justify-center gap-5">
      <div className="flex flex-wrap gap-2">
        {COLS.map((c) => (
          <button key={c.key} type="button" aria-pressed={on.has(c.key)} onClick={() => toggle(c.key)} className={clsx("lp-pick", on.has(c.key) && "is-on")}>
            <span className="lp-pick-box"><Check className="h-3 w-3" strokeWidth={3} /></span>
            {t(c.label)}
          </button>
        ))}
      </div>
      <div className="lp-panel overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="text-left text-xs text-muted">
              {cols.map((c) => (
                <th key={c.key} className={clsx("lp-col px-4 py-2.5 font-normal", c.num && "text-right")}>{t(c.label)}</th>
              ))}
            </tr>
          </thead>
          <tbody className="text-ink">
            {INVOICES.map((r) => (
              <tr key={r.no} className="border-t border-line/70">
                {cols.map((c) => (
                  <td key={c.key} className={clsx("lp-col whitespace-nowrap px-4 py-2.5", c.num && "text-right tabular-nums")}>{show(r[c.key])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Deux factures : l'une est juste, l'autre a un total mal lu. */
export function CheckTotals() {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true });
  const item = (ok: boolean, ttc: number, delay: number) => (
    <div className="lp-panel p-4">
      <div className="flex justify-between text-[13px] text-muted"><span>{t("Total HT")}</span><span className="tabular-nums text-ink">{fmtAmount(420)}</span></div>
      <div className="mt-1.5 flex justify-between text-[13px] text-muted"><span>{t("TVA 20 %")}</span><span className="tabular-nums text-ink">{fmtAmount(84)}</span></div>
      <div className="mt-2 flex justify-between border-t border-line pt-2 text-[14px] text-ink">
        <span>{t("Total TTC")}</span>
        <span className={clsx("tabular-nums", !ok && "lp-wrong")}>{fmtAmount(ttc)}</span>
      </div>
      <div className={clsx("lp-verdict", ok ? "text-ok" : "text-warn", seen && "is-in")} style={{ transitionDelay: `${delay}ms` }}>
        {ok ? <CheckCircle2 className="h-4 w-4 shrink-0" strokeWidth={1.8} /> : <AlertTriangle className="h-4 w-4 shrink-0" strokeWidth={1.8} />}
        {ok ? t("Le compte est bon") : t("Écart de {n} : à vérifier", { n: fmtAmount(ttc - 504) })}
      </div>
    </div>
  );
  return (
    <div ref={ref} className="grid h-full content-center gap-3">
      {item(true, 504, 250)}
      {item(false, 540, 700)}
    </div>
  );
}

/** Survoler une valeur la montre dans la page. */
export function SideBySide() {
  const [at, setAt] = useState("ttc");
  const fields: [string, string, string][] = [
    ["sup", tk("Fournisseur"), "Transport Mira"],
    ["date", tk("Date"), "14/11/2026"],
    ["ttc", tk("Total TTC"), fmtAmount(504)],
  ];
  const zone = (id: string, text: string, className?: string) => (
    <span className={clsx("lp-zone", at === id && "is-on", className)}>{text}</span>
  );
  return (
    <div className="grid h-full grid-cols-[1.1fr_1fr] items-center gap-4 sm:gap-6">
      <div className="lp-panel lp-page text-[11px]">
        {zone("sup", "Transport Mira", "font-title text-[14px] text-ink")}
        <span className="lp-bar mt-2 w-3/5" />
        <div className="mt-4 text-right">{zone("date", "14/11/2026")}</div>
        <span className="lp-bar mt-4 w-full" />
        <span className="lp-bar mt-1.5 w-full" />
        <span className="lp-bar mt-1.5 w-4/5" />
        <span className="lp-bar mt-1.5 w-full" />
        <div className="mt-5 text-right">{zone("ttc", fmtAmount(504), "text-[13px] font-medium text-ink")}</div>
      </div>
      <div className="space-y-2">
        {fields.map(([id, label, value]) => (
          <button key={id} type="button" onMouseEnter={() => setAt(id)} onFocus={() => setAt(id)} onClick={() => setAt(id)} className={clsx("lp-field", at === id && "is-on")}>
            <span className="block text-xs text-muted">{t(label)}</span>
            <span className="block truncate text-[14px] text-ink">{value}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

/** Éventail de documents, qui s'ouvre à l'arrivée à l'écran. */
export function AnyDocument() {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true });
  const kinds = [t("Contrat"), t("Bulletin"), t("Facture"), t("Relevé"), t("Grand livre")];
  return (
    <div ref={ref} className={clsx("lp-fan", seen && "is-open")}>
      {kinds.map((k, i) => (
        <div key={k} className="lp-fan-card" style={{ "--i": i - 2 } as React.CSSProperties}>
          <span className="block whitespace-nowrap font-title text-[13px] text-ink">{k}</span>
          <span className="lp-bar mt-3 w-4/5" />
          <span className="lp-bar mt-1.5 w-3/5" />
          <span className="lp-bar mt-5 w-full" />
          <span className="lp-bar mt-1.5 w-full" />
          <span className="lp-bar mt-1.5 w-2/3" />
        </div>
      ))}
    </div>
  );
}

/** Tri d'un clic : les lignes glissent à leur nouvelle place. */
export function SortGrid() {
  const [key, setKey] = useState<Col>("ttc");
  const [desc, setDesc] = useState(true);
  const cols = COLS.filter((c) => c.key === "sup" || c.key === "date" || c.key === "ttc");
  const order = [...INVOICES].sort((a, b) => (a[key] < b[key] ? -1 : 1) * (desc ? -1 : 1));
  const total = INVOICES.reduce((s, r) => s + r.ttc, 0);
  const Arrow = desc ? ArrowDown : ArrowUp;
  return (
    <div className="flex h-full items-center">
      <div className="lp-panel w-full text-[13px]">
        <div className="lp-grid-row border-b border-line text-xs text-muted">
          {cols.map((c) => (
            <button key={c.key} type="button" className={clsx("lp-sort", c.num && "justify-end", key === c.key && "text-brand")} onClick={() => (key === c.key ? setDesc(!desc) : (setKey(c.key), setDesc(false)))}>
              {t(c.label)}
              <Arrow className={clsx("h-3 w-3", key !== c.key && "opacity-0")} />
            </button>
          ))}
        </div>
        <div className="relative" style={{ height: INVOICES.length * 44 }}>
          {INVOICES.map((r) => (
            <div key={r.no} className="lp-grid-row lp-grid-line text-ink" style={{ transform: `translateY(${order.indexOf(r) * 44}px)` }}>
              <span className="truncate">{r.sup}</span>
              <span>{r.date}</span>
              <span className="text-right tabular-nums">{fmtAmount(r.ttc)}</span>
            </div>
          ))}
        </div>
        <div className="lp-grid-row rounded-b bg-surface py-3 font-medium text-ink">
          <span>{t("Total")}</span><span /><span className="text-right tabular-nums">{fmtAmount(total)}</span>
        </div>
      </div>
    </div>
  );
}

/** Les mêmes données dans chaque format. */
export function ExportFormats() {
  const [fmt, setFmt] = useState<"Excel" | "CSV" | "JSON">("Excel");
  const rows = INVOICES.slice(0, 2);
  return (
    <div className="flex h-full flex-col justify-center gap-3">
      <div className="flex gap-1.5">
        {(["Excel", "CSV", "JSON"] as const).map((f) => (
          <button key={f} type="button" aria-pressed={f === fmt} onClick={() => setFmt(f)} className={clsx("lp-tab", f === fmt && "is-on")}>{f}</button>
        ))}
      </div>
      <div key={fmt} className="lp-panel lp-swap h-[190px] overflow-hidden text-[12.5px]">
        {fmt === "Excel" ? (
          <>
            <div className="flex items-center gap-2 border-b border-line px-3 py-2.5 text-ink"><FileSpreadsheet className="h-4 w-4 text-ok" strokeWidth={1.7} /> factures.xlsx</div>
            <div className="grid grid-cols-[1.4fr_1fr] [&>*]:border-b [&>*]:border-r [&>*]:border-line [&>*]:px-3 [&>*]:py-2">
              <span className="bg-brand-50 text-brand">{t("Fournisseur")}</span><span className="bg-brand-50 text-right text-brand">{t("Total TTC")}</span>
              {INVOICES.map((r) => [<span key={r.no} className="truncate text-ink">{r.sup}</span>, <span key={r.no + "t"} className="text-right tabular-nums text-ink">{fmtAmount(r.ttc)}</span>])}
            </div>
          </>
        ) : (
          <pre className="whitespace-pre-wrap p-4 font-mono text-[12px] leading-relaxed text-ink-soft">
            {fmt === "CSV"
              ? `fournisseur;total_ttc\n${INVOICES.map((r) => `${r.sup};${r.ttc.toFixed(2)}`).join("\n")}`
              : JSON.stringify(rows.map((r) => ({ fournisseur: r.sup, total_ttc: r.ttc })), null, 1)}
          </pre>
        )}
      </div>
    </div>
  );
}
