/** Data from the server. React Query keeps one copy of each answer, refreshes it, and shares it between components. */
import { QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "./api";
import type { AlertDetail, AlertPage, Me, Pipeline, Verdict } from "./types";

export type Filters = { closed: boolean; severity: number; mine: boolean; q: string };

export function makeClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Asking again helps when the network failed. It never helps with "not found" or "not allowed".
        retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
}

export const useMe = () =>
  useQuery({ queryKey: ["me"], queryFn: ({ signal }) => api<Me>("/me", { signal }), staleTime: 60_000 });

export const useAlerts = (f: Filters) =>
  useInfiniteQuery({
    queryKey: ["alerts", f], // other filters are another answer, so a late reply can't land in the wrong list
    queryFn: ({ pageParam, signal }) => {
      const query = new URLSearchParams({ closed: `${f.closed}`, severity: `${f.severity}`, mine: `${f.mine}`, q: f.q });
      if (pageParam) query.set("before", pageParam);
      return api<AlertPage>(`/alerts?${query}`, { signal });
    },
    initialPageParam: "",
    getNextPageParam: (last) => last.next,
    refetchInterval: 3000,
    placeholderData: (old) => old, // keep the old list on screen while the next one loads
  });

export const useAlert = (id: number) =>
  useQuery({
    queryKey: ["alert", id],
    queryFn: ({ signal }) => api<AlertDetail>(`/alerts/${id}`, { signal }),
    refetchInterval: 5000,
  });

export const usePipeline = () =>
  useQuery({
    queryKey: ["pipeline"],
    queryFn: ({ signal }) => api<Pipeline>("/pipeline", { signal }),
    refetchInterval: 5000,
  });

/** Shows the claim at once, and takes it back if the server says no. */
export function useClaim(me: Me) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (alert: AlertDetail) =>
      api<AlertDetail>(`/alerts/${alert.id}/claim`, { method: "POST", body: { version: alert.version } }),
    onMutate: async (alert) => {
      const key = ["alert", alert.id];
      await client.cancelQueries({ queryKey: key }); // or a refresh that's on its way would undo it
      client.setQueryData<AlertDetail>(key, { ...alert, status: "working", owner_id: me.id, owner_name: me.name });
    },
    onError: (_, alert) => client.setQueryData(["alert", alert.id], alert),
    onSuccess: (fresh) => client.setQueryData(["alert", fresh.id], fresh),
    onSettled: () => client.invalidateQueries(),
  });
}

/** Not shown early: closing is a decision, so the page waits until it's really saved. */
export function useClose() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ alert, verdict, note }: { alert: AlertDetail; verdict: Verdict; note: string }) =>
      api<AlertDetail>(`/alerts/${alert.id}/close`, { method: "POST", body: { version: alert.version, verdict, note } }),
    onSettled: () => client.invalidateQueries(),
  });
}

export function useAddNote(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => api<AlertDetail>(`/alerts/${id}/notes`, { method: "POST", body: { text } }),
    onSuccess: (fresh) => client.setQueryData(["alert", id], fresh),
  });
}

export function useSignIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (form: { email: string; password: string }) => api("/session", { method: "POST", body: form }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["me"] }),
  });
}

export function useSignOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api("/session", { method: "DELETE" }),
    onSuccess: () => client.resetQueries(), // the next person must not see this person's data
  });
}

export const usePracticeAttack = () =>
  useMutation({ mutationFn: (name: string) => api<{ events: number }>(`/practice/${name}`, { method: "POST" }) });
