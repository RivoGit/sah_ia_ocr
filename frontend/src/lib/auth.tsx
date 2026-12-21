import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { api, getOrganization, onAuthChange, refreshToken, setOrganization, setToken } from "./api";
import { clearAssistant } from "./assistant";
import type { Me } from "./types";

interface AuthState {
  ready: boolean;
  authed: boolean;
  me: Me | undefined;
  meError: Error | null;
  isOwner: boolean;
  switchOrg: (id: string) => Promise<void>;
  acceptInvite: (data: { token: string; password: string; full_name: string }) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (data: { email: string; password: string; full_name: string; company: string }) => Promise<void>;
  logout: () => Promise<void>;
}

/** Données indépendantes de l'organisation ouverte ; tout le reste est oublié quand on en change. */
const ACCOUNT_KEYS = new Set<unknown>(["me", "plans", "auth-config", "organizations", "billing", "sessions", "retention", "admin", "assistant"]);
const forgetOrganizationData = (qc: QueryClient) => qc.removeQueries({ predicate: (q) => !ACCOUNT_KEYS.has(q.queryKey[0]) });

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [ready, setReady] = useState(false);
  const [authed, setAuthed] = useState(false);

  useEffect(() => {
    const off = onAuthChange(setAuthed);
    refreshToken().then((ok) => {
      setAuthed(ok);
      setReady(true);
    });
    return () => {
      off();
    };
  }, []);

  const { data: me, error: meError } = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      const asked = getOrganization();
      const r = await api<Me>("/auth/me");
      const open = r.workspace?.id ?? null;
      // l'API ouvre une autre organisation quand celle demandée n'est plus accessible
      if (asked === getOrganization() && open !== asked) {
        setOrganization(open);
        forgetOrganizationData(qc);
      }
      return r;
    },
    enabled: authed,
    refetchInterval: 30_000,
  });

  const login = useCallback(async (email: string, password: string) => {
    const r = await api<{ access_token: string }>("/auth/login", { method: "POST", json: { email, password } });
    setToken(r.access_token);
  }, []);

  const register = useCallback(async (data: { email: string; password: string; full_name: string; company: string }) => {
    const r = await api<{ access_token: string }>("/auth/register", { method: "POST", json: data });
    setToken(r.access_token);
  }, []);

  const logout = useCallback(async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    setToken(null);
    setOrganization(null);
    clearAssistant();
    qc.clear();
  }, [qc]);

  const acceptInvite = useCallback(async (data: { token: string; password: string; full_name: string }) => {
    const r = await api<{ access_token: string }>("/auth/accept-invite", { method: "POST", json: data });
    // un autre compte pouvait être ouvert dans ce navigateur : ses données sont oubliées et le profil rechargé
    await qc.cancelQueries();
    setOrganization(null);
    clearAssistant();
    setToken(r.access_token);
    qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" && q.queryKey[0] !== "auth-config" });
    await qc.resetQueries({ queryKey: ["me"] });
  }, [qc]);

  const switchOrg = useCallback(async (id: string) => {
    await qc.cancelQueries();
    setOrganization(id);
    qc.setQueryData<Me>(["me"], (m) => m && { ...m, workspace: m.organizations.find((o) => o.id === id) ?? m.workspace });
    forgetOrganizationData(qc);
    qc.invalidateQueries({ queryKey: ["me"] });
  }, [qc]);

  return <AuthContext.Provider value={{ ready, authed, me, meError, isOwner: me?.account.role === "owner", login, register, logout, switchOrg, acceptInvite }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth hors AuthProvider");
  return ctx;
}
