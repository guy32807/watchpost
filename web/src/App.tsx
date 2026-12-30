import { NavLink, Navigate, Route, Routes } from "react-router";
import { ApiError } from "./api";
import { Health } from "./pages/Health";
import { Queue } from "./pages/Queue";
import { SignIn } from "./pages/SignIn";
import { useMe, useSignOut } from "./queries";
import { Button, Notice } from "./ui";

export function App() {
  const me = useMe();
  const signOut = useSignOut();
  if (me.error instanceof ApiError && me.error.status === 401) return <SignIn />;
  if (me.error && !me.data) return <main className="narrow"><Notice error onRetry={() => void me.refetch()}>{me.error.message}</Notice></main>;
  if (!me.data) return <main className="narrow"><p role="status">Loading...</p></main>;
  return (
    <>
      <header className="top">
        <strong>Watchpost</strong>
        <nav aria-label="Main">
          <NavLink to="/alerts">Alerts</NavLink>
          <NavLink to="/health">Health</NavLink>
        </nav>
        <span className="who">
          {me.data.name}
          {me.data.role === "lead" && ", team lead"}
        </span>
        <Button onClick={() => signOut.mutate()} busy={signOut.isPending}>
          Sign out
        </Button>
      </header>
      <Routes>
        <Route path="/alerts/:id?" element={<Queue me={me.data} />} />
        <Route path="/health" element={<Health />} />
        <Route path="*" element={<Navigate to="/alerts" replace />} />
      </Routes>
    </>
  );
}
