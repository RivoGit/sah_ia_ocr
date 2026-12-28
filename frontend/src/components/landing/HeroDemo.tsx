/**
 * Démonstration de l'accueil : un document est balayé, chaque donnée trouvée quitte la page et se range
 * dans le tableau, puis le contrôle s'affiche. Trois documents fictifs, au choix ou à la suite.
 */
import clsx from "clsx";
import { CheckCircle2, Pause, Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { fmtAmount } from "@/lib/format";
import { reducedMotion, useInView } from "@/lib/motion";
import { t, tk } from "@/lib/i18n";
import "./landing.css";

type MarkFn = (id: string, className?: string) => ReactNode;

interface Demo {
  key: string;
  tab: string;
  file: string;
  /** Valeurs à trouver dans la page : identifiant → texte. */
  values: Record<string, string>;
  sheet: (m: MarkFn) => ReactNode;
  /** Résultat : fiche (libellé, identifiant) ou tableau (colonnes, lignes d'identifiants). */
  fields?: [string, string][];
  columns?: { label: string; num?: boolean }[];
  rows?: string[][];
  check: string;
}

const Bar = ({ w, className }: { w: string; className?: string }) => <span className={clsx("lp-bar", className)} style={{ width: w }} />;

function demos(): Demo[] {
  const n = fmtAmount;
  return [
    {
      key: "invoice",
      tab: tk("Facture"),
      file: "facture_fournisseur",
      values: { sup: "Atelier Ravo SARL", no: "F-2026-0412", date: "28/11/2026", ht: n(1037.5), vat: n(207.5), ttc: n(1245) },
      sheet: (m) => (
        <>
          <div className="flex items-start justify-between">
            <div>
              <div className="font-title text-[15px] text-ink">{m("sup")}</div>
              <Bar w="92px" className="mt-2" />
              <Bar w="70px" className="mt-1.5" />
            </div>
            <div className="text-right">
              <div className="font-title text-[17px] text-brand">{t("Facture")}</div>
              <div className="mt-1">{m("no")}</div>
              <div className="mt-0.5">{m("date")}</div>
            </div>
          </div>
          <div className="mt-6 border-y border-line py-1.5 text-[9.5px] text-muted lp-invoice-row">
            <span>{t("Désignation")}</span>
            <span>{t("Qté")}</span>
            <span>{t("Montant")}</span>
          </div>
          {[
            [t("Table en chêne"), "1", n(620)],
            [t("Chaises assorties"), "4", n(360)],
            [t("Livraison"), "1", n(57.5)],
          ].map(([a, b, c]) => (
            <div key={a} className="lp-invoice-row border-b border-line/60 py-2">
              <span>{a}</span>
              <span>{b}</span>
              <span>{c}</span>
            </div>
          ))}
          <div className="ml-auto mt-5 w-[62%] space-y-1.5">
            <div className="flex justify-between"><span className="text-muted">{t("Total HT")}</span>{m("ht")}</div>
            <div className="flex justify-between"><span className="text-muted">{t("TVA 20 %")}</span>{m("vat")}</div>
            <div className="flex justify-between border-t border-line pt-1.5 text-[12.5px] font-normal text-ink"><span>{t("Total TTC")}</span>{m("ttc")}</div>
          </div>
        </>
      ),
      fields: [
        [tk("Fournisseur"), "sup"],
        [tk("N° facture"), "no"],
        [tk("Date"), "date"],
        [tk("Total HT"), "ht"],
        [tk("TVA"), "vat"],
        [tk("Total TTC"), "ttc"],
      ],
      check: tk("Total recalculé : HT + TVA = TTC"),
    },
    {
      key: "bank",
      tab: tk("Relevé bancaire"),
      file: "releve_novembre",
      values: {
        d1: "03/11", l1: t("Virement client"), a1: n(2480), d2: "09/11", l2: t("Loyer bureau"), a2: `-${n(850)}`,
        d3: "17/11", l3: t("Fournitures"), a3: `-${n(126.4)}`, d4: "26/11", l4: t("Carte bancaire"), a4: `-${n(64.9)}`,
      },
      sheet: (m) => (
        <>
          <div className="flex items-end justify-between border-b-2 border-brand/70 pb-3">
            <div className="font-title text-[17px] text-ink">{t("Relevé de compte")}</div>
            <div className="text-muted">11/2026</div>
          </div>
          <div className="mt-3 flex gap-6"><Bar w="80px" /><Bar w="110px" /></div>
          <div className="mt-6 flex justify-between text-muted"><span>{t("Ancien solde")}</span><span>{n(3120)}</span></div>
          <div className="mt-3">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="lp-bank-row border-t border-line/70 py-[9px]">
                {m(`d${i}`)}
                {m(`l${i}`)}
                {m(`a${i}`, "text-right")}
              </div>
            ))}
          </div>
          <div className="mt-1 flex justify-between border-t border-ink/40 pt-2.5 text-[12.5px] font-normal text-ink">
            <span>{t("Nouveau solde")}</span>
            <span>{n(4558.7)}</span>
          </div>
          <Bar w="100%" className="mt-6" />
          <Bar w="76%" className="mt-1.5" />
        </>
      ),
      columns: [{ label: tk("Date") }, { label: tk("Libellé") }, { label: tk("Montant"), num: true }],
      rows: [["d1", "l1", "a1"], ["d2", "l2", "a2"], ["d3", "l3", "a3"], ["d4", "l4", "a4"]],
      check: tk("Ancien solde + opérations = nouveau solde"),
    },
    {
      key: "ledger",
      tab: tk("Grand livre"),
      file: "grand_livre_2026",
      values: {
        c1: "606400", l1: t("Achat papier"), b1: n(180), r1: "—", c2: "401000", l2: t("Achat papier"), b2: "—", r2: n(180),
        c3: "512000", l3: t("Règlement client"), b3: n(960), r3: "—", c4: "411000", l4: t("Règlement client"), b4: "—", r4: n(960),
      },
      sheet: (m) => (
        <>
          <div className="text-center font-title text-[17px] text-ink">{t("Grand livre")}</div>
          <div className="mt-1 text-center text-muted">{t("Exercice")} 2026</div>
          <div className="lp-ledger-row mt-6 border-b border-ink/40 pb-1.5 text-[9.5px] text-muted">
            <span>{t("Compte")}</span><span>{t("Libellé")}</span><span className="text-right">{t("Débit")}</span><span className="text-right">{t("Crédit")}</span>
          </div>
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="lp-ledger-row border-b border-line/70 py-[10px]">
              {m(`c${i}`)}
              {m(`l${i}`)}
              {m(`b${i}`, "text-right")}
              {m(`r${i}`, "text-right")}
            </div>
          ))}
          <div className="lp-ledger-row pt-2.5 text-[12px] font-normal text-ink">
            <span /><span>{t("Totaux")}</span><span className="text-right">{n(1140)}</span><span className="text-right">{n(1140)}</span>
          </div>
          <Bar w="100%" className="mt-7" />
          <Bar w="88%" className="mt-1.5" />
          <Bar w="54%" className="mt-1.5" />
        </>
      ),
      columns: [{ label: tk("Compte") }, { label: tk("Libellé") }, { label: tk("Débit"), num: true }, { label: tk("Crédit"), num: true }],
      rows: [1, 2, 3, 4].map((i) => [`c${i}`, `l${i}`, `b${i}`, `r${i}`]),
      check: tk("Débits et crédits équilibrés"),
    },
  ];
}

const SCAN_MS = 2600;
const FLIGHT_MS = 720;
const HOLD_MS = 3400;

export default function HeroDemo() {
  const [all] = useState(demos);
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(() => !reducedMotion());
  const [found, setFound] = useState<Set<string>>(new Set());
  const [filled, setFilled] = useState<Set<string>>(new Set());
  const [done, setDone] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const beam = useRef<HTMLDivElement>(null);
  const air = useRef<HTMLDivElement>(null);
  const visible = useInView(stage, { threshold: 0.2 });
  const demo = all[idx];

  const showAll = useCallback((d: Demo) => {
    const ids = new Set(Object.keys(d.values));
    setFound(ids);
    setFilled(ids);
    setDone(true);
  }, []);

  useEffect(() => {
    if (!playing) {
      showAll(demo);
      return;
    }
    if (!visible) return;
    setFound(new Set());
    setFilled(new Set());
    setDone(false);
    const timers: number[] = [];
    const layer = air.current;
    const later = (fn: () => void, ms: number) => timers.push(window.setTimeout(fn, ms));

    const fly = (id: string, from: Element) => {
      const to = stage.current?.querySelector(`[data-cell="${id}"]`);
      const base = stage.current?.getBoundingClientRect();
      if (!to || !base || !layer) return;
      const a = from.getBoundingClientRect();
      const b = to.getBoundingClientRect();
      const chip = document.createElement("span");
      chip.className = "lp-chip";
      chip.textContent = demo.values[id];
      layer.appendChild(chip);
      const [x0, y0, x1, y1] = [a.left - base.left, a.top - base.top, b.left - base.left, b.top - base.top];
      const at = (x: number, y: number, s: number) => `translate(${x}px, ${y}px) scale(${s})`;
      chip.animate(
        [
          { transform: at(x0, y0, 0.92), opacity: 0 },
          { transform: at(x0, y0 - 4, 1.06), opacity: 1, offset: 0.18 },
          { transform: at((x0 + x1) / 2, Math.min(y0, y1) - 26, 1.12), opacity: 1, offset: 0.58 },
          { transform: at(x1, y1, 1), opacity: 0.9 },
        ],
        { duration: FLIGHT_MS, easing: "cubic-bezier(.45,.05,.25,1)", fill: "forwards" },
      );
      later(() => {
        chip.remove();
        setFilled((s) => new Set(s).add(id));
      }, FLIGHT_MS - 40);
    };

    // le faisceau descend à vitesse constante : chaque donnée part quand il passe dessus
    const START = 550;
    later(() => {
      const page = sheet.current;
      if (!page) return;
      const h = page.offsetHeight;
      beam.current?.animate(
        [{ transform: "translateY(-90px)", opacity: 0 }, { opacity: 1, offset: 0.06 }, { opacity: 1, offset: 0.94 }, { transform: `translateY(${h}px)`, opacity: 0 }],
        { duration: SCAN_MS, easing: "linear" },
      );
      const top = page.getBoundingClientRect().top;
      const marks = [...page.querySelectorAll<HTMLElement>("[data-mark]")].map((el) => ({ el, id: el.dataset.mark!, y: el.getBoundingClientRect().top - top }));
      let last = 0;
      marks.forEach(({ el, id, y }, i) => {
        const when = Math.max(0, ((y + 100) / (h + 90)) * SCAN_MS) + (i % 4) * 60;
        last = Math.max(last, when);
        later(() => {
          setFound((s) => new Set(s).add(id));
          fly(id, el);
        }, when);
      });
      later(() => setDone(true), last + FLIGHT_MS + 300);
      later(() => setIdx((i) => (i + 1) % all.length), last + FLIGHT_MS + 300 + HOLD_MS);
    }, START);

    return () => {
      timers.forEach(clearTimeout);
      layer?.replaceChildren();
      beam.current?.getAnimations().forEach((x) => x.cancel());
    };
  }, [demo, playing, visible, all.length, showAll]);

  const mark: MarkFn = (id, className) => (
    <span className={clsx("block", className)}>
      <span data-mark={id} className={clsx("lp-mark", found.has(id) && "is-found")}>{demo.values[id]}</span>
    </span>
  );
  const cell = (id: string) => (
    <span data-cell={id} className={clsx("lp-cell", filled.has(id) && "is-filled")}>{demo.values[id]}</span>
  );

  return (
    <div className="lp-demo">
      <div ref={stage} className="lp-stage" role="img" aria-label={t("Démonstration : les données d'un document sont lues puis rangées dans un tableau.")}>
        <div className="lp-under" />
        <div className="lp-under lp-under-2" />
        <div key={demo.key} className="lp-sheet-in">
          <div ref={sheet} className="lp-sheet">
            {demo.sheet(mark)}
            <div ref={beam} className="lp-beam" />
          </div>
        </div>

        <div className="lp-result">
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
            <span className="truncate text-[13px] font-normal text-ink">{demo.file}</span>
            <span className="shrink-0 text-xs tabular-nums text-muted">{filled.size} / {Object.keys(demo.values).length}</span>
          </div>
          {demo.fields ? (
            <dl className="px-4 py-1.5">
              {demo.fields.map(([label, id]) => (
                <div key={id} className="flex items-baseline justify-between gap-3 border-b border-line/60 py-[8px] last:border-0">
                  <dt className="shrink-0 text-[12.5px] text-muted">{t(label)}</dt>
                  <dd className="text-[13px] text-ink">{cell(id)}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <table className="w-full text-[12px]">
              <thead>
                <tr className="text-left text-muted">
                  {demo.columns!.map((c) => (
                    <th key={c.label} className={clsx("px-2 py-2 font-normal first:pl-4 last:pr-4", c.num && "text-right")}>{t(c.label)}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="text-ink">
                {demo.rows!.map((r) => (
                  <tr key={r[0]} className="border-t border-line/60">
                    {r.map((id, i) => (
                      <td key={id} className={clsx("whitespace-nowrap px-2 py-[9px] first:pl-4 last:pr-4", demo.columns![i].num && "text-right")}>{cell(id)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className={clsx("lp-check", done && "is-done")}>
            <CheckCircle2 className="h-4 w-4 shrink-0" strokeWidth={1.8} />
            <span>{t(demo.check)}</span>
          </div>
        </div>
        <div ref={air} className="lp-air" />
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-1.5">
        {all.map((d, i) => (
          <button key={d.key} type="button" onClick={() => setIdx(i)} aria-pressed={i === idx} className={clsx("lp-tab", i === idx && "is-on")}>
            {t(d.tab)}
          </button>
        ))}
        <button type="button" className="lp-tab ml-auto px-2" onClick={() => setPlaying((p) => !p)} aria-label={playing ? t("Mettre la démonstration en pause") : t("Lancer la démonstration")}>
          {playing ? <Pause className="h-4 w-4" strokeWidth={1.7} /> : <Play className="h-4 w-4" strokeWidth={1.7} />}
        </button>
      </div>
    </div>
  );
}
