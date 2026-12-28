import clsx from "clsx";
import { AlertTriangle, CheckCircle2, Loader2, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { DocStatus } from "@/lib/types";
import { t } from "@/lib/i18n";
import "./app.css";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx("h-4 w-4 animate-spin", className)} />;
}

/** Chargement : la forme de ce qui arrive. page : écran entier (titre compris). */
export function Loading({ page }: { page?: boolean }) {
  return (
    <div aria-busy="true" aria-label={t("Chargement")}>
      {page && <div className="ui-skel mb-10 h-14 w-80 max-w-full" />}
      <div className="card space-y-5 p-6">
        {[72, 90, 58, 82, 66].map((w) => (
          <div key={w} className="flex items-center gap-4">
            <div className="ui-skel h-11 w-9 shrink-0 !rounded" />
            <div className="ui-skel h-4 !rounded" style={{ width: `${w}%` }} />
          </div>
        ))}
      </div>
    </div>
  );
}

/** Feuille miniature devant un document ; reading : balayée pendant le traitement. */
export function Sheet({ reading }: { reading?: boolean }) {
  return <span className={clsx("ui-sheet", reading && "is-reading")} aria-hidden="true"><i /><i /><i /><i /></span>;
}

export function SheetStack() {
  return (
    <div className="ui-stack" aria-hidden="true">
      {[0, 1, 2].map((k) => <span key={k}><i /><i /><i /><i /><i /></span>)}
    </div>
  );
}

/** Initiales dans l'hexagone du logo. */
export function HexMark({ name, on }: { name: string; on?: boolean }) {
  const letters = name.split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map((x) => x[0].toUpperCase()).join("");
  return <span className={clsx("ui-hex ui-hex-mark", on && "is-on")} aria-hidden="true">{letters || "?"}</span>;
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-9 flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
      <div>
        <h1 className="ui-hello">{title}</h1>
        {subtitle && <p className="mt-3 max-w-[46rem] text-[17px] font-light leading-relaxed text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

const STATUS_STYLE: Record<DocStatus, string> = {
  uploaded: "bg-surface text-muted",
  queued: "bg-surface text-muted",
  processing: "bg-star/15 text-warn",
  review: "bg-brand-50 text-brand",
  validated: "bg-ok/10 text-ok",
  failed: "bg-flare/10 text-flare",
  insufficient_credits: "bg-flare/10 text-flare",
};

export function StatusBadge({ status, label }: { status: DocStatus; label: string }) {
  return (
    <span className={clsx("badge whitespace-nowrap", STATUS_STYLE[status])}>
      {(status === "processing" || status === "queued") && <Spinner className="h-3 w-3" />}
      {status === "validated" && <CheckCircle2 className="h-3 w-3" />}
      {label}
    </span>
  );
}

export function ConfidenceDot({ value, corrected }: { value: number; corrected?: boolean }) {
  const tone = corrected ? "bg-ok" : value >= 0.85 ? "bg-ok" : value >= 0.6 ? "bg-star" : "bg-flare";
  const title = corrected ? t("Corrigé manuellement") : t("Confiance {p} %", { p: Math.round(value * 100) });
  return <span title={title} className={clsx("inline-block h-2 w-2 shrink-0 rounded-full", tone)} />;
}

export function Alert({ tone = "info", children }: { tone?: "info" | "error" | "success" | "warning"; children: ReactNode }) {
  const styles = {
    info: "border-line bg-surface text-ink-soft",
    error: "border-flare/30 bg-flare/5 text-flare",
    success: "border-ok/30 bg-ok/5 text-ok",
    warning: "border-star/40 bg-star/10 text-warn",
  }[tone];
  return (
    <div className={clsx("ui-pop flex items-start gap-2 rounded-sm border px-3.5 py-2.5 text-sm", styles)}>
      {tone === "error" || tone === "warning" ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> : null}
      {tone === "success" ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /> : null}
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** Écran vide. icon : à la place de la pile de feuilles quand il ne s'agit pas de documents. */
export function EmptyState({ icon, title, text, action }: { icon?: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center px-6 py-16 text-center">
      {icon ? <div className="ui-hex mb-5 h-[72px] w-16 bg-brand/10 text-brand">{icon}</div> : <div className="mb-5"><SheetStack /></div>}
      <h3 className="text-[28px] leading-tight">{title}</h3>
      {text && <p className="mt-2 max-w-md text-[15.5px] font-light leading-relaxed text-muted">{text}</p>}
      {action && <div className="mt-7">{action}</div>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/40 p-4 backdrop-blur-sm ui-veil md:items-center dark:bg-black/60" onMouseDown={onClose}>
      <div
        className={clsx("card ui-modal w-full p-6 shadow-lift md:p-8", wide ? "max-w-4xl" : "max-w-lg")}
        onMouseDown={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
      >
        <div className="mb-5 flex items-center justify-between gap-4">
          <h2 className="text-[28px] leading-tight">{title}</h2>
          <button className="btn-ghost -mr-2 p-2" onClick={onClose} aria-label={t("Fermer")}>
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

/** Chiffres côte à côte dans une même carte. className : nombre de colonnes. */
export function StatStrip({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={clsx("ui-strip", className)}>{children}</div>;
}

/** À placer dans un StatStrip. */
export function StatCard({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="px-6 py-5">
      <div className="text-[14px] text-ink-soft">{label}</div>
      <div className="ui-num mt-2.5 text-[40px]">{value}</div>
      {hint && <div className="mt-2 text-[13px] text-muted">{hint}</div>}
    </div>
  );
}

export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState({ x: 0, w: 0 });
  // la pastille suit le bouton choisi, même si la largeur des textes change
  const place = () => {
    const on = box.current?.querySelector<HTMLElement>("button.is-on");
    const next = { x: on?.offsetLeft ?? 0, w: on?.offsetWidth ?? 0 };
    setThumb((o) => (o.x === next.x && o.w === next.w ? o : next));
  };
  useLayoutEffect(place);
  useEffect(() => {
    const ro = new ResizeObserver(place);
    if (box.current) [...box.current.children].forEach((c) => ro.observe(c));
    return () => ro.disconnect();
  }, []);
  return (
    <div ref={box} className="ui-seg">
      {thumb.w > 0 && <span className="ui-seg-thumb" style={{ width: thumb.w, transform: `translateX(${thumb.x}px)` }} />}
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)} className={clsx(value === o.value && "is-on")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
