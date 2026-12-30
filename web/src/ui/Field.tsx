import type { ReactNode } from "react";

/** A label around its control, so a click on the words works and a screen reader reads them. */
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      {label}
      {children}
    </label>
  );
}
