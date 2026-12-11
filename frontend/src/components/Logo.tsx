import clsx from "clsx";

/**
 * Identité visuelle : logo officiel Sahaza Group (sahaza-group.com) + nom du produit SAH-IA OCR.
 * Fichiers dans public/brand : logo complet (clair / sombre) et symbole des trois hexagones.
 */
export function LogoMark({ size = 30, className }: { size?: number; className?: string }) {
  return <img src="/brand/logo-mark.svg" width={size} height={size} alt="Sahaza Group" className={clsx("shrink-0", className)} />;
}

function SahazaLogo({ className }: { className?: string }) {
  return (
    <>
      <img src="/brand/logo-sahaza.svg" alt="Sahaza Group" className={clsx("block w-auto dark:hidden", className)} />
      <img src="/brand/logo-sahaza-dark.svg" alt="Sahaza Group" className={clsx("hidden w-auto dark:block", className)} />
    </>
  );
}

function ProductName({ className }: { className?: string }) {
  return (
    <span className={clsx("font-title font-light tracking-tight text-ink", className)}>
      SAH<span className="text-brand">-IA</span> OCR
    </span>
  );
}

export function Logo({ className, compact = false }: { className?: string; compact?: boolean }) {
  if (compact)
    return (
      <span className={clsx("inline-flex items-center gap-2.5", className)}>
        <LogoMark size={28} />
        <ProductName className="text-[19px]" />
      </span>
    );
  return (
    <span className={clsx("inline-flex flex-col gap-1.5", className)}>
      <SahazaLogo className="h-[21px]" />
      <span className="flex items-center gap-2 pl-[1px]">
        <span className="h-px w-4 bg-brand/60" />
        <ProductName className="text-[17px] leading-none" />
      </span>
    </span>
  );
}
