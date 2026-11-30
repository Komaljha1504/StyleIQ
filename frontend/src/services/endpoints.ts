import { api } from "./api";
import type {
  Candidate,
  ChatMessage,
  ChatSession,
  Dashboard,
  GapReport,
  HistoryEntry,
  Item,
  ItemList,
  OptimizationResult,
  Outfit,
  PlanDay,
  ProductSearch,
  Profile,
  RecommendationRequest,
  RecommendationResponse,
  SimilarItem,
  Taxonomy,
  UploadResult,
  User,
} from "../types/api";

export interface AuthResponse {
  user: User;
  access_token: string;
}

const qs = (params: Record<string, string | number | boolean | null | undefined>) => {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") search.set(k, String(v));
  });
  const s = search.toString();
  return s ? `?${s}` : "";
};

export const authApi = {
  register: (email: string, password: string, display_name: string) =>
    api.post<AuthResponse>("/auth/register", { email, password, display_name }),
  login: (email: string, password: string) => api.post<AuthResponse>("/auth/login", { email, password }),
  logout: () => api.post<void>("/auth/logout"),
  me: () => api.get<User>("/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    api.post<void>("/auth/change-password", { current_password, new_password }),
  deleteAccount: () => api.delete<void>("/auth/account", { confirm: "DELETE" }),
};

export const profileApi = {
  get: () => api.get<Profile>("/profile"),
  update: (patch: Partial<Profile> & { occasion_frequencies?: Record<string, string> }) =>
    api.patch<Profile>("/profile", patch),
  taxonomy: () => api.get<Taxonomy>("/taxonomy"),
  getBody: () => api.get<{ measurements: Record<string, number> | null }>("/profile/body-measurements"),
  saveBody: (m: Record<string, number | boolean | null>) => api.put<void>("/profile/body-measurements", m),
  deleteBody: () => api.delete<void>("/profile/body-measurements"),
};

export interface ItemFilters {
  q?: string;
  category?: string;
  color?: string;
  pattern?: string;
  style?: string;
  occasion?: string;
  status?: string;
  favorite?: boolean;
  sort?: string;
}

export const wardrobeApi = {
  list: (filters: ItemFilters = {}) => api.get<ItemList>(`/wardrobe/items${qs({ ...filters })}`),
  get: (id: string) => api.get<Item>(`/wardrobe/items/${id}`),
  upload: (files: File[], splitMultiple: boolean) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("split_multiple", String(splitMultiple));
    return api.post<UploadResult>("/wardrobe/items/upload", form);
  },
  update: (id: string, patch: Record<string, unknown>) => api.patch<Item>(`/wardrobe/items/${id}`, patch),
  remove: (id: string) => api.delete<void>(`/wardrobe/items/${id}`),
  reanalyze: (id: string) => api.post<Item>(`/wardrobe/items/${id}/reanalyze`),
  similar: (id: string) => api.get<SimilarItem[]>(`/wardrobe/items/${id}/similar`),
};

export const outfitApi = {
  recommend: (req: RecommendationRequest) => api.post<RecommendationResponse>("/outfits/recommendations", req),
  plan: (occasion: string, days: number) => api.post<PlanDay[]>("/outfits/plan", { occasion, days }),
  custom: (item_ids: string[], occasion: string) => api.post<Outfit>("/outfits/custom", { item_ids, occasion }),
  saved: () => api.get<Outfit[]>("/outfits/saved"),
  history: () => api.get<HistoryEntry[]>("/outfits/history"),
  feedback: (id: string, kind: "like" | "dislike", reasons: string[] = []) =>
    api.post<Outfit>(`/outfits/${id}/feedback`, { kind, reasons }),
  clearFeedback: (id: string) => api.delete<void>(`/outfits/${id}/feedback`),
  save: (id: string) => api.post<Outfit>(`/outfits/${id}/save`, {}),
  unsave: (id: string) => api.delete<void>(`/outfits/${id}/save`),
  wear: (id: string, worn_on?: string) => api.post<HistoryEntry>(`/outfits/${id}/wear`, worn_on ? { worn_on } : {}),
};

export const insightsApi = {
  runGaps: () => api.post<GapReport>("/insights/gaps"),
  latestGaps: () => api.get<GapReport | null>("/insights/gaps/latest"),
  dashboard: () => api.get<Dashboard>("/analytics/dashboard"),
  products: (params: Record<string, string | number | boolean | undefined>) =>
    api.get<ProductSearch>(`/shopping/products${qs(params)}`),
  candidates: () => api.get<Candidate[]>("/shopping/candidates"),
  addCandidate: (c: Omit<Candidate, "id">) => api.post<Candidate>("/shopping/candidates", c),
  deleteCandidate: (id: string) => api.delete<void>(`/shopping/candidates/${id}`),
  optimize: (budget: number, max_items: number, include_catalog: boolean, include_candidates: boolean) =>
    api.post<OptimizationResult>("/optimization/runs", { budget, max_items, include_catalog, include_candidates }),
  runs: () => api.get<OptimizationResult[]>("/optimization/runs"),
};

export const assistantApi = {
  status: () => api.get<{ llm_configured: boolean; model: string | null; mode: string; tools: string[] }>(
    "/assistant/status",
  ),
  sessions: () => api.get<ChatSession[]>("/assistant/sessions"),
  createSession: () => api.post<ChatSession>("/assistant/sessions"),
  messages: (id: string) => api.get<ChatMessage[]>(`/assistant/sessions/${id}/messages`),
  send: (id: string, content: string) => api.post<ChatMessage>(`/assistant/sessions/${id}/messages`, { content }),
  deleteSession: (id: string) => api.delete<void>(`/assistant/sessions/${id}`),
};

export const systemApi = {
  models: () =>
    api.get<{
      embedding_model: { state: string; error: string | null; info: Record<string, unknown> | null };
      detector: { state: string; error: string | null; info: Record<string, unknown> | null };
    }>("/system/models"),
};
