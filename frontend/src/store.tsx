import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, getWs } from "./api";

export type User = { name: string; role: "reviewer" | "approver"; title: string };
export type Toast = { id: number; msg: string; kind: string; title?: string; ms: number };

type Ctx = {
  ws: string;
  setWs: (w: string) => void;
  user: User | null;
  users: User[];
  setUser: (u: User) => void;
  statuses: Record<string, any>;
  version: number;          // bump to make pages refetch after a run / review
  refresh: () => void;
  toast: (msg: string, kind?: "ok" | "err" | "info", opts?: { title?: string; ms?: number }) => void;
  toasts: Toast[];
  dismiss: (id: number) => void;
  simple: boolean;
  setSimple: (v: boolean) => void;
  solo: boolean;            // single-user mode: one person does everything (no team, roles or assignments)
};

const C = createContext<Ctx>(null as any);
export const useApp = () => useContext(C);

export function AppProvider({ children }: { children: ReactNode }) {
  const [ws, setWsState] = useState(getWs());
  const [users, setUsers] = useState<User[]>([]);
  const [user, setUserState] = useState<User | null>(null);
  const [statuses, setStatuses] = useState<Record<string, any>>({});
  const [version, setVersion] = useState(0);
  const [toasts, setToasts] = useState<Toast[]>([]);
  // One view for everyone (the old Detailed mode was removed to keep the tool simple).
  const simple = true;
  const setSimple = (_v: boolean) => {};

  useEffect(() => {
    api.get<User[]>("/api/users").then((u) => {
      setUsers(u);
      const saved = localStorage.getItem("user");
      setUserState(u.find((x) => x.name === saved) || u[0]);
    });
    api.get("/api/statuses").then(setStatuses);
  }, []);

  const setWs = (w: string) => {
    localStorage.setItem("ws", w);
    setWsState(w);
    setVersion((v) => v + 1);
  };
  const setUser = (u: User) => {
    localStorage.setItem("user", u.name);
    setUserState(u);
  };
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const toast = useCallback((msg: string, kind: "ok" | "err" | "info" = "ok", opts: { title?: string; ms?: number } = {}) => {
    const id = Date.now() + Math.random();
    const ms = opts.ms ?? (kind === "err" ? 8000 : 4500);
    setToasts((t) => [...t.slice(-3), { id, msg, kind, title: opts.title, ms }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), ms);
  }, []);
  return (
    <C.Provider value={{ ws, setWs, user, users, setUser, statuses, version, refresh: () => setVersion((v) => v + 1), toast, toasts, dismiss, simple, setSimple, solo: users.length === 1 }}>
      {children}
    </C.Provider>
  );
}

export function useFetch<T = any>(path: string | null, deps: unknown[] = []) {
  const { version, ws } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const load = useCallback(() => {
    if (!path) return;
    setLoading(true);
    api.get<T>(path).then((d) => { setData(d); setError(null); }).catch((e) => setError(e.message)).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, version, ws, ...deps]);
  useEffect(load, [load]);
  return { data, error, loading, reload: load, setData };
}
