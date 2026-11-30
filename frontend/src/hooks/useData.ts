import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { insightsApi, outfitApi, profileApi, wardrobeApi, type ItemFilters } from "../services/endpoints";
import type { Outfit, Profile } from "../types/api";

export const keys = {
  taxonomy: ["taxonomy"] as const,
  profile: ["profile"] as const,
  items: (f: ItemFilters = {}) => ["items", f] as const,
  item: (id: string) => ["item", id] as const,
  saved: ["saved"] as const,
  history: ["history"] as const,
  gaps: ["gaps"] as const,
  dashboard: ["dashboard"] as const,
  runs: ["runs"] as const,
  candidates: ["candidates"] as const,
};

export function useTaxonomy() {
  return useQuery({ queryKey: keys.taxonomy, queryFn: profileApi.taxonomy, staleTime: Infinity });
}

export function useProfile() {
  return useQuery({ queryKey: keys.profile, queryFn: profileApi.get });
}

export function useUpdateProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: Partial<Profile> & { occasion_frequencies?: Record<string, string> }) => profileApi.update(patch),
    onSuccess: (data) => qc.setQueryData(keys.profile, data),
  });
}

export function useItems(filters: ItemFilters = {}) {
  return useQuery({
    queryKey: keys.items(filters),
    queryFn: () => wardrobeApi.list(filters),
    // Poll while any item is still being analysed in the background.
    refetchInterval: (q) => (q.state.data?.items.some((i) => i.status === "processing") ? 2000 : false),
  });
}

export function useLabels() {
  const { data } = useTaxonomy();
  const sub = new Map(data?.subcategories.map((s) => [s.code, s.label]) ?? []);
  const occ = new Map(data?.occasions.map((o) => [o.code, o.label]) ?? []);
  const cat = new Map(data?.categories.map((c) => [c.code, c.label]) ?? []);
  return {
    subcategory: (c: string | null | undefined) => (c ? sub.get(c) ?? c : "Unknown"),
    occasion: (c: string | null | undefined) => (c ? occ.get(c) ?? c : ""),
    category: (c: string | null | undefined) => (c ? cat.get(c) ?? c : "Unclassified"),
    colors: data?.colors ?? {},
  };
}

/** Optimistic-friendly outfit actions shared by outfit cards across pages. */
export function useOutfitActions(onUpdate?: (o: Outfit) => void) {
  const qc = useQueryClient();
  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: keys.saved });
    void qc.invalidateQueries({ queryKey: keys.history });
    void qc.invalidateQueries({ queryKey: keys.dashboard });
    void qc.invalidateQueries({ queryKey: ["items"] });
  };
  const feedback = useMutation({
    mutationFn: ({ outfit, kind }: { outfit: Outfit; kind: "like" | "dislike" }) =>
      outfit.feedback === kind ? outfitApi.clearFeedback(outfit.id).then(() => ({ ...outfit, feedback: null })) : outfitApi.feedback(outfit.id, kind),
    onSuccess: (o) => {
      onUpdate?.(o as Outfit);
      invalidate();
    },
  });
  const save = useMutation({
    mutationFn: (outfit: Outfit) =>
      outfit.saved ? outfitApi.unsave(outfit.id).then(() => ({ ...outfit, saved: false })) : outfitApi.save(outfit.id),
    onSuccess: (o) => {
      onUpdate?.(o as Outfit);
      invalidate();
    },
  });
  const wear = useMutation({
    mutationFn: (outfit: Outfit) => outfitApi.wear(outfit.id),
    onSuccess: () => invalidate(),
  });
  return { feedback, save, wear };
}

export function useGaps() {
  return useQuery({ queryKey: keys.gaps, queryFn: insightsApi.latestGaps });
}
