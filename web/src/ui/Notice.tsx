import { Button } from "./Button";

type Props = { children: string; error?: boolean; onRetry?: () => void };

/** Errors interrupt a screen reader. Other news waits its turn. */
export function Notice({ children, error, onRetry }: Props) {
  return (
    <div className={error ? "notice error" : "notice"} role={error ? "alert" : "status"}>
      {children}
      {onRetry && <Button onClick={onRetry}>Try again</Button>}
    </div>
  );
}
