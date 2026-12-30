import type { Verdict } from "../types";

export const VERDICT: Record<Verdict, string> = {
  real: "Real attack",
  harmless: "Real, but harmless",
  mistake: "Rule was wrong",
};

type Props = { status: "new" | "working" | "closed"; owner?: string | null; verdict?: Verdict | null };

export function Status({ status, owner, verdict }: Props) {
  const text = status === "new" ? "New" : status === "working" ? `${owner} is on it` : VERDICT[verdict!];
  return <span className={`status ${status}`}>{text}</span>;
}
