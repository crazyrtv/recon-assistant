export function getWs(): string {
  const q = new URLSearchParams(window.location.search).get("ws");
  if (q) localStorage.setItem("ws", q);
  return q || localStorage.getItem("ws") || "sample";
}

async function req<T>(method: string, path: string, body?: unknown, ws?: string): Promise<T> {
  const headers: Record<string, string> = { "X-Workspace": ws || getWs() };
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const r = await fetch(path, { method, headers, body: payload });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return (ct.includes("json") ? r.json() : r.text()) as Promise<T>;
}

export const api = {
  get: <T = any>(p: string) => req<T>("GET", p),
  post: <T = any>(p: string, b?: unknown) => req<T>("POST", p, b ?? {}),
  put: <T = any>(p: string, b?: unknown) => req<T>("PUT", p, b ?? {}),
  del: <T = any>(p: string) => req<T>("DELETE", p),
  upload: <T = any>(p: string, f: FormData) => req<T>("POST", p, f),
  qs: (o: Record<string, unknown>) =>
    Object.entries(o)
      .filter(([, v]) => v !== undefined && v !== null && v !== "")
      .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
      .join("&"),
};

export type CaseRow = {
  id: number; case_key: string; status: string; label: string; category: string; route: string; confidence: number;
  amount: number; currency: string; amount_cad: number; primary_date: string; ref: string; channel: string; donor: string;
  link_method: string; review_state: string; final_status: string | null; reviewed_by: string | null;
  flags: { code: string; severity: string; label: string }[]; explanation: string; has_ai: number;
  assignee: string | null; first_seen: string | null; prev_status: string | null; band: string | null;
};
