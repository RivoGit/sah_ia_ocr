/** Client HTTP : jeton d'accès en mémoire, rafraîchi automatiquement via le cookie httpOnly. */
import { getLang, t } from "./i18n";

let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
const listeners = new Set<(authed: boolean) => void>();

/** Organisation ouverte dans cet onglet : envoyée avec chaque requête, l'API vérifie l'accès à chaque fois. */
const ORG_KEY = "sahia.organization";
let organization: string | null = null;
try {
  organization = sessionStorage.getItem(ORG_KEY) || localStorage.getItem(ORG_KEY);
} catch {
  /* stockage indisponible */
}

export const getOrganization = () => organization;

export function setOrganization(id: string | null) {
  organization = id;
  try {
    if (id) {
      sessionStorage.setItem(ORG_KEY, id); // chaque onglet garde la sienne…
      localStorage.setItem(ORG_KEY, id); // … et un nouvel onglet ouvre la dernière utilisée
    } else sessionStorage.removeItem(ORG_KEY);
  } catch {
    /* stockage indisponible */
  }
}

export function onAuthChange(fn: (authed: boolean) => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function setToken(token: string | null) {
  accessToken = token;
  listeners.forEach((l) => l(!!token));
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function refreshToken(): Promise<boolean> {
  if (!refreshing) {
    refreshing = fetch("/api/auth/refresh", { method: "POST", credentials: "include" })
      .then(async (r) => {
        if (!r.ok) return false;
        const data = await r.json();
        accessToken = data.access_token;
        return true;
      })
      .catch(() => false)
      .finally(() => {
        setTimeout(() => (refreshing = null), 0);
      });
  }
  return refreshing;
}

async function errorMessage(r: Response): Promise<string> {
  try {
    const data = await r.json();
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) return data.detail.map((d: { msg: string }) => d.msg).join(", ");
  } catch {
    /* ignore */
  }
  return t("Erreur {status}", { status: r.status });
}

export async function raw(path: string, init: RequestInit = {}, retry = true, org = organization): Promise<Response> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (org) headers.set("X-Organization-Id", org);
  headers.set("Accept-Language", getLang()); // l'API répond dans la langue choisie
  const r = await fetch(`/api${path}`, { ...init, headers, credentials: "include" });
  if (r.status === 401 && retry && !path.startsWith("/auth/")) {
    if (await refreshToken()) return raw(path, init, false, org); // même organisation, même si l'utilisateur en a changé entre-temps
    setToken(null);
  }
  if (!r.ok) throw new ApiError(r.status, await errorMessage(r));
  return r;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init;
  if (json !== undefined) {
    rest.body = JSON.stringify(json);
    rest.headers = { ...(rest.headers || {}), "Content-Type": "application/json" };
  }
  const r = await raw(path, rest);
  return r.status === 204 ? (undefined as T) : r.json();
}

export async function blobUrl(path: string): Promise<string> {
  const r = await raw(path);
  return URL.createObjectURL(await r.blob());
}

export async function download(path: string) {
  const r = await raw(path);
  const cd = r.headers.get("Content-Disposition") || "";
  const name = /filename="?([^"]+)"?/.exec(cd)?.[1] || "export";
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
