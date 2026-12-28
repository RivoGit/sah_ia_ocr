import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, SlidersHorizontal } from "lucide-react";
import { api } from "@/lib/api";
import { Alert, Modal, Spinner } from "@/components/ui";
import { fmtDate } from "@/lib/format";
import { t, tk } from "@/lib/i18n";

export const ROLES = [
  { key: "fast", label: "Rapide", hint: tk("Mode Rapide et détection du type de document") },
  { key: "accurate", label: "Précis", hint: tk("Mode Précis, plans Pro et plus") },
  { key: "assistant", label: "OCR Assistant", hint: tk("Conversation et création de modèles") },
] as const;
type Role = (typeof ROLES)[number]["key"];
interface AiModel {
  model: string;
  price_in: number;
  price_out: number;
}
type Price = Pick<AiModel, "price_in" | "price_out">;
export type AiModels = Record<Role, AiModel> & {
  auto_prices: boolean;
  prices: Record<string, Price>;
  prices_checked_at: string;
  prices_error: boolean;
  /** Changements de prix d'OpenAI pas encore marqués comme vus (modèles en service). */
  price_changes: { model: string; roles: Role[]; before: Price; after: Price; at: string }[];
};
type Draft = Record<Role, { model: string; price_in: string; price_out: string }>;

export const roleLabel = (r: (typeof ROLES)[number]) => (r.key === "assistant" ? r.label : t(r.label));
/** Date de la dernière lecture des prix, avec l'heure (sans heure pour les prix livrés avec l'application). */
const checkedAt = (m: AiModels) => fmtDate(m.prices_checked_at, m.prices_checked_at.includes("T"));
const PRICES_FAILED = tk("La dernière lecture des prix d'OpenAI a échoué : les prix du {date} restent utilisés. Un nouvel essai a lieu chaque heure.");
const toNumber = (s: string) => Number(s.trim().replace(",", "."));

function AiModelsForm({ models, onClose }: { models: AiModels; onClose: () => void }) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<Draft>(
    () => Object.fromEntries(ROLES.map(({ key }) => [key, { model: models[key].model, price_in: String(models[key].price_in), price_out: String(models[key].price_out) }])) as Draft,
  );
  const [auto, setAuto] = useState(models.auto_prices);
  const { data: available, isLoading } = useQuery({ queryKey: ["admin", "ai-models", "available"], queryFn: () => api<{ models: string[] }>("/admin/ai-models/available"), staleTime: 300_000 });
  const options = [...new Set([...(available?.models ?? []), ...ROLES.map((r) => models[r.key].model)])].sort();
  /** Prix suivi automatiquement ; sinon (prix saisis, ou modèle absent de la page d'OpenAI) celui du formulaire. */
  const published = (role: Role) => (auto ? models.prices[draft[role].model] : undefined);
  const price = (role: Role, p: "price_in" | "price_out") => String(published(role)?.[p] ?? draft[role][p]);
  const refresh = useMutation({
    mutationFn: () => api<AiModels>("/admin/ai-models/prices/refresh", { method: "POST" }),
    onSuccess: (fresh) => qc.setQueryData(["admin", "ai-models"], fresh),
    onError: () => qc.invalidateQueries({ queryKey: ["admin", "ai-models"], exact: true }),
  });
  const save = useMutation({
    mutationFn: () =>
      api<AiModels>("/admin/ai-models", {
        method: "PUT",
        json: {
          auto_prices: auto,
          ...Object.fromEntries(ROLES.map(({ key }) => [key, { model: draft[key].model, price_in: toNumber(price(key, "price_in")), price_out: toNumber(price(key, "price_out")) }])),
        },
      }),
    onSuccess: (saved) => {
      qc.setQueryData(["admin", "ai-models"], saved);
      onClose();
    },
  });

  const chooseModel = (role: Role, model: string) => {
    // prix déjà réglés pour ce modèle dans un autre usage, sinon prix publics d'OpenAI ; vides (à saisir) s'ils ne sont pas connus
    const known = [...ROLES.map((r) => draft[r.key]), ...ROLES.map((r) => models[r.key])].find((m) => m.model === model && m.price_in) ?? models.prices[model];
    setDraft({ ...draft, [role]: { model, price_in: String(known?.price_in ?? ""), price_out: String(known?.price_out ?? "") } });
  };
  const toggleAuto = (on: boolean) => {
    // en quittant le suivi, on part des prix affichés
    if (!on) setDraft(Object.fromEntries(ROLES.map(({ key }) => [key, { model: draft[key].model, price_in: price(key, "price_in"), price_out: price(key, "price_out") }])) as Draft);
    setAuto(on);
  };
  const valid = ROLES.every(({ key }) => toNumber(price(key, "price_in")) > 0 && toNumber(price(key, "price_out")) > 0);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <p className="mb-5 text-sm text-muted">
        {t("Le changement s'applique aux prochains traitements, sans redémarrage. Un nouveau modèle est d'abord essayé pour de vrai : s'il ne convient pas, rien n'est enregistré.")}
      </p>
      <div className="space-y-5">
        {ROLES.map((r) => (
          <fieldset key={r.key} disabled={save.isPending}>
            <legend className="text-sm font-normal text-ink">{roleLabel(r)}</legend>
            <p className="mb-2 text-xs text-muted">{t(r.hint)}</p>
            <div className="grid gap-3 sm:grid-cols-[1fr_120px_120px]">
              <div>
                <label className="label" htmlFor={`ai-${r.key}`}>{t("Modèle OpenAI")}</label>
                <select id={`ai-${r.key}`} className="input" value={draft[r.key].model} onChange={(e) => chooseModel(r.key, e.target.value)}>
                  {options.map((m) => <option key={m}>{m}</option>)}
                </select>
              </div>
              {(["price_in", "price_out"] as const).map((p) => (
                <div key={p}>
                  <label className="label" htmlFor={`ai-${r.key}-${p}`}>{p === "price_in" ? t("Entrée ($)") : t("Sortie ($)")}</label>
                  <input
                    id={`ai-${r.key}-${p}`}
                    className="input read-only:border-transparent read-only:bg-line/40"
                    inputMode="decimal"
                    required
                    readOnly={!!published(r.key)}
                    value={price(r.key, p)}
                    onChange={(e) => setDraft({ ...draft, [r.key]: { ...draft[r.key], [p]: e.target.value } })}
                  />
                </div>
              ))}
            </div>
            {!price(r.key, "price_in") && !price(r.key, "price_out") && (
              <p className="mt-1.5 text-xs text-flare">{t("Prix de ce modèle non connu : saisissez-le.")}</p>
            )}
          </fieldset>
        ))}
      </div>
      <div className="mt-5 rounded border border-line p-4">
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" checked={auto} onChange={(e) => toggleAuto(e.target.checked)} className="accent-[rgb(var(--brand))]" />
          {t("Suivre automatiquement les prix d'OpenAI")}
        </label>
        <p className="mt-1.5 text-xs text-muted">
          {auto
            ? t("Les prix sont relus chaque jour sur la page officielle d'OpenAI et s'appliquent tout de suite.")
            : t("Les prix saisis ci-dessus s'appliquent, même si OpenAI change les siens.")}
        </p>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-muted">{t("Dernière lecture réussie : {date}", { date: checkedAt(models) })}</span>
          <button type="button" className="btn-secondary btn-sm" disabled={refresh.isPending} onClick={() => refresh.mutate()}>
            {refresh.isPending ? <Spinner /> : <RefreshCw className="h-3.5 w-3.5" />} {t("Relire les prix")}
          </button>
        </div>
        {refresh.error && <div className="mt-3"><Alert tone="error">{(refresh.error as Error).message}</Alert></div>}
      </div>
      <p className="mt-4 text-xs text-muted">
        {t("Prix en dollars par million de tokens : ils servent à calculer le coût affiché.")}{" "}
        <a className="link" href="https://developers.openai.com/api/docs/pricing" target="_blank" rel="noreferrer">{t("Voir les prix d'OpenAI")}</a>
      </p>
      {!isLoading && !available?.models.length && (
        <div className="mt-4"><Alert tone="warning">{t("La liste des modèles OpenAI n'a pas pu être chargée : vérifiez la clé OpenAI, puis rouvrez cette fenêtre.")}</Alert></div>
      )}
      {save.error && <div className="mt-4"><Alert tone="error">{(save.error as Error).message}</Alert></div>}
      <div className="mt-6 flex justify-end gap-2">
        <button type="button" className="btn-ghost" onClick={onClose}>{t("Annuler")}</button>
        <button className="btn-primary" disabled={!valid || save.isPending}>
          {save.isPending && <Spinner />} {save.isPending ? t("Test du modèle…") : t("Tester et enregistrer")}
        </button>
      </div>
    </form>
  );
}

/** Modèles en service, avec le bouton qui ouvre leur réglage. */
export function AiModelsSettings() {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({ queryKey: ["admin", "ai-models"], queryFn: () => api<AiModels>("/admin/ai-models") });
  if (!data) return <Spinner />;
  return (
    <>
      <dl className="space-y-2 text-sm">
        {ROLES.map((r) => (
          <div key={r.key} className="flex justify-between gap-3">
            <dt className="shrink-0 text-muted">{roleLabel(r)}</dt>
            <dd className="truncate text-ink">{data[r.key].model}</dd>
          </div>
        ))}
      </dl>
      {data.auto_prices && (
        <p className={`mt-3 text-xs ${data.prices_error ? "text-flare" : "text-muted"}`}>
          {data.prices_error ? t(PRICES_FAILED, { date: checkedAt(data) }) : t("Prix OpenAI suivis automatiquement, relus le {date}.", { date: checkedAt(data) })}
        </p>
      )}
      <button className="btn-secondary btn-sm mt-4 w-full" onClick={() => setOpen(true)}>
        <SlidersHorizontal className="h-3.5 w-3.5" /> {t("Choisir les modèles")}
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title={t("Modèles OpenAI")}>
        <AiModelsForm models={data} onClose={() => setOpen(false)} />
      </Modal>
    </>
  );
}
