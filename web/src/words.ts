/** Turning data into words. */
import type { Activity, SecurityEvent } from "./types";

const TIME = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit" });
export const time = (iso: string) => TIME.format(new Date(iso));
export const shortTime = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });

export function ago(iso: string, now = Date.now()): string {
  const minutes = Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.floor(minutes / 60)} h ago`;
  return `${Math.floor(minutes / 60 / 24)} d ago`;
}

export const percent = (share: number | null) => (share === null ? "Not yet" : `${Math.round(share * 100)}%`);

export function minutesText(minutes: number | null): string {
  if (minutes === null) return "Not yet";
  return minutes < 1 ? "Under 1 min" : `${Math.round(minutes)} min`;
}

export function duration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function describe(e: SecurityEvent): string {
  switch (e.kind) {
    case "sign_in":
      return `${e.user} ${e.ok ? "signed in" : "failed to sign in"} from ${e.city} (${e.ip})`;
    case "role_change":
      return `${e.actor} gave ${e.user === e.actor ? "themselves" : e.user} the ${e.role} role`;
    case "connection":
      return `${e.till} sent ${e.sent_bytes.toLocaleString()} bytes to ${e.destination}`;
  }
}

const KINDS: Record<string, string> = {
  opened: "opened this alert",
  raised: "raised the severity",
  drafted: "wrote a first draft",
  claimed: "claimed it",
  note: "wrote a note",
  closed: "closed it",
};
export const activityText = (a: Activity) => `${a.person ?? "Watchpost"} ${KINDS[a.kind] ?? a.kind}`;
export const practiceName = (name: string) => name.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
