import clsx from "clsx";
import { AlertTriangle, CheckCircle2, Loader2, X } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import type { DocStatus } from "@/lib/types";
import { t } from "@/lib/i18n";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx("h-4 w-4 animate-spin", className)} />;
}

export function PageHeader({ eyebrow, title, subtitle, actions }: { eyebrow?: string; title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div>
        {eyebrow && <div className="eyebrow mb-2">{eyebrow}</div>}
        <h1 className="text-[34px] leading-tight md:text-[40px]">{title}</h1>
        {subtitle && <p className="mt-2 max-w-2xl text-[15px] font-light text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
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
    <div className={clsx("flex items-start gap-2 rounded-sm border px-3.5 py-2.5 text-sm", styles)}>
      {tone === "error" || tone === "warning" ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> : null}
      {tone === "success" ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /> : null}
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function EmptyState({ icon, title, text, action }: { icon: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center px-6 py-16 text-center">
      <div className="mb-4 grid h-14 w-14 place-items-center rounded-full bg-brand-50 text-brand">{icon}</div>
      <h3 className="text-2xl">{title}</h3>
      {text && <p className="mt-2 max-w-md text-sm font-light text-muted">{text}</p>}
      {action && <div className="mt-6">{action}</div>}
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
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/40 p-4 backdrop-blur-sm md:items-center" onMouseDown={onClose}>
      <div
        className={clsx("card w-full p-6 shadow-lift", wide ? "max-w-4xl" : "max-w-lg")}
        onMouseDown={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
      >
        <div className="mb-5 flex items-center justify-between gap-4">
          <h2 className="text-2xl">{title}</h2>
          <button className="btn-ghost -mr-2 p-2" onClick={onClose} aria-label={t("Fermer")}>
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function StatCard({ label, value, hint, icon }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="card p-5">
      <div className="flex items-center justify-between text-[13px] text-muted">
        <span>{label}</span>
        {icon && <span className="text-brand">{icon}</span>}
      </div>
      <div className="mt-2 font-title text-[34px] font-light leading-none text-ink">{value}</div>
      {hint && <div className="mt-2 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function Segmented<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[] }) {
  return (
    <div className="inline-flex rounded-sm border border-line bg-surface p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={clsx(
            "rounded-[7px] px-3 py-1.5 text-[13px] font-medium transition",
            value === o.value ? "bg-paper text-ink shadow-soft" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
