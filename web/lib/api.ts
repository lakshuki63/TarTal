// The TarTal backend (src/tartal/api, src/tartal/schema), as far as this app uses it.

export type JobStatus = {
  status: "queued" | "running" | "done" | "failed";
  stage: string | null;
  progress: number;
  error: { code: string; message: string } | null;
};

export type Tab = {
  level: number;
  capo: number;
  bars: { index: number; section: string | null }[];
  summary: { max_span_mm: number; fast_moves: number; capo_auto: boolean };
  warnings: string[];
};
export type TabResponse = { tab: Tab; alphatex: string };

export type Tala = "dadra" | "rupak" | "keherwa" | "teentaal";
export type TabParams = { level: number; span: number; scale: number; capo: "auto" | number };

export const MAX_UPLOAD_MB = 20;

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

const UNREACHABLE = "We can't reach TarTal right now. Check your connection and try again.";

/** The backend's own message if there is one; a proxy's error page otherwise becomes UNREACHABLE. */
export function toApiError(body: string): ApiError {
  try {
    const { error } = JSON.parse(body) as { error?: { code?: unknown; message?: unknown } };
    if (typeof error?.code === "string" && typeof error.message === "string") {
      return new ApiError(error.code, error.message);
    }
  } catch {
    // not JSON
  }
  return new ApiError("UNREACHABLE", UNREACHABLE);
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  let r: Response;
  try {
    r = await fetch(url, { signal, cache: "no-store" });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError("UNREACHABLE", UNREACHABLE);
  }
  if (!r.ok) throw toApiError(await r.text());
  return (await r.json()) as T;
}

export function getHealth(signal?: AbortSignal): Promise<{ ok: boolean; models_loaded: boolean }> {
  return getJson("/api/health", signal);
}

export function getJob(id: string, signal?: AbortSignal): Promise<JobStatus> {
  return getJson(`/api/jobs/${encodeURIComponent(id)}`, signal);
}

export function tabQuery(p: TabParams): string {
  return new URLSearchParams({
    level: String(p.level),
    span: String(p.span),
    scale: String(p.scale),
    capo: String(p.capo),
  }).toString();
}

export function getTab(id: string, p: TabParams, signal?: AbortSignal): Promise<TabResponse> {
  return getJson(`/api/jobs/${encodeURIComponent(id)}/tab?${tabQuery(p)}`, signal);
}

export function exportUrl(id: string, p: TabParams, fmt: "midi" | "alphatex"): string {
  return `/api/jobs/${encodeURIComponent(id)}/export?${tabQuery(p)}&fmt=${fmt}`;
}

export type Upload = {
  file: File;
  span: number;
  scale: number;
  level: number;
  indian: boolean;
  tala: Tala | null;
};

/** XMLHttpRequest, because fetch cannot report upload progress. */
export function createJob(u: Upload, onProgress: (share: number) => void): Promise<string> {
  const form = new FormData();
  form.set("file", u.file);
  form.set(
    "profile",
    JSON.stringify({ max_span_mm: u.span, scale_length_mm: u.scale, level: u.level }),
  );
  form.set("indian_mode", u.indian ? "on" : "auto");
  if (u.indian && u.tala) form.set("tala", u.tala);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/jobs");
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new ApiError("UNREACHABLE", UNREACHABLE));
    xhr.onload = () => {
      if (xhr.status !== 201) return reject(toApiError(xhr.responseText));
      resolve((JSON.parse(xhr.responseText) as { job_id: string }).job_id);
    };
    xhr.send(form);
  });
}
