import clsx from "clsx";
import { useMemo, useRef, useState, type DragEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, RefreshCw, Search, Trash2, UploadCloud, Wand2 } from "lucide-react";
import { api, raw } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, fmtSize } from "@/lib/format";
import type { Doc, Template } from "@/lib/types";
import { Alert, EmptyState, PageHeader, Segmented, Spinner, StatusBadge } from "@/components/ui";
import { plural, t, tk } from "@/lib/i18n";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.webp";
const FILTERS = [
  { value: "", label: tk("Tous") },
  { value: "review", label: tk("À vérifier") },
  { value: "validated", label: tk("Validés") },
  { value: "queued,processing", label: tk("En cours") },
  { value: "failed,insufficient_credits", label: tk("En erreur") },
];

function Uploader({ templates }: { templates: Template[] }) {
  const qc = useQueryClient();
  const { me } = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [templateId, setTemplateId] = useState("auto");
  const [mode, setMode] = useState<"fast" | "accurate">("fast");
  const [drag, setDrag] = useState(false);
  const [result, setResult] = useState<{ ok: number; rejected: { filename: string; reason: string }[]; insufficient: number } | null>(null);
  const [error, setError] = useState("");
  const accurateAllowed = !!me?.plan.features?.accurate_mode;
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ openai: boolean }>("/health"), staleTime: 60_000 });

  const upload = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      fd.append("template_id", templateId);
      fd.append("mode", mode);
      const r = await raw("/documents", { method: "POST", body: fd });
      return (await r.json()) as { documents: Doc[]; rejected: { filename: string; reason: string }[] };
    },
    onSuccess: (r) => {
      setResult({
        ok: r.documents.filter((d) => d.status === "queued").length,
        insufficient: r.documents.filter((d) => d.status === "insufficient_credits").length,
        rejected: r.rejected,
      });
      setFiles([]);
      setError("");
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (e) => setError((e as Error).message),
  });

  // Copy the FileList before any state update: React may run the updater later, when the
  // DataTransfer or the cleared <input> no longer holds the files.
  const addFiles = (list: FileList | null) => {
    const picked = Array.from(list ?? []);
    if (picked.length) setFiles((prev) => [...prev, ...picked]);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    addFiles(e.dataTransfer.files);
  };

  return (
    <div className="card p-6">
      {health.data && !health.data.openai && (
        <div className="mb-4">
          <Alert tone="warning">
            {t("Extraction indisponible : la clé OpenAI n'est pas encore configurée (OPENAI_API_KEY dans backend/.env). Les documents importés échoueront sans débit de crédits.")}
          </Alert>
        </div>
      )}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
        onClick={() => input.current?.click()}
        className={clsx(
          "flex cursor-pointer flex-col items-center rounded border-2 border-dashed px-6 py-10 text-center transition",
          drag ? "border-brand bg-brand-50" : "border-line hover:border-brand-300 hover:bg-surface/60",
        )}
      >
        <div className="mb-3 grid h-12 w-12 place-items-center rounded-full bg-brand-50 text-brand">
          <UploadCloud className="h-6 w-6" strokeWidth={1.6} />
        </div>
        <div className="font-title text-xl text-ink">{t("Déposez vos documents ici")}</div>
        <div className="mt-1 text-sm font-light text-muted">{t("PDF, JPG, PNG, TIFF, WEBP · plusieurs fichiers possibles · 40 Mo max")}</div>
        <input
          ref={input}
          type="file"
          multiple
          accept={ACCEPT}
          className="hidden"
          // the input sits inside the clickable drop zone: keep its click from bubbling back to it
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = ""; // allows picking the same file again
          }}
        />
      </div>

      {files.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {files.map((f, i) => (
            <span key={i} className="badge border border-line bg-surface py-1 text-ink-soft">
              <FileText className="h-3.5 w-3.5 text-brand" /> {f.name} <span className="text-muted">· {fmtSize(f.size)}</span>
              <button className="ml-1 text-muted hover:text-flare" onClick={() => setFiles(files.filter((_, j) => j !== i))} aria-label={t("Retirer")}>
                ×
              </button>
            </span>
          ))}
        </div>
      )}

      <div className="mt-5 grid gap-4 md:grid-cols-[1fr_auto_auto] md:items-end">
        <div>
          <label className="label">{t("Modèle d'extraction")}</label>
          <select className="input" value={templateId} onChange={(e) => setTemplateId(e.target.value)}>
            <option value="auto">✨ {t("Détection automatique du type")}</option>
            {templates.map((tpl) => (
              <option key={tpl.id} value={tpl.id}>
                {tpl.name}
                {tpl.is_system ? "" : ` (${t("personnalisé")})`}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label">{t("Qualité")}</label>
          <Segmented
            value={mode}
            onChange={(v) => (v === "accurate" && !accurateAllowed ? setError(t("Le mode Précis est disponible à partir du plan Pro.")) : setMode(v))}
            options={[
              { value: "fast", label: t("Rapide") },
              { value: "accurate", label: <span>{t("Précis")} <span className="text-xs text-muted">×2</span></span> },
            ]}
          />
        </div>
        <button className="btn-primary h-[38px] px-6" disabled={!files.length || upload.isPending} onClick={() => upload.mutate()}>
          {upload.isPending ? <Spinner /> : <Wand2 className="h-4 w-4" />} {t("Lancer l'extraction")}
        </button>
      </div>

      <div className="mt-4 space-y-2">
        {error && <Alert tone="error">{error}</Alert>}
        {result && result.ok > 0 && (
          <Alert tone="success">
            {plural(result.ok, "{n} document en cours de traitement. Les crédits ne sont débités qu'en cas de succès.", "{n} documents en cours de traitement. Les crédits ne sont débités qu'en cas de succès.")}
          </Alert>
        )}
        {result && result.insufficient > 0 && (
          <Alert tone="warning">
            {plural(result.insufficient, "{n} document en attente : crédits insuffisants.", "{n} documents en attente : crédits insuffisants.")}{" "}
            <Link to="/app/billing" className="underline">{t("Recharger")}</Link>
          </Alert>
        )}
        {result?.rejected.map((r) => (
          <Alert key={r.filename} tone="error">
            {r.filename} : {r.reason}
          </Alert>
        ))}
      </div>
    </div>
  );
}

export default function Documents() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [filter, setFilter] = useState("");
  const [q, setQ] = useState("");
  const templates = useQuery({ queryKey: ["templates"], queryFn: () => api<Template[]>("/templates") });
  const params = useMemo(() => {
    const p = new URLSearchParams({ limit: "100" });
    if (filter) p.set("status_filter", filter);
    if (q) p.set("q", q);
    return p.toString();
  }, [filter, q]);
  const docs = useQuery({
    queryKey: ["documents", params],
    queryFn: () => api<{ total: number; items: Doc[] }>(`/documents?${params}`),
    refetchInterval: (query) =>
      query.state.data?.items.some((d) => d.status === "queued" || d.status === "processing") ? 2500 : false,
  });

  const retry = useMutation({
    mutationFn: (id: string) => api(`/documents/${id}/reprocess`, { method: "POST", json: {} }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (e) => alert((e as Error).message),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents"] }),
    onError: (e) => alert((e as Error).message),
  });

  return (
    <div>
      <PageHeader eyebrow={t("Documents")} title={t("Importer & traiter")} subtitle={t("Choisissez un modèle ou laissez l'IA détecter le type de document.")} />
      <Uploader templates={templates.data || []} />

      <div className="mb-3 mt-10 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <h2 className="text-2xl">
          {t("Historique")} {docs.data && <span className="text-base text-muted">({docs.data.total})</span>}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input className="input w-56 pl-9" placeholder={t("Rechercher un fichier…")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <Segmented value={filter} onChange={setFilter} options={FILTERS.map((f) => ({ ...f, label: t(f.label) }))} />
        </div>
      </div>

      {docs.isLoading ? (
        <div className="grid h-40 place-items-center text-muted">
          <Spinner className="h-6 w-6" />
        </div>
      ) : !docs.data?.items.length ? (
        <EmptyState icon={<FileText className="h-6 w-6" />} title={t("Aucun document")} text={t("Les documents importés apparaîtront ici.")} />
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs uppercase tracking-wider text-muted">
                <th className="px-5 py-3 font-medium">{t("Fichier")}</th>
                <th className="px-3 py-3 font-medium">{t("Modèle")}</th>
                <th className="px-3 py-3 font-medium">{t("Pages")}</th>
                <th className="px-3 py-3 font-medium">{t("Crédits")}</th>
                <th className="px-3 py-3 font-medium">{t("Statut")}</th>
                <th className="px-3 py-3 font-medium">{t("Importé")}</th>
                <th className="px-3 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {docs.data.items.map((d) => (
                <tr
                  key={d.id}
                  className={clsx("transition", d.status === "review" || d.status === "validated" ? "cursor-pointer hover:bg-surface/60" : "")}
                  onClick={() => (d.status === "review" || d.status === "validated") && navigate(`/app/documents/${d.id}`)}
                >
                  <td className="max-w-[280px] px-5 py-3">
                    <div className="truncate text-ink">{d.filename}</div>
                    {d.error && <div className="truncate text-xs text-flare" title={d.error}>{d.error}</div>}
                  </td>
                  <td className="px-3 py-3 text-ink-soft">
                    {d.template_name || <span className="text-muted">{t("Auto")}</span>}
                    {d.mode === "accurate" && <span className="badge ml-2 bg-star/15 text-warn">{t("Précis")}</span>}
                  </td>
                  <td className="px-3 py-3 text-muted">
                    {d.page_count}
                    {d.native_pages < d.page_count && <span title={t("Pages scannées")}> · {t("scan")}</span>}
                  </td>
                  <td className="px-3 py-3 text-muted">{d.credits_charged || (d.status === "queued" || d.status === "processing" ? `~${d.credits_estimated}` : "—")}</td>
                  <td className="px-3 py-3">
                    <div className="flex items-center gap-2">
                      <StatusBadge status={d.status} label={d.status_label} />
                      {!!d.issues_count && d.status === "review" && <span className="text-xs text-warn">{plural(d.issues_count, "{n} signalement", "{n} signalements")}</span>}
                    </div>
                  </td>
                  <td className="px-3 py-3 text-muted">{fmtDate(d.created_at, true)}</td>
                  <td className="px-3 py-3" onClick={(e) => e.stopPropagation()}>
                    <div className="flex justify-end gap-1">
                      {(d.status === "failed" || d.status === "insufficient_credits") && (
                        <button className="btn-ghost p-2" title={t("Relancer")} onClick={() => retry.mutate(d.id)}>
                          <RefreshCw className="h-4 w-4" />
                        </button>
                      )}
                      <button
                        className="btn-ghost p-2 hover:text-flare"
                        title={t("Supprimer")}
                        disabled={d.status === "processing"}
                        onClick={() => confirm(t("Supprimer « {name} » et ses données ?", { name: d.filename })) && remove.mutate(d.id)}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
