import { DEMO } from "./demo";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Every call goes through here, so errors always arrive as a sentence for the user and a status for the code. */
export async function api<T>(path: string, options: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  if (DEMO) return (await import("./demo/client")).askDemo<T>(path, options.method, options.body);
  let answer: Response;
  try {
    answer = await fetch(`/api${path}`, {
      method: options.method ?? "GET",
      signal: options.signal,
      headers: options.body ? { "Content-Type": "application/json" } : {},
      body: options.body ? JSON.stringify(options.body) : undefined,
    });
  } catch (error) {
    if (options.signal?.aborted) throw error; // we stopped it ourselves
    throw new ApiError(0, "Can't reach the server. Check your connection.");
  }
  if (answer.status === 204) return undefined as T;
  const body = await answer.json().catch(() => null); // a proxy can answer with a web page
  if (!answer.ok) {
    const detail = typeof body?.detail === "string" ? body.detail : body?.detail?.[0]?.msg;
    throw new ApiError(answer.status, detail ?? "Something went wrong. Please try again.");
  }
  return body;
}
