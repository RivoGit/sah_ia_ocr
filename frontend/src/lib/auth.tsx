import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, onAuthChange, refreshToken, setToken } from "./api";
import { clearAssistant } from "./assistant";
import type { Me } from "./types";

interface AuthState {
  ready: boolean;
  authed: boolean;
  me: Me | undefined;
  login: (email: string, password: string) => Promise<void>;
  register: (data: { email: string; password: string; full_name: string; company: string }) => Promise<void>;
  logout: () => Promise<void>;
}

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

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => api<Me>("/auth/me"),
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
    clearAssistant();
    qc.clear();
  }, [qc]);

  return <AuthContext.Provider value={{ ready, authed, me, login, register, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth hors AuthProvider");
  return ctx;
}
