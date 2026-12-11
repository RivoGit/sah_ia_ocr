import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Download, ExternalLink, Search, Table2 } from "lucide-react";
import { api, download } from "@/lib/api";
import { fmtAmount, parseAmount } from "@/lib/format";
import type { Doc, Field, FieldValue, Issue, Row, Template } from "@/lib/types";
import { EmptyState, PageHeader, Segmented, Spinner, StatusBadge } from "@/components/ui";
import { plural, t } from "@/lib/i18n";

interface DataResponse {
  template: Template;
  items: { document: Doc; data: Record<string, FieldValue>; issues: Issue[] }[];
}
type GridRow = { _doc: Doc; _issues: number; _line?: number } & Record<string, unknown>;

const isNumeric = (t?: string) => t === "amount" || t === "number";
// Lignes par page (0 = toutes). Le choix est mémorisé dans le navigateur.
const PAGE_SIZES = [50, 100, 200, 500, 0];
const PAGE_SIZE_KEY = "sahia.data.pageSize";
const storedPageSize = () => {
  const raw = localStorage.getItem(PAGE_SIZE_KEY);
  const v = raw === null || raw === "" ? NaN : Number(raw); // Number(null) vaudrait 0 (= « Toutes »)
  return PAGE_SIZES.includes(v) ? v : 50;
};
// Numéros de page à afficher : 1 … 4 5 6 … 12
function pageWindow(current: number, count: number): (number | "…")[] {
  const keep = new Set([0, count - 1, current - 1, current, current + 1].filter((p) => p >= 0 && p < count));
  const out: (number | "…")[] = [];
  [...keep].sort((a, b) => a - b).forEach((p, i, arr) => {
    if (i && p - arr[i - 1] > 1) out.push("…");
    out.push(p);
  });
  return out;
}
// Tri « naturel » : 40100000 < 45000000 < F000002, sans tenir compte des majuscules ni des accents.
const naturalCompare = (a: unknown, b: unknown) =>
  String(a ?? "").localeCompare(String(b ?? ""), "fr", { numeric: true, sensitivity: "base" });

function EditableCell({ value, numeric, onSave }: { value: unknown; numeric: boolean; onSave?: (v: string) => void }) {
  const [v, setV] = useState(value == null ? "" : String(value));
  useEffect(() => setV(value == null ? "" : String(value)), [value]);
  if (!onSave) return <span className={clsx(numeric && "block text-right tabular-nums")}>{v || <span className="text-muted/60">—</span>}</span>;
  return (
    <input
      className={clsx(
        "w-full min-w-[90px] rounded-[6px] border border-transparent bg-transparent px-1.5 py-1 text-ink hover:border-line focus:border-brand focus:bg-paper focus:outline-none",
        numeric && "text-right tabular-nums",
      )}
      value={v}
      onChange={(e) => setV(e.target.value)}
      onBlur={() => v !== (value == null ? "" : String(value)) && onSave(v)}
      onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
    />
  );
}

export default function DataPage() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["data-templates"], queryFn: () => api<{ id: string; name: string; count: number }[]>("/data/templates") });
  const [templateId, setTemplateId] = useState("");
  const [statuses, setStatuses] = useState("review,validated");
  const [view, setView] = useState("main");
  const [sorting, setSorting] = useState<SortingState>([]);
  const [search, setSearch] = useState("");
  const [pageSize, setPageSize] = useState(storedPageSize);
  const [pageIndex, setPageIndex] = useState(0);

  useEffect(() => {
    if (!templateId && list.data?.length) setTemplateId(list.data[0].id);
  }, [list.data, templateId]);

  const data = useQuery({
    queryKey: ["data", templateId, statuses],
    queryFn: () => api<DataResponse>(`/data?template_id=${templateId}${statuses ? `&statuses=${statuses}` : ""}`),
    enabled: !!templateId,
  });

  // Valeurs stables d'un rendu à l'autre : des tableaux recréés à chaque rendu relançaient la grille
  // (TanStack Table) en boucle et figeaient la page, surtout sur les vues « tableau » (ex. Comptes).
  const fields = useMemo(() => data.data?.template.fields || [], [data.data]);
  const tableFields = useMemo(() => fields.filter((f) => f.type === "table"), [fields]);
  const scalarFields = useMemo(() => fields.filter((f) => f.type !== "table"), [fields]);
  const activeTable: Field | undefined = useMemo(() => tableFields.find((t) => t.key === view), [tableFields, view]);

  useEffect(() => setView("main"), [templateId]);
  // Un tri porte sur une colonne de la vue courante : on le remet à zéro quand les colonnes changent.
  useEffect(() => setSorting([]), [view, templateId]);
  // Retour à la première page quand le contenu affiché change (pas après l'enregistrement d'une cellule).
  useEffect(() => setPageIndex(0), [view, templateId, statuses, search, sorting, pageSize]);
  useEffect(() => localStorage.setItem(PAGE_SIZE_KEY, String(pageSize)), [pageSize]);

  const save = useMutation({
    mutationFn: ({ docId, payload }: { docId: string; payload: Record<string, unknown> }) =>
      api(`/documents/${docId}/extraction`, { method: "PUT", json: { data: payload } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data", templateId] }),
  });
  // Lus au moment de l'enregistrement, sans reconstruire les colonnes à chaque rendu.
  const latest = useRef({ items: data.data?.items || [], mutate: save.mutate });
  latest.current = { items: data.data?.items || [], mutate: save.mutate };

  const rows: GridRow[] = useMemo(() => {
    const items = data.data?.items || [];
    if (!activeTable) {
      return items.map((it) => ({
        _doc: it.document,
        _issues: it.issues.length,
        ...Object.fromEntries(scalarFields.map((f) => [f.key, it.data[f.key]?.value ?? null])),
      }));
    }
    return items.flatMap((it) =>
      ((it.data[activeTable.key]?.value as Row[]) || []).map((r, i) => ({ _doc: it.document, _issues: it.issues.length, _line: i, ...r })),
    );
  }, [data.data, activeTable, scalarFields]);

  const columns = useMemo<ColumnDef<GridRow>[]>(() => {
    const cols: ColumnDef<GridRow>[] = [
      {
        id: "_document",
        header: () => t("Document"),
        accessorFn: (r) => r._doc.filename,
        cell: ({ row }) => (
          <Link to={`/app/documents/${row.original._doc.id}`} className="flex max-w-[220px] items-center gap-1.5 truncate text-ink hover:text-brand">
            <span className="truncate">{row.original._doc.filename}</span>
            <ExternalLink className="h-3 w-3 shrink-0 opacity-50" />
          </Link>
        ),
      },
      {
        id: "_status",
        header: () => t("Statut"),
        accessorFn: (r) => r._doc.status_label,
        cell: ({ row }) => <StatusBadge status={row.original._doc.status} label={row.original._doc.status_label} />,
      },
    ];
    const defs = activeTable ? activeTable.columns || [] : scalarFields;
    for (const f of defs) {
      const numeric = isNumeric(f.type);
      cols.push({
        id: f.key,
        header: f.label,
        accessorFn: (r) => r[f.key],
        sortingFn: numeric
          ? (a, b, id) => (parseAmount(a.getValue(id)) ?? -Infinity) - (parseAmount(b.getValue(id)) ?? -Infinity)
          : (a, b, id) => naturalCompare(a.getValue(id), b.getValue(id)),
        cell: ({ row, getValue }) => {
          const r = row.original;
          const onSave = (v: string) => {
            const { items, mutate } = latest.current;
            if (!activeTable) return mutate({ docId: r._doc.id, payload: { [f.key]: { value: v } } });
            const item = items.find((it) => it.document.id === r._doc.id);
            if (!item) return;
            const lines = [...((item.data[activeTable.key]?.value as Row[]) || [])];
            lines[r._line!] = { ...lines[r._line!], [f.key]: v, _confidence: 1 };
            mutate({ docId: r._doc.id, payload: { [activeTable.key]: { value: lines } } });
          };
          return <EditableCell value={getValue()} numeric={numeric} onSave={onSave} />;
        },
        meta: { numeric },
      });
    }
    return cols;
  }, [activeTable, scalarFields]);

  const table = useReactTable({
    data: rows,
    columns,
    // tri limité aux colonnes de la vue affichée (évite un tri orphelin juste après un changement de vue)
    state: {
      sorting: sorting.filter((x) => columns.some((c) => c.id === x.id)),
      globalFilter: search,
      pagination: { pageIndex, pageSize: pageSize || Math.max(rows.length, 1) },
    },
    onSortingChange: setSorting,
    onPaginationChange: (u) => setPageIndex((typeof u === "function" ? u({ pageIndex, pageSize: pageSize || Math.max(rows.length, 1) }) : u).pageIndex),
    onGlobalFilterChange: setSearch,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    autoResetAll: false,
  });

  const visible = table.getRowModel().rows; // lignes de la page courante
  const filtered = table.getPrePaginationRowModel().rows; // toutes les lignes filtrées et triées
  const pageCount = table.getPageCount();
  const safeIndex = Math.min(pageIndex, Math.max(pageCount - 1, 0));
  useEffect(() => {
    if (pageIndex !== safeIndex) setPageIndex(safeIndex); // ex. après un filtre qui réduit le nombre de pages
  }, [pageIndex, safeIndex]);
  const firstShown = filtered.length ? safeIndex * (pageSize || filtered.length) + 1 : 0;
  const lastShown = firstShown ? firstShown + visible.length - 1 : 0;
  // Totaux sur toutes les lignes filtrées, toutes pages confondues.
  const totals = Object.fromEntries(
    columns
      .filter((c) => (c.meta as { numeric?: boolean } | undefined)?.numeric)
      .map((c) => [c.id!, filtered.reduce((s, r) => s + (parseAmount(r.getValue(c.id!)) || 0), 0)]),
  );

  const exportFile = (format: string) =>
    download(`/exports?template_id=${templateId}&format=${format}${statuses ? `&statuses=${statuses}` : ""}`);

  if (list.isLoading)
    return (
      <div className="grid h-64 place-items-center text-muted">
        <Spinner className="h-6 w-6" />
      </div>
    );

  if (!list.data?.length)
    return (
      <div>
        <PageHeader eyebrow={t("Données")} title={t("Vos données extraites")} />
        <EmptyState
          icon={<Table2 className="h-6 w-6" />}
          title={t("Pas encore de données")}
          text={t("Dès qu'un document est traité, ses données apparaissent ici, regroupées par modèle.")}
          action={<Link to="/app/documents" className="btn-primary">{t("Importer un document")}</Link>}
        />
      </div>
    );

  return (
    <div>
      <PageHeader
        eyebrow={t("Données")}
        title={t("Vos données extraites")}
        subtitle={t("Triez, filtrez et corrigez directement dans la grille. Les totaux portent sur toutes les lignes filtrées, toutes pages confondues.")}
        actions={
          <>
            <button className="btn-secondary" onClick={() => exportFile("csv")}><Download className="h-4 w-4" /> CSV</button>
            <button className="btn-secondary" onClick={() => exportFile("json")}><Download className="h-4 w-4" /> JSON</button>
            <button className="btn-primary" onClick={() => exportFile("xlsx")}><Download className="h-4 w-4" /> Excel</button>
          </>
        }
      />

      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <select className="input w-auto min-w-[220px]" value={templateId} onChange={(e) => setTemplateId(e.target.value)}>
            {list.data.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.count})
              </option>
            ))}
          </select>
          {tableFields.length > 0 && (
            <Segmented
              value={view}
              onChange={setView}
              options={[{ value: "main", label: t("Documents") }, ...tableFields.map((tf) => ({ value: tf.key, label: tf.label }))]}
            />
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input className="input w-56 pl-9" placeholder={t("Filtrer…")} value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <Segmented
            value={statuses}
            onChange={setStatuses}
            options={[
              { value: "review,validated", label: t("Tous") },
              { value: "validated", label: t("Validés") },
              { value: "review", label: t("À vérifier") },
            ]}
          />
        </div>
      </div>

      {data.isLoading ? (
        <div className="grid h-40 place-items-center text-muted">
          <Spinner className="h-6 w-6" />
        </div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full text-[13.5px]">
            <thead className="sticky top-0 bg-surface">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((h) => {
                    const numeric = (h.column.columnDef.meta as { numeric?: boolean } | undefined)?.numeric;
                    const sorted = h.column.getIsSorted();
                    return (
                      <th
                        key={h.id}
                        onClick={h.column.getToggleSortingHandler()}
                        className={clsx(
                          "cursor-pointer select-none whitespace-nowrap border-b border-line px-3 py-2.5 text-left text-xs font-medium uppercase tracking-wider text-muted hover:text-ink",
                          numeric && "text-right",
                        )}
                      >
                        <span className="inline-flex items-center gap-1">
                          {flexRender(h.column.columnDef.header, h.getContext())}
                          {sorted === "asc" && <ArrowUp className="h-3 w-3" />}
                          {sorted === "desc" && <ArrowDown className="h-3 w-3" />}
                        </span>
                      </th>
                    );
                  })}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-line">
              {visible.map((r) => (
                <tr key={r.id} className="hover:bg-surface/50">
                  {r.getVisibleCells().map((c) => (
                    <td key={c.id} className="px-2 py-1.5">
                      {flexRender(c.column.columnDef.cell, c.getContext())}
                    </td>
                  ))}
                </tr>
              ))}
              {visible.length === 0 && (
                <tr>
                  <td colSpan={columns.length} className="px-4 py-10 text-center text-muted">
                    {t("Aucune ligne ne correspond.")}
                  </td>
                </tr>
              )}
            </tbody>
            {Object.keys(totals).length > 0 && visible.length > 0 && (
              <tfoot className="border-t-2 border-line bg-surface/70">
                <tr>
                  {columns.map((c, i) => (
                    <td key={c.id} className={clsx("px-3 py-2.5 text-[13px]", c.id! in totals && "text-right font-medium tabular-nums text-ink")}>
                      {i === 0 ? <span className="text-muted">{plural(filtered.length, "Total · {n} ligne", "Total · {n} lignes")}</span> : c.id! in totals ? fmtAmount(totals[c.id!]) : ""}
                    </td>
                  ))}
                </tr>
              </tfoot>
            )}
          </table>
          {rows.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-[13px] text-muted">
              <label className="inline-flex items-center gap-2">
                {t("Lignes par page")}
                <select
                  className="input h-8 w-auto py-0 pl-2 pr-7 text-[13px]"
                  value={pageSize}
                  onChange={(e) => setPageSize(Number(e.target.value))}
                  aria-label={t("Lignes par page")}
                >
                  {PAGE_SIZES.map((n) => (
                    <option key={n} value={n}>{n || t("Toutes")}</option>
                  ))}
                </select>
              </label>
              <span className="tabular-nums">
                {plural(filtered.length, "{from}–{to} sur {n} ligne", "{from}–{to} sur {n} lignes", { from: firstShown, to: lastShown })}
              </span>
              {pageCount > 1 && (
                <nav className="inline-flex items-center gap-1" aria-label={t("Pagination")}>
                  <PageBtn label={t("Première page")} disabled={safeIndex === 0} onClick={() => setPageIndex(0)}><ChevronsLeft className="h-4 w-4" /></PageBtn>
                  <PageBtn label={t("Page précédente")} disabled={safeIndex === 0} onClick={() => setPageIndex(safeIndex - 1)}><ChevronLeft className="h-4 w-4" /></PageBtn>
                  {pageWindow(safeIndex, pageCount).map((p, k) =>
                    p === "…" ? (
                      <span key={`e${k}`} className="px-1">…</span>
                    ) : (
                      <PageBtn key={p} label={t("Page {n}", { n: p + 1 })} active={p === safeIndex} onClick={() => setPageIndex(p)}>{p + 1}</PageBtn>
                    ),
                  )}
                  <PageBtn label={t("Page suivante")} disabled={safeIndex >= pageCount - 1} onClick={() => setPageIndex(safeIndex + 1)}><ChevronRight className="h-4 w-4" /></PageBtn>
                  <PageBtn label={t("Dernière page")} disabled={safeIndex >= pageCount - 1} onClick={() => setPageIndex(pageCount - 1)}><ChevronsRight className="h-4 w-4" /></PageBtn>
                </nav>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function PageBtn({ children, label, onClick, disabled, active }: { children: React.ReactNode; label: string; onClick: () => void; disabled?: boolean; active?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-current={active ? "page" : undefined}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className={clsx(
        "grid h-8 min-w-8 place-items-center rounded-[7px] px-2 text-[13px] tabular-nums transition",
        active ? "bg-brand font-medium text-white" : "text-ink hover:bg-surface",
        disabled && "pointer-events-none opacity-35",
      )}
    >
      {children}
    </button>
  );
}
