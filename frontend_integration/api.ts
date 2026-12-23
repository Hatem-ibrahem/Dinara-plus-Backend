// Drop into src/lib/api.ts. No UI changes: replace mock-data calls with these.
const BASE = (import.meta as any).env?.VITE_API_URL ?? 'http://localhost:8000/api/v1';
const KEY = 'dinaraplus_session';

type Session = { access_token: string; refresh_token: string };
export const session = {
  get: (): Session | null => JSON.parse(localStorage.getItem(KEY) ?? 'null'),
  set: (s: Session | null) => (s ? localStorage.setItem(KEY, JSON.stringify(s)) : localStorage.removeItem(KEY)),
};

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string, public errors?: { field: string; message: string }[]) {
    super(message);
  }
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  const s = session.get();
  if (!s) return false;
  const r = await fetch(`${BASE}/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: s.refresh_token }),
  });
  session.set(r.ok ? (await r.json()).data : null);
  return r.ok;
}

export async function api<T = any>(path: string, init: { method?: string; body?: unknown; query?: Record<string, any> } = {}, retry = true):
  Promise<{ data: T; meta?: any; message: string }> {
  const url = new URL(BASE + path);
  Object.entries(init.query ?? {}).forEach(([k, v]) =>
    ([] as any[]).concat(v).forEach((x) => x !== undefined && x !== '' && url.searchParams.append(k, String(x))));
  const headers: Record<string, string> = {};
  const s = session.get();
  if (s) headers.Authorization = `Bearer ${s.access_token}`;
  const form = init.body instanceof FormData;
  if (init.body && !form) headers['Content-Type'] = 'application/json';
  const res = await fetch(url, {
    method: init.method ?? 'GET',
    headers,
    body: form ? (init.body as FormData) : init.body ? JSON.stringify(init.body) : undefined,
  });
  if (res.status === 401 && retry && s) {
    refreshing ??= refresh().finally(() => (refreshing = null));
    if (await refreshing) return api<T>(path, init, false);
  }
  const json = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, json?.message ?? res.statusText, json?.code, json?.errors);
  return json;
}

export async function login(email: string, password: string) {
  const r = await api('/auth/login', { method: 'POST', body: { email, password } });
  session.set(r.data.session);
  return r.data.user;
}

export type Purpose = 'catalog_image' | 'rfq_attachment' | 'oem_attachment' | 'verification' | 'message_attachment';

/** Uploads straight to Supabase Storage, so it works for files up to 25 MB on Vercel. */
export async function uploadFile(file: File, purpose: Purpose) {
  const meta = { filename: file.name, purpose };
  const { data } = await api('/files/upload-url', { method: 'POST', body: { ...meta, size: file.size } });
  const put = await fetch(data.upload_url, { method: 'PUT', headers: { 'Content-Type': data.content_type }, body: file });
  if (!put.ok) throw new ApiError(put.status, 'تعذر رفع الملف');
  return (await api('/files/complete', { method: 'POST', body: { ...meta, object_path: data.object_path } })).data;
}
