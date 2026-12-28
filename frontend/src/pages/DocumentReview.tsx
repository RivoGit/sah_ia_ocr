import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, Download, LocateFixed, Plus, RefreshCw, Save, Trash2, Undo2, ZoomIn, ZoomOut } from "lucide-react";
import { api, blobUrl, download } from "@/lib/api";
import { fmtAmount, fmtDate, parseAmount } from "@/lib/format";
import type { Doc, Extraction, Field, FieldValue, Issue, Row, Template } from "@/lib/types";
import { AutoCell } from "@/components/AutoCell";
import { Alert, ConfidenceDot, Loading, Modal, Segmented, Spinner, StatusBadge } from "@/components/ui";
import { plural, t } from "@/lib/i18n";

interface DocResponse {
  document: Doc;
  template: Template | null;
  extraction: Extraction | null;
}
interface Hit {
  page: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

function Viewer({ doc, hits, page, setPage }: { doc: Doc; hits: Hit[]; page: number; setPage: (n: number) => void }) {
  const [zoom, setZoom] = useState(1); // 1 = page entière visible
  const [box, setBox] = useState({ w: 0, h: 0 });
  const [ratio, setRatio] = useState(0.707); // largeur / hauteur de la page (A4 portrait par défaut)
  const areaRef = useRef<HTMLDivElement>(null);
  const { data: url, isLoading } = useQuery({
    queryKey: ["page", doc.id, page],
    queryFn: () => blobUrl(`/documents/${doc.id}/pages/${page}`),
    staleTime: Infinity,
  });
  useEffect(() => {
    const el = areaRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setBox({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const pageHits = hits.filter((h) => h.page === page);
  const pages = Math.max(doc.page_count, 1);
  const fitWidth = box.w && box.h ? Math.min(box.w, box.h * ratio) : 0;
  const width = fitWidth * zoom;

  return (
    <div className="card flex h-full flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-line px-3 py-2">
        <div className="flex items-center gap-1">
          <button className="btn-ghost p-1.5" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label={t("Page précédente")}>
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-sm tabular-nums text-muted">
            {t("Page {n} / {total}", { n: page + 1, total: pages })}
          </span>
          <button className="btn-ghost p-1.5" disabled={page >= pages - 1} onClick={() => setPage(page + 1)} aria-label={t("Page suivante")}>
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
        <div className="flex items-center gap-1">
          <button className="btn-ghost p-1.5" onClick={() => setZoom(Math.max(0.5, +(zoom - 0.25).toFixed(2)))} aria-label={t("Dézoomer")}>
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            className={clsx("btn-ghost px-2 py-1 text-xs", zoom === 1 ? "text-brand" : "text-muted")}
            onClick={() => setZoom(1)}
            title={t("Afficher la page entière")}
          >
            {zoom === 1 ? t("Page entière") : `${Math.round(zoom * 100)} %`}
          </button>
          <button className="btn-ghost p-1.5" onClick={() => setZoom(Math.min(4, +(zoom + 0.25).toFixed(2)))} aria-label={t("Zoomer")}>
            <ZoomIn className="h-4 w-4" />
          </button>
          <button className="btn-ghost p-1.5" title={t("Télécharger l'original")} onClick={() => download(`/documents/${doc.id}/file`)}>
            <Download className="h-4 w-4" />
          </button>
        </div>
      </div>
      <div className="flex-1 overflow-auto bg-surface p-3">
        <div ref={areaRef} className={clsx("h-full w-full", zoom === 1 && "flex items-center justify-center")}>
          {isLoading || !url ? (
            <div className="ui-skel mx-auto h-full !rounded" style={{ width: fitWidth || "60%" }} aria-busy="true" aria-label={t("Chargement")} />
          ) : (
            <div className="relative mx-auto shadow-card" style={{ width: width || "100%" }}>
              <img
                src={url}
                alt={t("Page {n}", { n: page + 1 })}
                className="block w-full bg-white"
                onLoad={(e) => {
                  const img = e.currentTarget;
                  if (img.naturalWidth && img.naturalHeight) setRatio(img.naturalWidth / img.naturalHeight);
                }}
              />
              {pageHits.map((h, i) => (
                <div
                  key={i}
                  className="ui-hit absolute"
                  style={{ left: `${h.x * 100}%`, top: `${h.y * 100}%`, width: `${h.w * 100}%`, height: `${h.h * 100}%` }}
                />
              ))}
              {(doc.status === "queued" || doc.status === "processing") && <div className="ui-scan" />}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function issuesFor(issues: Issue[], key: string, row?: number) {
  return issues.filter((i) => i.field === key && (row === undefined ? i.row === undefined : i.row === row));
}

const isNumeric = (c: { type?: string }) => c.type === "amount" || c.type === "number";

function TableEditor({
  field,
  value,
  issues,
  onChange,
  onLocate,
  page,
}: {
  field: Field;
  value: Row[];
  issues: Issue[];
  onChange: (rows: Row[]) => void;
  onLocate: (q: string) => void;
  page: number | null; // null = toutes les pages
}) {
  const cols = field.columns || [];
  // lignes sans rattachement de page : affichées sur toutes les pages
  const onPage = (r: Row) => page === null || !Array.isArray(r._pages) || r._pages.length === 0 || r._pages.includes(page);
  const visible = value.map((r, i) => ({ r, i })).filter(({ r }) => onPage(r));
  // Fin d'un compte général : sa ligne « Totaux compte : CODE » est sur la page affichée
  // (les totaux de comptes auxiliaires ne sont pas signalés).
  const isEnd = (r: Row) => page !== null && typeof r._end_page === "number" && r._end_page === page;
  const endCount = visible.filter(({ r }) => isEnd(r)).length;
  const totals = cols.map((c) =>
    c.type === "amount" || c.type === "number" ? visible.reduce((s, { r }) => s + (parseAmount(r[c.key] as string | number | null) || 0), 0) : null,
  );
  return (
    <div className="overflow-x-auto rounded-sm border border-line">
      <table className="w-full text-[13px]">
        <thead className="bg-surface">
          <tr>
            <th className="w-8 px-2 py-2" />
            {cols.map((c) => (
              <th key={c.key} className={clsx("px-2 py-2 font-medium text-muted", isNumeric(c) ? "text-right" : "text-left")}>
                {c.label}
              </th>
            ))}
            <th className="w-8" />
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {visible.length === 0 && (
            <tr>
              <td colSpan={cols.length + 2} className="px-3 py-6 text-center text-muted">
                {t("Aucune ligne extraite sur cette page.")}
              </td>
            </tr>
          )}
          {visible.map(({ r, i }) => {
            const rowIssues = issuesFor(issues, field.key, i);
            const end = isEnd(r);
            const spanText = end ? t("Fin du compte : sa ligne « Totaux compte » est sur cette page") : "";
            return (
              <tr
                key={i}
                title={spanText || undefined}
                className={clsx(
                  end && "bg-brand/[0.09] font-medium shadow-[inset_3px_0_0_rgb(var(--brand))]",
                  !end && rowIssues.length && "bg-star/5",
                )}
              >
                <td className="px-2 pt-2 text-center align-top" title={[spanText, ...rowIssues.map((x) => x.message)].filter(Boolean).join("\n")}>
                  <ConfidenceDot value={Number(r._confidence ?? 1)} />
                </td>
                {cols.map((c) => (
                  <td key={c.key} className="p-0.5 align-top">
                    <AutoCell
                      label={`${c.label} ${i + 1}`}
                      nowrap={isNumeric(c) || c.type === "date"}
                      numeric={isNumeric(c)}
                      value={r[c.key] == null ? "" : String(r[c.key])}
                      title={Array.isArray(r._pages) && r._pages.length > 1 ? t("Pages {list}", { list: r._pages.map((p) => p + 1).join(", ") }) : undefined}
                      onChange={(v) => onChange(value.map((row, j) => (j === i ? { ...row, [c.key]: v, _confidence: 1 } : row)))}
                      onLocate={onLocate}
                    />
                  </td>
                ))}
                <td className="px-1 pt-0.5 align-top">
                  <button className="p-1 text-muted hover:text-flare" title={t("Supprimer la ligne")} onClick={() => onChange(value.filter((_, j) => j !== i))}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot className="border-t border-line bg-surface/60">
          <tr>
            <td className="px-2 py-2">
              <button
                className="text-brand hover:text-brand-700"
                title={t("Ajouter une ligne")}
                onClick={() =>
                  onChange([...value, Object.fromEntries([...cols.map((c) => [c.key, null]), ["_confidence", 1], ...(page !== null ? [["_pages", [page]]] : [])]) as Row])
                }
              >
                <Plus className="h-4 w-4" />
              </button>
            </td>
            {totals.map((tot, i) => (
              <td key={i} className={clsx("px-2 py-2 text-xs", tot !== null && "text-right font-medium tabular-nums text-ink")}>
                {i === 0 && tot === null ? (
                  <span className="text-muted">
                    {plural(visible.length, "{n} ligne", "{n} lignes")}
                    {page !== null && ` · ${t("page {n}", { n: page + 1 })}`}
                  </span>
                ) : tot !== null ? (
                  fmtAmount(tot)
                ) : (
                  ""
                )}
              </td>
            ))}
            <td />
          </tr>
        </tfoot>
      </table>
      {endCount > 0 && (
        <div className="flex flex-wrap gap-x-5 gap-y-1 border-t border-line px-3 py-2 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-[3px] bg-brand/15 shadow-[inset_3px_0_0_rgb(var(--brand))]" />
            {t("Fin de compte (« Totaux compte ») sur cette page : {n}", { n: endCount })}
          </span>
        </div>
      )}
    </div>
  );
}

export default function DocumentReview() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["document", id],
    queryFn: () => api<DocResponse>(`/documents/${id}`),
    refetchInterval: (q) => (["queued", "processing"].includes(q.state.data?.document.status || "") ? 2500 : false),
  });
  const templates = useQuery({ queryKey: ["templates"], queryFn: () => api<Template[]>("/templates") });
  const [draft, setDraft] = useState<Record<string, FieldValue>>({});
  const [issues, setIssues] = useState<Issue[]>([]);
  const [dirty, setDirty] = useState(false);
  const [page, setPage] = useState(0);
  const [byPage, setByPage] = useState(true); // tableau limité à la page affichée
  const [hits, setHits] = useState<Hit[]>([]);
  const [reprocessOpen, setReprocessOpen] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (data?.extraction && !dirty) {
      setDraft(data.extraction.data);
      setIssues(data.extraction.issues);
    }
  }, [data, dirty]);

  const save = useMutation({
    mutationFn: () => api<{ data: Record<string, FieldValue>; issues: Issue[] }>(`/documents/${id}/extraction`, { method: "PUT", json: { data: draft } }),
    onSuccess: (r) => {
      setDraft(r.data);
      setIssues(r.issues);
      setDirty(false);
      setNotice(t("Modifications enregistrées."));
      qc.invalidateQueries({ queryKey: ["document", id] });
    },
  });
  const validate = useMutation({
    mutationFn: async () => {
      if (dirty) await save.mutateAsync();
      return api(`/documents/${id}/validate`, { method: "POST" });
    },
    onSuccess: () => {
      setNotice(t("Document validé : ses données sont prêtes à l'export."));
      qc.invalidateQueries({ queryKey: ["document", id] });
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });
  const unvalidate = useMutation({
    mutationFn: () => api(`/documents/${id}/unvalidate`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["document", id] }),
  });

  const locate = async (q: string) => {
    if (!q || q.length < 2) return;
    const find = (text: string) => api<{ hits: Hit[] }>(`/documents/${id}/locate?q=${encodeURIComponent(text)}`);
    let r = await find(q);
    // valeur réunie depuis plusieurs lignes du document (adresse) : on cherche sa première partie
    const part = q.split(/,\s|\n/)[0].trim();
    if (!r.hits.length && part.length >= 3 && part !== q) r = await find(part);
    setHits(r.hits);
    if (r.hits.length) setPage(r.hits[0].page);
  };

  const fields = data?.template?.fields || [];
  const scalars = useMemo(() => fields.filter((f) => f.type !== "table"), [fields]);
  const tables = useMemo(() => fields.filter((f) => f.type === "table"), [fields]);
  // tableau large : plus de place que l'aperçu
  const wide = tables.some((f) => (f.columns || []).length > 4);

  if (isLoading)
    return (
      <Loading page />
    );
  if (error || !data) return <Alert tone="error">{(error as Error)?.message || t("Document introuvable")}</Alert>;

  const doc = data.document;
  const setField = (key: string, value: FieldValue["value"]) => {
    setDraft((d) => ({ ...d, [key]: { ...(d[key] || { confidence: 1 }), value, confidence: 1, corrected: true } }));
    setDirty(true);
    setNotice("");
  };
  const errors = issues.filter((i) => i.level === "error");
  const warnings = issues.filter((i) => i.level === "warning");

  return (
    <div className="flex flex-col">
      <div className="mb-5 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <Link to="/app/documents" className="mb-2 inline-flex items-center gap-1 text-sm text-muted hover:text-brand">
            <ArrowLeft className="h-3.5 w-3.5" /> {t("Documents")}
          </Link>
          <h1 className="truncate text-[32px] leading-tight tracking-[-.02em] md:text-[42px]" title={doc.filename}>{doc.filename}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-[14.5px] text-muted">
            <StatusBadge status={doc.status} label={doc.status_label} />
            <span>{data.template?.name || t("Modèle en cours de détection")}</span>
            <span>· {plural(doc.page_count, "{n} page", "{n} pages")}</span>
            <span>· {plural(doc.credits_charged, "{n} crédit", "{n} crédits")}</span>
            {doc.processed_at && <span>· {t("traité le {date}", { date: fmtDate(doc.processed_at, true) })}</span>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={() => setReprocessOpen(true)} disabled={doc.status === "processing" || doc.status === "queued"}>
            <RefreshCw className="h-4 w-4" /> {t("Retraiter")}
          </button>
          <button className="btn-secondary" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
            {save.isPending ? <Spinner /> : <Save className="h-4 w-4" />} {t("Enregistrer")}
          </button>
          {doc.status === "validated" ? (
            <button className="btn-secondary" onClick={() => unvalidate.mutate()}>
              <Undo2 className="h-4 w-4" /> {t("Rouvrir")}
            </button>
          ) : (
            <button className="btn-primary" disabled={!data.extraction || validate.isPending} onClick={() => validate.mutate()}>
              {validate.isPending ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />} {t("Valider")}
            </button>
          )}
        </div>
      </div>

      {(doc.status === "queued" || doc.status === "processing") && (
        <Alert>
          <span className="inline-flex items-center gap-2">
            <Spinner /> {t("Extraction en cours… la page se met à jour automatiquement.")}
          </span>
        </Alert>
      )}
      {doc.status === "failed" && <Alert tone="error">{t("Échec du traitement : {error}. Aucun crédit n'a été débité.", { error: doc.error })}</Alert>}
      {notice && <div className="mb-3"><Alert tone="success">{notice}</Alert></div>}
      {(save.error || validate.error) && <div className="mb-3"><Alert tone="error">{((save.error || validate.error) as Error).message}</Alert></div>}

      <div className={clsx("grid gap-5", wide ? "xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]" : "xl:grid-cols-2")}>
        <div className="h-[80vh] xl:sticky xl:top-3 xl:h-[calc(100vh-11rem)] xl:min-h-[520px]">
          <Viewer doc={doc} hits={hits} page={page} setPage={setPage} />
        </div>

        <div className="min-w-0 space-y-5">
          {issues.length > 0 && (
            <div className="card border-star/40 bg-star/5 p-5">
              <div className="mb-2 flex items-center gap-2 text-sm font-medium text-warn">
                <AlertTriangle className="h-4 w-4" /> {plural(issues.length, "{n} point à vérifier", "{n} points à vérifier")}
              </div>
              <ul className="max-h-40 space-y-1 overflow-y-auto text-[13px]">
                {[...errors, ...warnings].map((i, n) => (
                  <li key={n} className={i.level === "error" ? "text-flare" : "text-ink-soft"}>
                    • {i.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {data.extraction && scalars.length > 0 && (
            <div className="card p-5 md:p-6">
              <h2 className="mb-5 text-[24px]">{t("Informations")}</h2>
              <div className="grid gap-x-4 gap-y-3.5 sm:grid-cols-2">
                {scalars.map((f) => {
                  const v = draft[f.key] || { value: null, confidence: 0 };
                  const fieldIssues = issuesFor(issues, f.key);
                  const strVal = v.value == null ? "" : String(v.value);
                  const long = f.key.includes("adresse") || f.key.includes("resume") || f.key.includes("clauses");
                  return (
                    <div key={f.key} className={clsx(long && "sm:col-span-2")}>
                      <label className="label flex items-center gap-1.5">
                        <ConfidenceDot value={v.confidence} corrected={v.corrected} />
                        {f.label}
                        {f.required && <span className="text-flare">*</span>}
                      </label>
                      <div className="relative">
                        {long ? (
                          <textarea className={clsx("input min-h-[64px] pr-9", fieldIssues.length && "border-star")} value={strVal} onChange={(e) => setField(f.key, e.target.value)} />
                        ) : (
                          <input className={clsx("input pr-9", fieldIssues.length && "border-star")} value={strVal} onChange={(e) => setField(f.key, e.target.value)} />
                        )}
                        <button className="absolute right-2 top-2 p-0.5 text-muted hover:text-brand" title={t("Retrouver dans le document")} onClick={() => locate(strVal)}>
                          <LocateFixed className="h-4 w-4" />
                        </button>
                      </div>
                      {fieldIssues.map((i, n) => (
                        <div key={n} className={clsx("mt-1 text-xs", i.level === "error" ? "text-flare" : "text-warn")}>
                          {i.message}
                        </div>
                      ))}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {data.extraction &&
            tables.map((f) => (
              <div key={f.key} className="card p-5 md:p-6">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-[24px]">{f.label}</h2>
                    <span className="text-xs text-muted">{t("Double-clic sur une cellule pour la retrouver dans le document")}</span>
                  </div>
                  <Segmented
                    value={byPage ? "page" : "all"}
                    onChange={(v) => setByPage(v === "page")}
                    options={[
                      { value: "page", label: t("Page {n}", { n: page + 1 }) },
                      { value: "all", label: t("Toutes ({n})", { n: ((draft[f.key]?.value as Row[]) || []).length }) },
                    ]}
                  />
                </div>
                <TableEditor
                  field={f}
                  value={(draft[f.key]?.value as Row[]) || []}
                  issues={issues}
                  onLocate={locate}
                  page={byPage ? page : null}
                  onChange={(rows) => setField(f.key, rows)}
                />
              </div>
            ))}
        </div>
      </div>

      <ReprocessModal
        open={reprocessOpen}
        onClose={() => setReprocessOpen(false)}
        doc={doc}
        templates={templates.data || []}
        onDone={() => {
          setDirty(false);
          qc.invalidateQueries({ queryKey: ["document", id] });
          qc.invalidateQueries({ queryKey: ["me"] });
        }}
      />
    </div>
  );
}

function ReprocessModal({ open, onClose, doc, templates, onDone }: { open: boolean; onClose: () => void; doc: Doc; templates: Template[]; onDone: () => void }) {
  const [templateId, setTemplateId] = useState(doc.auto_template ? "auto" : doc.template_id || "auto");
  const [mode, setMode] = useState(doc.mode);
  const m = useMutation({
    mutationFn: () => api(`/documents/${doc.id}/reprocess`, { method: "POST", json: { template_id: templateId, mode } }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  return (
    <Modal open={open} onClose={onClose} title={t("Retraiter le document")}>
      <p className="mb-4 text-sm font-light text-muted">
        {t("Relance l'extraction avec un autre modèle ou une autre qualité. Les corrections manuelles seront remplacées. Le traitement consomme de nouveaux crédits.")}
      </p>
      <div className="space-y-4">
        <div>
          <label className="label">{t("Modèle")}</label>
          <select className="input" value={templateId} onChange={(e) => setTemplateId(e.target.value)}>
            <option value="auto">✨ {t("Détection automatique")}</option>
            {templates.map((tpl) => (
              <option key={tpl.id} value={tpl.id}>
                {tpl.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label">{t("Qualité")}</label>
          <select className="input" value={mode} onChange={(e) => setMode(e.target.value as Doc["mode"])}>
            <option value="fast">{t("Rapide")}</option>
            <option value="accurate">{t("Précis (×2 crédits, plan Pro)")}</option>
          </select>
        </div>
        {m.error && <Alert tone="error">{(m.error as Error).message}</Alert>}
        <div className="flex justify-end gap-2">
          <button className="btn-ghost" onClick={onClose}>{t("Annuler")}</button>
          <button className="btn-primary" disabled={m.isPending} onClick={() => m.mutate()}>
            {m.isPending && <Spinner />} {t("Relancer")}
          </button>
        </div>
      </div>
    </Modal>
  );
}
