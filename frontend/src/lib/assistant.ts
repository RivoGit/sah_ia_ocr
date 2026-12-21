/**
 * Conversation avec OCR Assistant, gardée hors de React : elle survit à la navigation et au changement de langue.
 * Les textes sont conservés dans l'onglet (sessionStorage) et effacés à la déconnexion ; jamais sur le serveur.
 */
import { useSyncExternalStore } from "react";
import { api, ApiError } from "./api";
import type { Credits, Field } from "./types";

export interface AssistantDraft {
  name: string;
  description: string;
  instructions: string;
  fields: Field[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  notes?: string;
  files?: string[];
  draft?: AssistantDraft;
  action?: "new" | "update" | "none";
  saved?: boolean;
  suggestions?: string[];
  credits?: number;
}

export interface AssistantInfo {
  enabled: boolean;
  credits_message: number;
  credits_source: number;
  max_files: number;
  max_links: number;
  max_file_mb: number;
}

interface State {
  open: boolean;
  messages: ChatMessage[];
  templateId: string | null; // modèle enregistré depuis la conversation : les demandes suivantes le modifient
  input: string;
  files: File[];
  pending: { links: number; files: number } | null;
  error: { text: string; status: number } | null;
}

const PREFIX = "sahia.assistant.";
const HISTORY = 12;
const EMPTY: State = { open: false, messages: [], templateId: null, input: "", files: [], pending: null, error: null };

let state: State = EMPTY;
let owner: string | null = null;
let turn = 0; // une réponse arrivée après « nouvelle conversation » ou une déconnexion est ignorée
const listeners = new Set<() => void>();

function set(patch: Partial<State>) {
  state = { ...state, ...patch };
  if (owner) {
    try {
      const { open, messages, templateId, input } = state;
      sessionStorage.setItem(PREFIX + owner, JSON.stringify({ open, messages, templateId, input }));
    } catch {
      /* stockage indisponible */
    }
  }
  listeners.forEach((l) => l());
}

export function useAssistant(): State {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => state,
  );
}

/** Rattache la conversation à l'utilisateur et à l'organisation ouverte (reprise après rechargement ou changement d'organisation). */
export function attachAssistant(userId: string, organizationId: string) {
  const key = `${userId}.${organizationId}`;
  if (owner === key) return;
  owner = key;
  turn++;
  let saved: Partial<State> = {};
  try {
    saved = JSON.parse(sessionStorage.getItem(PREFIX + key) || "{}");
  } catch {
    /* contenu illisible : nouvelle conversation */
  }
  set({ ...EMPTY, ...saved });
}

export function clearAssistant() {
  owner = null;
  turn++;
  try {
    Object.keys(sessionStorage)
      .filter((k) => k.startsWith(PREFIX))
      .forEach((k) => sessionStorage.removeItem(k));
  } catch {
    /* stockage indisponible */
  }
  set(EMPTY);
}

export const assistant = {
  open: (open: boolean) => set({ open }),
  setInput: (input: string) => set({ input, error: null }),
  setError: (text: string) => set({ error: { text, status: 0 } }),
  setFiles: (files: File[]) => set({ files, error: null }),
  reset: () => {
    turn++;
    set({ ...EMPTY, open: true });
  },
  /** Modèle supprimé entre-temps : la prochaine validation en crée un nouveau. */
  unlink: () => set({ templateId: null }),
  /** Après création ou mise à jour du modèle : la version enregistrée devient la base des demandes suivantes. */
  saved: (messageId: string, templateId: string, draft: AssistantDraft) =>
    set({ templateId, messages: state.messages.map((m) => (m.id === messageId ? { ...m, draft, saved: true } : m)) }),
};

/** Même règle que l'API (services/assistant/links.py) : sert à annoncer le nombre de crédits avant l'envoi. */
export function countLinks(text: string): number {
  const urls = (text.match(/https?:\/\/[^\s<>"'«»]+/gi) || []).map((u) => {
    const url = u.replace(/[.,;:!?]+$/, "");
    return url.endsWith(")") && !url.includes("(") ? url.slice(0, -1) : url;
  });
  return new Set(urls).size;
}

interface Reply {
  reply: string;
  action: "new" | "update" | "none";
  draft: AssistantDraft | null;
  suggestions: string[];
  notes: string;
  credits_charged: number;
  credits: Credits;
}

export async function sendToAssistant(onCredits: (c: Credits) => void) {
  const text = state.input.trim();
  const files = state.files;
  if (state.pending || (!text && !files.length)) return;
  const me = ++turn;
  const previous = state.messages;
  const history = previous.slice(-HISTORY).map((m) => ({ role: m.role, text: m.text, notes: m.notes || "" }));
  const draft = [...previous].reverse().find((m) => m.draft)?.draft || null;
  const mine: ChatMessage = { id: crypto.randomUUID(), role: "user", text, files: files.map((f) => f.name) };
  set({ messages: [...previous, mine], input: "", files: [], error: null, pending: { links: countLinks(text), files: files.length } });
  const fd = new FormData();
  fd.append("payload", JSON.stringify({ message: text, history, draft }));
  files.forEach((f) => fd.append("files", f, f.name));
  try {
    const r = await api<Reply>("/assistant/chat", { method: "POST", body: fd });
    onCredits(r.credits);
    if (me !== turn) return;
    set({
      pending: null,
      // un modèle nouveau ne doit pas écraser celui déjà enregistré
      templateId: r.action === "new" ? null : state.templateId,
      messages: [
        ...state.messages,
        {
          id: crypto.randomUUID(), role: "assistant", text: r.reply, notes: r.notes, draft: r.draft || undefined,
          action: r.action, suggestions: r.suggestions, credits: r.credits_charged,
        },
      ],
    });
  } catch (e) {
    if (me !== turn) return;
    // rien n'est perdu : le message et ses fichiers reviennent dans la zone de saisie
    set({
      pending: null, messages: previous, input: text, files,
      error: { text: (e as Error).message, status: e instanceof ApiError ? e.status : 0 },
    });
  }
}
