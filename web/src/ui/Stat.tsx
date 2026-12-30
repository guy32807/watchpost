export function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <dl className="stat" style={{ margin: 0 }}>
      <dt>{label}</dt>
      <dd>
        {value}
        {note && <small>{note}</small>}
      </dd>
    </dl>
  );
}
