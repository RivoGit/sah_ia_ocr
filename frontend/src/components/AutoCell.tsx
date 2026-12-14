import clsx from "clsx";

/**
 * Cellule de tableau modifiable dont la taille suit le contenu : un texte invisible donne sa largeur et sa hauteur
 * à la case (les colonnes s'ajustent, les textes longs passent à la ligne), le champ de saisie le recouvre.
 */
export function AutoCell({ value, numeric, nowrap, title, label, onChange, onBlur, onEnter, onLocate }: {
  value: string;
  numeric: boolean;
  nowrap: boolean; // montants et dates : jamais coupés
  title?: string;
  label: string;
  onChange: (v: string) => void;
  onBlur?: () => void;
  onEnter?: (el: HTMLTextAreaElement) => void;
  onLocate?: (q: string) => void;
}) {
  const box = clsx(
    "rounded-[6px] border border-transparent px-1.5 py-1 leading-snug",
    // texte long : repli sur plusieurs lignes, avec une largeur minimale lisible
    nowrap || value.length <= 14 ? "whitespace-nowrap" : "min-w-[104px] whitespace-pre-wrap [overflow-wrap:anywhere]",
    numeric && "text-right tabular-nums",
  );
  return (
    <div className="relative">
      <div aria-hidden className={clsx(box, "invisible")}>{value || "\u00a0"}</div>
      <textarea
        rows={1}
        aria-label={label}
        className={clsx(
          box,
          "absolute inset-0 block h-full w-full resize-none overflow-hidden bg-transparent text-ink hover:border-line focus:border-brand focus:bg-paper focus:outline-none",
        )}
        value={value}
        title={title}
        onChange={(e) => onChange(e.target.value.replace(/[\r\n]+/g, " "))}
        onBlur={onBlur}
        onKeyDown={(e) => {
          if (e.key !== "Enter") return;
          e.preventDefault();
          onEnter?.(e.currentTarget);
        }}
        onDoubleClick={() => onLocate?.(value)}
      />
    </div>
  );
}
