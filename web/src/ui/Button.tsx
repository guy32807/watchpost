import type { ComponentProps } from "react";

type Props = ComponentProps<"button"> & { primary?: boolean; busy?: boolean };

/** While busy it can't be pressed again. It says so in words too, because a colour change alone is easy to miss. */
export function Button({ primary, busy, disabled, children, type = "button", ...rest }: Props) {
  return (
    <button {...rest} type={type} className={primary ? "button primary" : "button"} disabled={disabled || busy}>
      {busy ? "Working..." : children}
    </button>
  );
}
