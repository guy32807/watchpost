export const SEVERITY = { 1: "Low", 2: "Medium", 3: "High", 4: "Critical" } as Record<number, string>;

/** Word, bars and colour say the same thing, so nobody depends on seeing the colour. */
export function Severity({ level }: { level: number }) {
  return (
    <span className={`severity s${level}`}>
      <i aria-hidden="true">
        {[1, 2, 3, 4].map((n) => (
          <b key={n} className={n <= level ? "on" : ""} />
        ))}
      </i>
      {SEVERITY[level]}
    </span>
  );
}
