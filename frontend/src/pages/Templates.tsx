import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Building2, Copy, Lock, Pencil, Plus, Table2, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Column, Field, FieldType, Template } from "@/lib/types";
import { Alert, Loading, Modal, PageHeader, Spinner } from "@/components/ui";
import { plural, t, tk } from "@/lib/i18n";

export const TYPE_LABELS: Record<FieldType, string> = {
  text: tk("Texte"),
  number: tk("Nombre"),
  amount: tk("Montant"),
  date: tk("Date"),
  boolean: tk("Oui / Non"),
  table: tk("Tableau de lignes"),
};

type Draft = { id?: string; name: string; description: string; instructions: string; fields: Field[] };

const emptyField = (): Field => ({ key: "", label: "", type: "text", description: "", required: false });
const emptyColumn = (): Column => ({ key: "", label: "", type: "text", description: "" });

function FieldEditor({ field, onChange, onRemove, onMove }: { field: Field; onChange: (f: Field) => void; onRemove: () => void; onMove: (d: -1 | 1) => void }) {
  const set = (patch: Partial<Field>) => onChange({ ...field, ...patch });
  return (
    <div className="rounded-sm border border-line bg-canvas p-3">
      <div className="grid gap-2 md:grid-cols-[1.3fr_1fr_2fr_auto]">
        <input className="input" placeholder={t("Nom du champ (ex : Total TTC)")} value={field.label} onChange={(e) => set({ label: e.target.value })} />
        <select
          className="input"
          value={field.type}
          onChange={(e) => {
            const type = e.target.value as FieldType;
            set({ type, columns: type === "table" ? field.columns?.length ? field.columns : [emptyColumn()] : undefined });
          }}
        >
          {Object.entries(TYPE_LABELS).map(([v, l]) => (
            <option key={v} value={v}>
              {t(l)}
            </option>
          ))}
        </select>
        <input className="input" placeholder={t("Aide pour l'IA (optionnel)")} value={field.description || ""} onChange={(e) => set({ description: e.target.value })} />
        <div className="flex items-center gap-0.5">
          {field.type !== "table" && (
            <label className="mr-1 flex items-center gap-1.5 text-xs text-muted" title={t("Champ obligatoire")}>
              <input type="checkbox" checked={!!field.required} onChange={(e) => set({ required: e.target.checked })} className="accent-[rgb(var(--brand))]" />
              {t("Requis")}
            </label>
          )}
          <button className="btn-ghost p-1.5" onClick={() => onMove(-1)} aria-label={t("Monter")}><ArrowUp className="h-3.5 w-3.5" /></button>
          <button className="btn-ghost p-1.5" onClick={() => onMove(1)} aria-label={t("Descendre")}><ArrowDown className="h-3.5 w-3.5" /></button>
          <button className="btn-ghost p-1.5 hover:text-flare" onClick={onRemove} aria-label={t("Supprimer")}><Trash2 className="h-3.5 w-3.5" /></button>
        </div>
      </div>
      {field.type === "table" && (
        <div className="mt-3 border-l-2 border-brand-300 pl-3">
          <div className="mb-2 text-xs font-medium text-muted">{t("Colonnes du tableau")}</div>
          <div className="space-y-2">
            {(field.columns || []).map((c, i) => (
              <div key={i} className="grid gap-2 md:grid-cols-[1.3fr_1fr_2fr_auto]">
                <input
                  className="input"
                  placeholder={t("Nom de la colonne")}
                  value={c.label}
                  onChange={(e) => set({ columns: field.columns!.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)) })}
                />
                <select
                  className="input"
                  value={c.type}
                  onChange={(e) => set({ columns: field.columns!.map((x, j) => (j === i ? { ...x, type: e.target.value as Column["type"] } : x)) })}
                >
                  {Object.entries(TYPE_LABELS)
                    .filter(([v]) => v !== "table")
                    .map(([v, l]) => (
                      <option key={v} value={v}>
                        {t(l)}
                      </option>
                    ))}
                </select>
                <input
                  className="input"
                  placeholder={t("Aide pour l'IA (optionnel)")}
                  value={c.description || ""}
                  onChange={(e) => set({ columns: field.columns!.map((x, j) => (j === i ? { ...x, description: e.target.value } : x)) })}
                />
                <button className="btn-ghost p-1.5 hover:text-flare" onClick={() => set({ columns: field.columns!.filter((_, j) => j !== i) })} aria-label={t("Supprimer la colonne")}>
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
          <button className="btn-ghost btn-sm mt-2 text-brand" onClick={() => set({ columns: [...(field.columns || []), emptyColumn()] })}>
            <Plus className="h-3.5 w-3.5" /> {t("Colonne")}
          </button>
        </div>
      )}
    </div>
  );
}

export type TemplateDraft = Draft;

export function TemplateEditor({ draft, onClose, onSaved, endpoint = "/templates" }: { draft: Draft; onClose: () => void; onSaved?: (tpl: Template) => void; endpoint?: string }) {
  const qc = useQueryClient();
  const [d, setD] = useState<Draft>(draft);
  const save = useMutation({
    mutationFn: () =>
      api<Template>(d.id ? `${endpoint}/${d.id}` : endpoint, {
        method: d.id ? "PUT" : "POST",
        json: { name: d.name, description: d.description, instructions: d.instructions, fields: d.fields.filter((f) => f.label.trim()) },
      }),
    onSuccess: (tpl) => {
      qc.invalidateQueries({ queryKey: ["templates"] });
      qc.invalidateQueries({ queryKey: ["admin"] });
      onSaved?.(tpl);
      onClose();
    },
  });
  const move = (i: number, dir: -1 | 1) => {
    const j = i + dir;
    if (j < 0 || j >= d.fields.length) return;
    const fields = [...d.fields];
    [fields[i], fields[j]] = [fields[j], fields[i]];
    setD({ ...d, fields });
  };

  return (
    <Modal open onClose={onClose} title={d.id ? t("Modifier le modèle") : t("Nouveau modèle")} wide>
      <div className="space-y-4">
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">{t("Nom du modèle")}</label>
            <input className="input" value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} placeholder={t("ex : Note de frais")} />
          </div>
          <div>
            <label className="label">{t("Description")}</label>
            <input className="input" value={d.description} onChange={(e) => setD({ ...d, description: e.target.value })} placeholder={t("À quoi sert ce modèle ?")} />
          </div>
        </div>
        <div>
          <label className="label">{t("Consignes pour l'IA")} <span className="font-light text-muted">{t("(optionnel)")}</span></label>
          <textarea
            className="input min-h-[72px]"
            value={d.instructions}
            onChange={(e) => setD({ ...d, instructions: e.target.value })}
            placeholder={t("ex : Les montants sont en euros. Ignore les lignes de sous-total.")}
          />
        </div>
        <div>
          <div className="mb-2 flex items-center justify-between">
            <label className="label mb-0">{t("Champs à extraire")}</label>
            <span className="text-xs text-muted">{plural(d.fields.length, "{n} champ", "{n} champs")}</span>
          </div>
          <div className="max-h-[42vh] space-y-2 overflow-y-auto pr-1">
            {d.fields.map((f, i) => (
              <FieldEditor
                key={i}
                field={f}
                onChange={(nf) => setD({ ...d, fields: d.fields.map((x, j) => (j === i ? nf : x)) })}
                onRemove={() => setD({ ...d, fields: d.fields.filter((_, j) => j !== i) })}
                onMove={(dir) => move(i, dir)}
              />
            ))}
          </div>
          <div className="mt-2 flex gap-2">
            <button className="btn-secondary btn-sm" onClick={() => setD({ ...d, fields: [...d.fields, emptyField()] })}>
              <Plus className="h-3.5 w-3.5" /> {t("Champ")}
            </button>
            <button
              className="btn-secondary btn-sm"
              onClick={() => setD({ ...d, fields: [...d.fields, { ...emptyField(), label: t("Lignes"), type: "table", columns: [emptyColumn()] }] })}
            >
              <Table2 className="h-3.5 w-3.5" /> {t("Tableau")}
            </button>
          </div>
        </div>
        {save.error && <Alert tone="error">{(save.error as Error).message}</Alert>}
        <div className="flex justify-end gap-2 border-t border-line pt-4">
          <button className="btn-ghost" onClick={onClose}>{t("Annuler")}</button>
          <button className="btn-primary" disabled={!d.name.trim() || !d.fields.some((f) => f.label.trim()) || save.isPending} onClick={() => save.mutate()}>
            {save.isPending && <Spinner />} {t("Enregistrer")}
          </button>
        </div>
      </div>
    </Modal>
  );
}

/** Copie d'un modèle personnalisé vers une autre organisation de l'utilisateur. */
function CopyToOrganization({ tpl, onClose }: { tpl: Template; onClose: () => void }) {
  const { me } = useAuth();
  const others = (me?.organizations || []).filter((o) => o.id !== me?.workspace?.id);
  const [target, setTarget] = useState(others[0]?.id || "");
  const copy = useMutation({
    mutationFn: () => api<{ organization: string }>(`/templates/${tpl.id}/copy`, { method: "POST", json: { organization_id: target } }),
  });
  return (
    <Modal open onClose={onClose} title={t("Copier « {name} »", { name: tpl.name })}>
      {copy.isSuccess ? (
        <Alert tone="success">{t("Modèle copié dans « {name} ». Les deux modèles sont indépendants.", { name: copy.data.organization })}</Alert>
      ) : (
        <div className="space-y-4">
          {copy.isError && <Alert tone="error">{(copy.error as Error).message}</Alert>}
          <div>
            <label className="label" htmlFor="copy-org">{t("Vers l'organisation")}</label>
            <select id="copy-org" className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
              {others.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button className="btn-secondary" onClick={onClose}>{t("Annuler")}</button>
            <button className="btn-primary" disabled={!target || copy.isPending} onClick={() => copy.mutate()}>
              {copy.isPending && <Spinner />} {t("Copier")}
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}

function TemplateCard({ tpl, canCustomize, onEdit }: { tpl: Template; canCustomize: boolean; onEdit: (tpl: Template) => void }) {
  const qc = useQueryClient();
  const { me } = useAuth();
  const canCopy = !!me?.plan.features?.organizations && me.organizations.length > 1;
  const [copying, setCopying] = useState(false);
  const [open, setOpen] = useState(false);
  const dup = useMutation({
    mutationFn: () => api<Template>(`/templates/${tpl.id}/duplicate`, { method: "POST" }),
    onSuccess: (nt) => {
      qc.invalidateQueries({ queryKey: ["templates"] });
      onEdit(nt);
    },
    onError: (e) => alert((e as Error).message),
  });
  const del = useMutation({
    mutationFn: () => api(`/templates/${tpl.id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["templates"] }),
  });
  const tables = tpl.fields.filter((f) => f.type === "table");
  const simple = tpl.fields.filter((f) => f.type !== "table");
  const shown = open ? simple : simple.slice(0, tables.length ? 3 : 5);
  const more = simple.length - shown.length;
  return (
    <div className="card ui-tpl flex flex-col">
      {/* aperçu : la fiche que l'IA remplira, dessinée avec les vrais champs du modèle */}
      <div className="bg-surface/70 px-6 pb-5 pt-6">
        <div className="ui-form">
          {shown.map((f, i) => (
            <div key={f.key} className="flex items-center justify-between gap-4 border-b border-line/70 py-[7px] text-[13px] last:border-0">
              <span className="truncate text-ink-soft">{f.label}</span>
              <span className="h-[5px] shrink-0 rounded-full bg-brand/20" style={{ width: `${[34, 22, 28, 18, 30][i % 5]}%` }} />
            </div>
          ))}
          {more > 0 && (
            <button className="link pt-1.5 text-[13px]" onClick={() => setOpen(true)}>
              {plural(more, "et {n} autre champ", "et {n} autres champs")}
            </button>
          )}
          {tables.map((f) => (
            <div key={f.key} className="mt-3 overflow-hidden rounded-[7px] border border-line text-[12px]">
              <div className="flex items-center gap-1.5 bg-brand/[.08] px-2.5 py-1.5 text-ink">
                <Table2 className="h-3.5 w-3.5 shrink-0 text-brand" strokeWidth={1.7} /> <span className="truncate">{f.label}</span>
                <span className="ml-auto shrink-0 text-muted">{t("{n} col.", { n: f.columns?.length ?? 0 })}</span>
              </div>
              <div className="truncate border-t border-line px-2.5 py-1.5 text-muted" title={(f.columns || []).map((c) => c.label).join(", ")}>{(f.columns || []).map((c) => c.label).join(" · ")}</div>
            </div>
          ))}
        </div>
      </div>
      <div className="flex-1 px-6 pt-5">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-[23px] leading-tight">{tpl.name}</h3>
          {tpl.is_system && <Lock className="mt-1.5 h-4 w-4 shrink-0 text-muted" strokeWidth={1.7} aria-label={t("Système")} />}
        </div>
        <p className="mt-1.5 text-[14.5px] font-light leading-relaxed text-muted">{tpl.description || t("Modèle personnalisé")}</p>
        {tpl.checks.length > 0 && <p className="mt-2 text-[13px] text-muted">{t("Contrôles : {list}", { list: tpl.checks.map((c) => c.label).join(" · ") })}</p>}
      </div>
      <div className="flex gap-1 px-4 pb-4 pt-3">
        {tpl.is_system ? (
          <button className={clsx("btn-ghost btn-sm", !canCustomize && "opacity-60")} onClick={() => dup.mutate()} disabled={dup.isPending}>
            <Copy className="h-3.5 w-3.5" /> {t("Dupliquer et adapter")}
          </button>
        ) : (
          <>
            <button className="btn-ghost btn-sm" onClick={() => onEdit(tpl)}>
              <Pencil className="h-3.5 w-3.5" /> {t("Modifier")}
            </button>
            <button className="btn-ghost btn-sm" onClick={() => dup.mutate()}>
              <Copy className="h-3.5 w-3.5" /> {t("Dupliquer")}
            </button>
            {canCopy && (
              <button className="btn-ghost btn-sm" onClick={() => setCopying(true)} title={t("Copier vers une autre organisation")} aria-label={t("Copier vers une autre organisation")}>
                <Building2 className="h-3.5 w-3.5" />
              </button>
            )}
            <button className="btn-ghost btn-sm ml-auto hover:text-flare" onClick={() => confirm(t("Supprimer le modèle « {name} » ?", { name: tpl.name })) && del.mutate()}>
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </>
        )}
      </div>
      {copying && <CopyToOrganization tpl={tpl} onClose={() => setCopying(false)} />}
    </div>
  );
}

export default function Templates() {
  const { me, isOwner } = useAuth();
  const { data, isLoading } = useQuery({ queryKey: ["templates"], queryFn: () => api<Template[]>("/templates") });
  const [editing, setEditing] = useState<Draft | null>(null);
  const canCustomize = !!me?.plan.features?.custom_templates;
  const custom = (data || []).filter((tpl) => !tpl.is_system);
  const system = (data || []).filter((tpl) => tpl.is_system);
  const edit = (tpl: Template) => setEditing({ id: tpl.id, name: tpl.name, description: tpl.description, instructions: tpl.instructions, fields: tpl.fields });

  return (
    <div>
      <PageHeader
        title={t("Ce que l'IA doit extraire")}
        subtitle={t("Un modèle décrit les champs et tableaux à extraire. Utilisez les modèles prêts ou créez les vôtres.")}
        actions={
          <button
            className="btn-primary"
            disabled={!canCustomize}
            title={canCustomize ? "" : t("Disponible à partir du plan Starter")}
            onClick={() => setEditing({ name: "", description: "", instructions: "", fields: [emptyField()] })}
          >
            <Plus className="h-4 w-4" /> {t("Nouveau modèle")}
          </button>
        }
      />
      {!canCustomize && (
        <div className="mb-6">
          <Alert tone="info">
            {t("Les modèles personnalisés sont inclus à partir du plan Starter.")}{" "}
            {isOwner && <Link to="/app/billing" className="link">{t("Voir les plans")}</Link>}
          </Alert>
        </div>
      )}
      {isLoading ? (
        <Loading />
      ) : (
        <>
          {custom.length > 0 && (
            <>
              <h2 className="mb-4 text-[26px]">{t("Mes modèles")}</h2>
              <div className="mb-10 grid gap-5 md:grid-cols-2 xl:grid-cols-3">
                {custom.map((tpl) => (
                  <TemplateCard key={tpl.id} tpl={tpl} canCustomize={canCustomize} onEdit={edit} />
                ))}
              </div>
            </>
          )}
          <h2 className="mb-4 text-[26px]">{t("Modèles prêts à l'emploi")}</h2>
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {system.map((tpl) => (
              <TemplateCard key={tpl.id} tpl={tpl} canCustomize={canCustomize} onEdit={edit} />
            ))}
          </div>
        </>
      )}
      {editing && <TemplateEditor draft={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
