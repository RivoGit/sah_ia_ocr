import clsx from "clsx";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, Check, ChevronDown, FileText, Lock, Paperclip, Pencil, RotateCcw, Table2, X } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { assistant, attachAssistant, countLinks, sendToAssistant, useAssistant, type AssistantDraft, type AssistantInfo, type ChatMessage } from "@/lib/assistant";
import { useAuth } from "@/lib/auth";
import { plural, t, tk } from "@/lib/i18n";
import type { Me, Template } from "@/lib/types";
import { TemplateEditor, TYPE_LABELS } from "@/pages/Templates";
import "./assistant.css";

const ACCEPT = ".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff,.xlsx,.csv,.tsv,.txt,.docx";

const IDEAS = [
  tk("Crée un modèle pour mes notes de frais : date, commerçant, montant, TVA"),
  tk("Voici une capture du tableau que je veux obtenir, crée le modèle"),
  tk("Fais un modèle avec les colonnes de ce Google Sheets : "),
];

const toDraft = (tpl: Template): AssistantDraft => ({ name: tpl.name, description: tpl.description, instructions: tpl.instructions, fields: tpl.fields });

function Orb({ size, thinking, satellites }: { size: number; thinking?: boolean; satellites?: boolean }) {
  return (
    <span className={clsx("oa-orb", thinking && "is-thinking")} style={{ "--oa-size": `${size}px` } as CSSProperties} aria-hidden>
      <span className="oa-core">
        <span className="oa-doc"><i /><i /><i /><i /></span>
        <span className="oa-beam" />
      </span>
      {satellites && (
        <>
          <span className="oa-sat" />
          <span className="oa-sat b" />
        </>
      )}
    </span>
  );
}

function DraftCard({ message, latest, onAdjust }: { message: ChatMessage; latest: boolean; onAdjust: (m: ChatMessage) => void }) {
  const { templateId } = useAssistant();
  const qc = useQueryClient();
  const draft = message.draft!;
  const updating = latest && !!templateId && message.action === "update";
  const save = useMutation({
    mutationFn: () => api<Template>(updating ? `/templates/${templateId}` : "/templates", { method: updating ? "PUT" : "POST", json: draft }),
    onSuccess: (tpl) => {
      qc.invalidateQueries({ queryKey: ["templates"] });
      assistant.saved(message.id, tpl.id, toDraft(tpl));
    },
    onError: (e) => e instanceof ApiError && e.status === 404 && assistant.unlink(),
  });
  return (
    <div className={clsx("oa-card mt-3", latest && !message.saved && "is-new")}>
      <div className="px-4 pb-1 pt-3.5">
        <div className="font-title text-[19px] font-light leading-snug">{draft.name}</div>
        {draft.description && <p className="oa-soft mt-0.5 text-[13px]">{draft.description}</p>}
      </div>
      <ul className="oa-scroll max-h-[260px] overflow-y-auto px-4 py-2 text-[13.5px]">
        {draft.fields.map((f, i) => (
          <li key={f.key || i} className="oa-field py-2" style={{ "--i": Math.min(i, 14) } as CSSProperties}>
            <div className="flex items-center justify-between gap-3">
              <span className="flex min-w-0 items-center gap-2">
                {f.type === "table" && <Table2 className="h-3.5 w-3.5 shrink-0" />}
                {f.label}
              </span>
              <span className="oa-soft shrink-0 text-xs">{t(TYPE_LABELS[f.type])}</span>
            </div>
            {f.columns && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {f.columns.map((c, j) => (
                  <span key={c.key || j} className="oa-chip px-2.5 py-0.5 text-xs" title={t(TYPE_LABELS[c.type])}>{c.label}</span>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
      {save.error && <p role="alert" className="oa-alert mx-4 mb-3 px-3 py-2 text-[13px]">{(save.error as Error).message}</p>}
      <div className="oa-foot flex flex-wrap items-center gap-2 px-4 py-3">
        {message.saved ? (
          <>
            <span className="flex items-center gap-1.5 text-[13.5px] text-emerald-300"><Check className="h-4 w-4" /> {t("Modèle enregistré")}</span>
            <Link to="/app/documents" onClick={() => assistant.open(false)} className="oa-chip ml-auto px-3 py-1 text-[13px]">{t("L'utiliser sur un document")}</Link>
          </>
        ) : latest ? (
          <>
            <button className="oa-cta flex-1 px-4 py-2 text-sm" disabled={save.isPending} onClick={() => save.mutate()}>
              {save.isPending ? t("Enregistrement…") : updating ? t("Mettre à jour le modèle") : t("Créer le modèle")}
            </button>
            <button className="oa-chip flex items-center gap-1.5 px-3.5 py-2 text-[13px]" onClick={() => onAdjust(message)}>
              <Pencil className="h-3.5 w-3.5" /> {t("Ajuster")}
            </button>
          </>
        ) : (
          <span className="oa-soft text-xs">{t("Remplacé par la version suivante")}</span>
        )}
      </div>
    </div>
  );
}

function Thinking({ links, files }: { links: number; files: number }) {
  const steps = useMemo(
    () => [
      ...(links ? [t("Lecture du lien…")] : []),
      ...(files ? [t("Lecture des fichiers…")] : []),
      t("Analyse de votre demande…"),
      t("Choix des champs…"),
      t("Préparation de la réponse…"),
    ],
    [links, files],
  );
  const [i, setI] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setI((x) => Math.min(x + 1, steps.length - 1)), 2200);
    return () => window.clearInterval(id);
  }, [steps]);
  return (
    <div className="oa-msg flex items-center gap-4 py-2 pl-1.5">
      <Orb size={38} thinking satellites />
      <span key={i} className="oa-msg oa-soft text-sm">{steps[i]}</span>
    </div>
  );
}

/** Texte avec les liens raccourcis (affichage seulement, jamais cliquables). */
function shorten(text: string): ReactNode {
  return text.split(/(https?:\/\/\S+)/g).map((p, i) =>
    i % 2 ? <span key={i} title={p} className="underline decoration-white/40 underline-offset-2">{p.length > 46 ? `${p.slice(0, 45)}…` : p}</span> : p,
  );
}

function Upsell() {
  const { isOwner } = useAuth();
  return (
    <div className="flex flex-1 flex-col items-center justify-center overflow-y-auto px-8 py-6 text-center">
      <Orb size={112} satellites />
      <div className="mt-9 font-title text-[26px] font-extralight leading-tight [text-wrap:balance]">{t("Vos modèles, créés en une phrase")}</div>
      <p className="oa-soft mt-3 text-[14.5px]">
        {t("Décrivez ce que vous voulez extraire, ou envoyez une capture, un PDF ou un lien : OCR Assistant prépare le modèle pour vous.")}
      </p>
      {isOwner && <Link to="/app/billing" onClick={() => assistant.open(false)} className="oa-cta mt-7 px-6 py-2.5 text-sm">{t("Passer au plan Pro")}</Link>}
      <p className="oa-soft mt-3 text-xs">{t("Inclus dans les plans Pro et Business.")}</p>
    </div>
  );
}

function Panel({ info, enabled, onAdjust }: { info?: AssistantInfo; enabled: boolean; onAdjust: (m: ChatMessage) => void }) {
  const s = useAssistant();
  const { isOwner } = useAuth();
  const qc = useQueryClient();
  const box = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState(false);
  const maxFiles = info?.max_files ?? 4;
  const maxMb = info?.max_file_mb ?? 10;
  const perMessage = info?.credits_message ?? 2;
  const perSource = info?.credits_source ?? 1;
  const ready = !s.pending && (!!s.input.trim() || s.files.length > 0);
  const cost = perMessage + (s.files.length + countLinks(s.input)) * perSource;
  const lastDraft = [...s.messages].reverse().find((m) => m.draft)?.id;
  const last = s.messages[s.messages.length - 1];

  useEffect(() => box.current?.focus({ preventScroll: true }), []);
  useEffect(() => {
    const el = log.current;
    if (s.messages.length) el?.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [s.messages.length, s.pending, s.error]);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 132)}px`;
  }, [s.input]);

  const add = (list: File[]) => {
    if (!list.length || !enabled) return;
    const ok = list.filter((f) => f.size <= maxMb * 1024 * 1024);
    const next = [...s.files, ...ok];
    assistant.setFiles(next.slice(0, maxFiles));
    if (ok.length < list.length) assistant.setError(t("Fichier trop volumineux (> {n} Mo)", { n: maxMb }));
    else if (next.length > maxFiles) assistant.setError(t("{n} fichiers maximum par message", { n: maxFiles }));
    box.current?.focus();
  };
  const send = () => {
    if (!ready) return;
    sendToAssistant((credits) => {
      qc.setQueryData<Me>(["me"], (me) => (me ? { ...me, credits } : me));
      qc.invalidateQueries({ queryKey: ["billing"] });
    });
  };
  const suggest = (text: string) => {
    assistant.setInput(text);
    box.current?.focus();
  };

  return (
    <section
      className={clsx("oa oa-panel", s.pending && "is-thinking")}
      role="dialog"
      aria-label="OCR Assistant"
      onKeyDown={(e) => e.key === "Escape" && assistant.open(false)}
      onDragOver={(e) => {
        e.preventDefault();
        if (enabled && e.dataTransfer.types.includes("Files")) setDrag(true);
      }}
      onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        add([...e.dataTransfer.files]);
      }}
    >
      <div className="oa-sky" />
      <header className="flex items-center gap-3.5 px-5 pb-3 pt-4">
        <Orb size={34} thinking={!!s.pending} />
        <div className="min-w-0 flex-1">
          <div className="font-title text-[19px] font-light leading-tight">OCR Assistant</div>
          <div className="oa-soft text-xs">{s.pending ? t("Réfléchit…") : t("Crée vos modèles d'extraction")}</div>
        </div>
        {s.messages.length > 0 && enabled && (
          <button className="oa-icon" onClick={() => assistant.reset()} disabled={!!s.pending} title={t("Nouvelle conversation")} aria-label={t("Nouvelle conversation")}>
            <RotateCcw className="h-4 w-4" />
          </button>
        )}
        <button className="oa-icon" onClick={() => assistant.open(false)} title={t("Fermer")} aria-label={t("Fermer")}>
          <X className="h-[18px] w-[18px]" />
        </button>
      </header>

      {!enabled ? (
        <Upsell />
      ) : (
        <>
          <div ref={log} className="oa-scroll flex-1 space-y-4 overflow-y-auto px-5 py-3" role="log" aria-live="polite">
            {!s.messages.length && !s.pending && (
              <div className="flex min-h-full flex-col items-center justify-center py-4 text-center">
                <Orb size={92} satellites />
                <div className="mt-8 font-title text-[25px] font-extralight leading-tight">{t("Que voulez-vous extraire ?")}</div>
                <p className="oa-soft mt-2 max-w-[330px] text-sm">
                  {t("Décrivez-le, collez une capture ou un lien, joignez un PDF ou un tableur. Je prépare le modèle.")}
                </p>
                <div className="mt-6 flex w-full flex-col gap-2">
                  {IDEAS.map((idea, i) => (
                    <button key={idea} className="oa-chip oa-idea oa-msg px-4 py-2.5 text-left text-[13.5px]" style={{ animationDelay: `${0.25 + i * 0.09}s` }} onClick={() => suggest(t(idea))}>
                      {t(idea)}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {s.messages.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="oa-msg flex flex-col items-end gap-1.5 pl-10">
                  {!!m.files?.length && (
                    <div className="flex flex-wrap justify-end gap-1.5">
                      {m.files.map((f, i) => (
                        <span key={i} className="oa-chip flex max-w-[220px] items-center gap-1.5 px-2.5 py-1 text-xs">
                          <FileText className="h-3 w-3 shrink-0" /> <span className="truncate">{f}</span>
                        </span>
                      ))}
                    </div>
                  )}
                  {m.text && <div className="oa-mine whitespace-pre-wrap px-4 py-2.5 text-[14.5px]">{shorten(m.text)}</div>}
                </div>
              ) : (
                <div key={m.id} className="oa-msg">
                  <p className="whitespace-pre-wrap text-[14.5px] leading-relaxed">{m.text}</p>
                  {m.draft && <DraftCard message={m} latest={m.id === lastDraft} onAdjust={onAdjust} />}
                  {m.id === last?.id && !!m.suggestions?.length && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {m.suggestions.map((x) => (
                        <button key={x} className="oa-chip px-3 py-1 text-[13px]" onClick={() => suggest(x)}>
                          {x}
                        </button>
                      ))}
                    </div>
                  )}
                  {!!m.credits && <div className="oa-soft mt-2 text-xs">{plural(m.credits, "{n} crédit utilisé", "{n} crédits utilisés")}</div>}
                </div>
              ),
            )}
            {s.pending && <Thinking links={s.pending.links} files={s.pending.files} />}
          </div>

          <div className="px-4 pb-4 pt-2">
            {s.error && (
              <div role="alert" className="oa-msg oa-alert mb-2 px-3.5 py-2 text-[13px]">
                {s.error.text}
                {s.error.status === 402 && isOwner && (
                  <>
                    {" "}
                    <Link to="/app/billing" className="underline underline-offset-2" onClick={() => assistant.open(false)}>{t("Recharger")}</Link>
                  </>
                )}
              </div>
            )}
            <form
              className="oa-composer p-2"
              onSubmit={(e) => {
                e.preventDefault();
                send();
              }}
            >
              {s.files.length > 0 && (
                <div className="flex flex-wrap gap-1.5 px-1.5 pb-2 pt-1">
                  {s.files.map((f, i) => (
                    <span key={i} className="oa-chip flex max-w-[200px] items-center gap-1 py-1 pl-2.5 pr-1 text-xs">
                      <FileText className="h-3 w-3 shrink-0" />
                      <span className="truncate">{f.name}</span>
                      <button type="button" className="rounded-full p-0.5 hover:text-white" onClick={() => assistant.setFiles(s.files.filter((_, j) => j !== i))} aria-label={t("Retirer {name}", { name: f.name })}>
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
              <textarea
                ref={box}
                rows={1}
                maxLength={4000}
                className="oa-scroll block w-full px-2.5 py-1.5 text-[14.5px]"
                placeholder={s.messages.length ? t("Demandez un ajustement…") : t("Décrivez votre modèle, collez une capture…")}
                aria-label={t("Votre message")}
                value={s.input}
                onChange={(e) => assistant.setInput(e.target.value)}
                onPaste={(e) => {
                  const pasted = [...e.clipboardData.files];
                  // cellules copiées depuis Excel : texte + image, on garde le texte
                  if (pasted.length && !e.clipboardData.getData("text/plain")) {
                    e.preventDefault();
                    add(pasted);
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <div className="mt-1 flex items-center gap-2">
                <button type="button" className="oa-icon" onClick={() => picker.current?.click()} title={t("Joindre un fichier ou une capture")} aria-label={t("Joindre un fichier ou une capture")}>
                  <Paperclip className="h-[18px] w-[18px]" />
                </button>
                <input
                  ref={picker}
                  type="file"
                  multiple
                  accept={ACCEPT}
                  className="hidden"
                  onChange={(e) => {
                    add([...(e.target.files || [])]);
                    e.target.value = "";
                  }}
                />
                <span className="oa-soft flex-1 text-right text-xs">
                  {ready
                    ? plural(cost, "{n} crédit", "{n} crédits")
                    : t("Message : {m} crédits · fichier ou lien : +{s}", { m: perMessage, s: perSource })}
                </span>
                <button type="submit" className="oa-cta grid h-9 w-9 place-items-center" disabled={!ready} aria-label={t("Envoyer")} title={t("Envoyer")}>
                  <ArrowUp className="h-[18px] w-[18px]" strokeWidth={2.4} />
                </button>
              </div>
            </form>
          </div>
        </>
      )}
      {drag && <div className="oa-drop text-sm">{t("Déposez vos fichiers ici")}</div>}
    </section>
  );
}

export default function OcrAssistant() {
  const { me } = useAuth();
  const s = useAssistant();
  const [adjusting, setAdjusting] = useState<ChatMessage | null>(null);
  const bubble = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const userId = me?.user.id;
  const orgId = me?.workspace?.id;
  const enabled = !!me?.plan.features?.chatbot;
  const { data: info } = useQuery({
    queryKey: ["assistant"],
    queryFn: () => api<AssistantInfo>("/assistant"),
    enabled: !!userId && s.open && enabled,
    staleTime: Infinity,
  });

  useEffect(() => {
    if (userId && orgId) attachAssistant(userId, orgId);
  }, [userId, orgId]);
  useEffect(() => {
    if (wasOpen.current && !s.open) bubble.current?.focus({ preventScroll: true });
    wasOpen.current = s.open;
  }, [s.open]);

  if (!userId) return null;
  return (
    <>
      {s.open && <Panel info={info} enabled={enabled} onAdjust={setAdjusting} />}
      <button
        ref={bubble}
        className="oa oa-bubble"
        onClick={() => assistant.open(!s.open)}
        aria-expanded={s.open}
        aria-label={s.open ? t("Fermer OCR Assistant") : t("Ouvrir OCR Assistant")}
      >
        {!s.open && (
          <>
            <span className="oa-ping" />
            <span className="oa-ping" />
          </>
        )}
        <Orb size={64} thinking={!!s.pending} satellites />
        {s.open && (
          <span className="absolute inset-[5%] grid place-items-center rounded-full bg-black/70 text-white">
            <ChevronDown className="h-6 w-6" />
          </span>
        )}
        {!enabled && !s.open && (
          <span className="oa-cta absolute -right-2 -top-1.5 flex items-center gap-1 !rounded-full px-2 py-0.5 text-[11px]">
            <Lock className="h-2.5 w-2.5" strokeWidth={2.6} /> Pro
          </span>
        )}
        {!s.open && (
          <span className="oa-hint">
            <strong className="block font-normal">OCR Assistant</strong>
            {t("Dites-moi quoi extraire, je crée votre modèle personnalisé.")}
          </span>
        )}
      </button>
      {adjusting?.draft && (
        <TemplateEditor
          draft={{ ...adjusting.draft, id: adjusting.action === "update" ? s.templateId || undefined : undefined }}
          onClose={() => setAdjusting(null)}
          onSaved={(tpl) => assistant.saved(adjusting.id, tpl.id, toDraft(tpl))}
        />
      )}
    </>
  );
}
