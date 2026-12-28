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
/** Settings of one part where they differ from the rest of the song. */
export type PartParams = { level: number | null; texture: string | null };
export type SongParams = {
  level: number;
  span: number;
  scale: number;
  capo: "auto" | number;
  texture: string;
  parts: Record<string, PartParams>;
};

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

async function getJson<T>(url: string, init: RequestInit = {}): Promise<T> {
  let r: Response;
  try {
    r = await fetch(url, { cache: "no-store", ...init });
  } catch (e) {
    if (init.signal?.aborted) throw e;
    throw new ApiError("UNREACHABLE", UNREACHABLE);
  }
  if (!r.ok) throw toApiError(await r.text());
  return (await r.json()) as T;
}

export type Health = { ok: boolean; models_loaded: boolean; chat: boolean };

export function getHealth(signal?: AbortSignal): Promise<Health> {
  return getJson("/api/health", { signal });
}

export function getJob(id: string, signal?: AbortSignal): Promise<JobStatus> {
  return getJson(`/api/jobs/${encodeURIComponent(id)}`, { signal });
}

export function tabQuery(p: SongParams): string {
  const q = new URLSearchParams({
    level: String(p.level),
    span: String(p.span),
    scale: String(p.scale),
    capo: String(p.capo),
  });
  if (p.texture !== "auto") q.set("texture", p.texture);
  const parts = Object.entries(p.parts).map(
    ([id, own]) => `${id}:${own.level ?? ""}:${own.texture ?? ""}`,
  );
  if (parts.length) q.set("parts", parts.join(","));
  return q.toString();
}

export function getTab(id: string, p: SongParams, signal?: AbortSignal): Promise<TabResponse> {
  return getJson(`/api/jobs/${encodeURIComponent(id)}/tab?${tabQuery(p)}`, { signal });
}

export function exportUrl(id: string, p: SongParams, fmt: "midi" | "alphatex"): string {
  return `/api/jobs/${encodeURIComponent(id)}/export?${tabQuery(p)}&fmt=${fmt}`;
}

export type ChatReply = {
  reply: string;
  new_params: SongParams | null; // null = the tab stays as it is
  tab: Tab | null;
  alphatex: string | null;
};

export function sendChat(
  id: string,
  message: string,
  current_params: SongParams,
  history: { message: string; reply: string }[],
): Promise<ChatReply> {
  return getJson(`/api/jobs/${encodeURIComponent(id)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, current_params, history }),
  });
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
