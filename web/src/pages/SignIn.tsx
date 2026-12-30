import type { FormEvent } from "react";
import { useSignIn } from "../queries";
import { Button, Field, Notice } from "../ui";

export function SignIn() {
  const signIn = useSignIn();
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    signIn.mutate({ email: String(form.get("email")), password: String(form.get("password")) });
  }
  return (
    <main className="narrow">
      <h1>Watchpost</h1>
      <p className="quiet">Security alerts for Northlane, a made-up retailer.</p>
      <form onSubmit={submit} className="panel stack">
        <Field label="Email">
          <input name="email" type="email" autoComplete="username" required />
        </Field>
        <Field label="Password">
          <input name="password" type="password" autoComplete="current-password" required />
        </Field>
        {signIn.error && <Notice error>{signIn.error.message}</Notice>}
        <Button type="submit" primary busy={signIn.isPending}>
          Sign in
        </Button>
      </form>
    </main>
  );
}
