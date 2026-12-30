/** The whole app in a pretend browser, with a pretend server. */
import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { makeClient } from "./queries";
import type { AlertDetail } from "./types";
import { ago, describe as describeEvent } from "./words";

const BEN = { id: "b", name: "Ben", role: "analyst", practice: [] };
const alert: AlertDetail = {
  id: 7, rule: "guessed_password", subject: "dana", title: "dana signed in after 12 failed tries", severity: 3,
  status: "new", verdict: null, event_count: 1, first_seen: "2026-01-05T09:00:00Z", last_seen: "2026-01-05T09:00:00Z",
  created_at: "2026-01-05T09:00:00Z", closed_at: null, version: 2, trace_id: "t", owner_id: null, owner_name: null,
  events: [{ id: "e", at: "2026-01-05T09:00:00Z", kind: "sign_in", user: "dana", ok: true, ip: "203.0.113.9", city: "Lisbon", agent: "<img src=x onerror=alert(1)>" }],
  draft: null, activity: [],
};

type Reply = [status: number, body: unknown];
let server: Record<string, (body: any) => Reply | Promise<Reply>>;
const asked: string[] = [];

beforeEach(() => {
  asked.length = 0;
  server = {
    "GET /api/me": () => [200, BEN],
    "GET /api/alerts": () => [200, { items: [alert], next: null }],
    "GET /api/alerts/7": () => [200, alert],
  };
  vi.stubGlobal("fetch", async (url: string, options: RequestInit) => {
    asked.push(`${options.method} ${url}`);
    const [status, body] = await server[`${options.method} ${url.split("?")[0]}`](options.body && JSON.parse(String(options.body)));
    return new Response(JSON.stringify(body), { status });
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function open(path: string) {
  render(
    <QueryClientProvider client={makeClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

test("someone who isn't signed in sees the form, and why it failed", async () => {
  server["GET /api/me"] = () => [401, { detail: "Please sign in." }];
  server["POST /api/session"] = () => [401, { detail: "That email and password don't match." }];
  const user = open("/");
  await user.type(await screen.findByLabelText("Email"), "ben@northlane.test");
  await user.type(screen.getByLabelText("Password"), "wrong");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect((await screen.findByRole("alert")).textContent).toContain("don't match");
});

test("the filters come from the address and go into it", async () => {
  const user = open("/alerts?severity=3");
  await screen.findByText(alert.title);
  expect(asked.some((a) => a.includes("severity=3"))).toBe(true);
  await user.type(screen.getByLabelText("Search"), "dana");
  await waitFor(() => expect(asked.at(-1)).toContain("q=dana"));
  expect(asked.filter((a) => /q=d(a|an)?(&|$)/.test(a))).toEqual([]); // not one search for each letter
});

test("a claim shows at once, and is taken back when someone else was first", async () => {
  let refuse!: (reply: Reply) => void;
  server["POST /api/alerts/7/claim"] = () => new Promise((done) => (refuse = done));
  const user = open("/alerts/7");
  await user.click(await screen.findByRole("button", { name: "Claim it" }));
  await screen.findByText("Ben is on it");
  const taken = { ...alert, status: "working", owner_id: "c", owner_name: "Cho", version: 3 };
  server["GET /api/alerts/7"] = () => [200, taken];
  refuse([409, { detail: "This alert changed while you were looking at it. Cho has it now." }]);
  expect((await screen.findByRole("alert")).textContent).toContain("Cho has it now");
  await screen.findByText("Cho is on it");
});

test("when closing fails, the note is still there", async () => {
  const mine = { ...alert, status: "working", owner_id: "b", owner_name: "Ben" };
  server["GET /api/alerts/7"] = () => [200, mine];
  server["POST /api/alerts/7/close"] = (body) => {
    expect(body).toEqual({ version: 2, verdict: "real", note: "Reset the password." });
    return [500, null];
  };
  const user = open("/alerts/7");
  const box = await screen.findByLabelText<HTMLTextAreaElement>("What did you find?");
  await user.type(box, "Reset the password.");
  await user.click(screen.getByLabelText("Real attack"));
  await user.click(screen.getByRole("button", { name: "Close the alert" }));
  await screen.findByRole("alert");
  expect(box.value).toBe("Reset the password.");
});

test("what an attacker wrote is shown as text", async () => {
  open("/alerts/7");
  await screen.findByText("<img src=x onerror=alert(1)>");
  expect(document.querySelector("img")).toBeNull();
});

test("words", () => {
  expect(ago("2026-01-05T09:00:00Z", Date.parse("2026-01-05T11:30:00Z"))).toBe("2 h ago");
  expect(describeEvent({ id: "1", at: "", kind: "role_change", actor: "jo", user: "jo", role: "admin" })).toBe("jo gave themselves the admin role");
});
