/** Answers the page's requests from Python in this browser. Nothing is sent to a server. */
import { ApiError } from "../api";
import type { Ask, Told } from "./worker";

type Waiting = { resolve: (answer: string) => void; reject: (error: Error) => void };

let worker: Worker | undefined;
let last = 0;
const waiting = new Map<number, Waiting>();

function stop(reason: string) {
  console.error("The demo stopped:", reason);
  worker?.terminate();
  worker = undefined; // the next request starts it again
  for (const { reject } of waiting.values()) reject(new ApiError(0, "The demo didn't start. Check your connection, then try again."));
  waiting.clear();
}

function running(): Worker {
  if (worker) return worker;
  worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
  worker.onerror = (e) => stop(e.message);
  worker.onmessage = ({ data }: MessageEvent<Told>) => {
    if (data.answer === undefined) return stop(data.failed ?? "");
    waiting.get(data.id)?.resolve(data.answer);
    waiting.delete(data.id);
  };
  return worker;
}

export async function askDemo<T>(address: string, method = "GET", body: unknown = {}): Promise<T> {
  const [path, search] = address.split("?");
  const ask: Ask = {
    id: ++last,
    method,
    path,
    query: JSON.stringify(Object.fromEntries(new URLSearchParams(search))),
    body: JSON.stringify(body),
  };
  const text = await new Promise<string>((resolve, reject) => {
    waiting.set(ask.id, { resolve, reject });
    running().postMessage(ask);
  });
  const answer = JSON.parse(text) as { status: number; body: T & { detail?: string } };
  if (answer.status >= 400) throw new ApiError(answer.status, answer.body.detail ?? "Something went wrong. Please try again.");
  return answer.body;
}
