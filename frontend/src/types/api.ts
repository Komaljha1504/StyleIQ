// Types mirroring the FastAPI/Pydantic response schemas.

export interface User {
  id: string;
  email: string;
  display_name: string;
  onboarding_completed: boolean;
  auth_provider: string;
}

export type Frequency = "never" | "rarely" | "monthly" | "weekly" | "most_days";

export interface Profile {
  gender: string | null;
  wardrobe_preference: "menswear" | "womenswear" | "both";
  lifestyle: string | null;
  styles: string[];
  favorite_colors: string[];
  avoided_colors: string[];
  preferred_fits: Record<string, string>;
  sizes: Record<string, string>;
  comfort_priority: number;
  climate: string;
  city: string | null;
  has_location: boolean;
  monthly_budget: number | null;
  currency: string;
  onboarding_step: number;
  onboarding_completed: boolean;
  occasion_frequencies: Record<string, Frequency>;
  has_body_measurements: boolean;
  body_measurements_available: boolean;
}

export interface Subcategory {
  code: string;
  label: string;
  category: string;
  slot: string;
  tradition: string;
  wearer: string;
  formality: number;
  warmth: number;
  comfort: number;
}

export interface Taxonomy {
  categories: { code: string; label: string }[];
  subcategories: Subcategory[];
  occasions: { code: string; label: string; formality_ideal: number }[];
  styles: string[];
  colors: Record<string, string>;
  patterns: string[];
  fits: string[];
  lifestyles: Record<string, Record<string, Frequency>>;
  frequencies: Frequency[];
}

export interface ItemColor {
  name: string;
  hex: string;
  ratio: number;
}

export interface ItemAttribute {
  attribute: string;
  value: string;
  confidence: number | null;
  source: string;
  predicted_value: string | null;
}

export type ItemStatus = "processing" | "needs_review" | "ready" | "failed";

export interface Item {
  id: string;
  name: string;
  category: string | null;
  subcategory: string | null;
  subcategory_label: string | null;
  slot: string | null;
  pattern: string | null;
  formality: number | null;
  warmth: number | null;
  comfort: number | null;
  fit: string | null;
  styles: string[];
  occasions: string[];
  brand: string | null;
  size: string | null;
  purchase_price: number | null;
  purchase_date: string | null;
  notes: string | null;
  status: ItemStatus;
  favorite: boolean;
  wear_count: number;
  last_worn_at: string | null;
  analysis_source: string | null;
  model_version: string | null;
  processing_error: string | null;
  colors: ItemColor[];
  attributes: ItemAttribute[];
  image_url: string | null;
  thumbnail_url: string | null;
  needs_review_fields: string[];
  created_at: string;
}

export interface ItemList {
  items: Item[];
  total: number;
}

export interface UploadResult {
  items: Item[];
  rejected: { filename: string; code: string; message: string }[];
}

export interface SimilarItem {
  item: Item;
  similarity: number;
  method: "embedding" | "attributes";
}

export interface OutfitItem {
  id: string;
  name: string;
  slot: string;
  subcategory: string;
  subcategory_label: string;
  primary_color: string | null;
  primary_hex: string | null;
  thumbnail_url: string | null;
}

export interface Outfit {
  id: string;
  occasion: string | null;
  occasion_label: string | null;
  score: number | null;
  components: Record<string, number>;
  explanation: string[];
  tips: string[];
  items: OutfitItem[];
  saved: boolean;
  feedback: "like" | "dislike" | null;
  alternatives: Outfit[];
  created_at: string | null;
}

export interface RecommendationResponse {
  request_id: string;
  occasion: string;
  outfits: Outfit[];
  weather: { temperature_c: number; apparent_temperature_c: number; precipitation_mm: number; source: string } | null;
  message: string | null;
  diagnostics: Record<string, unknown>;
}

export interface RecommendationRequest {
  occasion: string;
  count?: number;
  comfortable?: boolean;
  minimal?: boolean;
  formal?: boolean;
  color?: string | null;
  style?: string | null;
  include_item_ids?: string[];
  exclude_item_ids?: string[];
  temperature_c?: number | null;
  use_weather?: boolean;
  regenerate?: boolean;
}

export interface HistoryEntry {
  id: string;
  worn_on: string;
  occasion: string | null;
  outfit: Outfit;
}

export interface PlanDay {
  date: string;
  outfit: Outfit | null;
}

export interface Gap {
  gap_type: string;
  severity: "high" | "medium" | "low";
  title: string;
  explanation: string;
  occasion: string | null;
  suggested_subcategory: string | null;
  evidence: Record<string, unknown>;
}

export interface Coverage {
  occasion: string;
  label: string;
  days_per_month: number;
  weight: number;
  needed: number;
  good_outfits: number;
  coverage: number;
}

export interface GapReport {
  id: string;
  utility: number;
  summary: string;
  item_count: number;
  coverage: Coverage[];
  gaps: Gap[];
  created_at: string;
}

export interface Product {
  id: string;
  provider: string;
  title: string;
  brand: string;
  subcategory: string;
  subcategory_label: string;
  color_name: string;
  color_hex: string;
  pattern: string;
  price: number;
  currency: string;
  url: string | null;
  is_demo: boolean;
  compatibility: number | null;
  compatible_items: number | null;
}

export interface ProductSearch {
  products: Product[];
  provider: string;
  is_demo: boolean;
  notice: string | null;
}

export interface Candidate {
  id: string;
  title: string;
  subcategory: string;
  color_name: string;
  pattern: string;
  price: number;
  url: string | null;
}

export interface Purchase {
  title: string;
  source: string;
  subcategory: string;
  subcategory_label: string;
  color_name: string;
  color_hex: string;
  price: number;
  is_demo: boolean;
  url: string | null;
  contexts: Record<string, [number, number]>;
  enabled_outfits: string[][];
  complements: string[];
  gaps_addressed: string[];
  redundancy: number;
}

export interface OptimizationResult {
  id: string;
  status: string;
  solver_status: string | null;
  budget: number;
  total_cost: number;
  remaining_budget: number;
  baseline_utility: number;
  optimized_utility: number;
  greedy_utility: number | null;
  candidates_considered: number;
  duration_ms: number;
  summary: string;
  purchases: Purchase[];
  coverage: Record<string, { before: number; after: number; weight: number }>;
  objective: Record<string, unknown> & { comparison?: Record<string, number> };
  uses_demo_data: boolean;
  created_at: string;
}

export interface ChatCard {
  type: "outfit" | "item" | "gaps" | "optimization" | "plan" | "products";
  outfit?: Outfit;
  item?: Item;
  report?: GapReport;
  result?: OptimizationResult;
  days?: PlanDay[];
  products?: Product[];
  notice?: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  mode: string | null;
  tool_calls: { name: string; ok: boolean; summary: string }[];
  cards: ChatCard[];
  created_at: string;
}

export interface ChatSession {
  id: string;
  title: string;
  updated_at: string;
}

export interface Dashboard {
  totals: {
    items: number;
    ready: number;
    needs_review: number;
    processing: number;
    failed: number;
    saved_outfits: number;
    outfits_worn: number;
    favorites: number;
    wardrobe_value: number;
  };
  category_distribution: { category: string; label: string; count: number }[];
  color_distribution: { color: string; hex: string; count: number }[];
  style_distribution: { style: string; count: number; preferred: boolean }[];
  most_worn: Item[];
  never_worn: Item[];
  never_worn_count: number;
  recently_added: Item[];
  cost_per_wear: { item: Item; cost_per_wear: number }[];
  recommendation_activity: {
    requests_by_day: { date: string; requests: number }[];
    likes: number;
    dislikes: number;
    outfits_shown: number;
    recommended_outfits_worn: number;
    acceptance_rate: number | null;
  };
  wear_activity: { date: string; wears: number }[];
  occasions_worn: { occasion: string; count: number }[];
  gap_insights: { utility: number; summary: string; created_at: string; top_gaps: Gap[] } | null;
  utility_history: { created_at: string; utility: number; item_count: number }[];
  budget: {
    monthly_budget: number | null;
    last_optimization: {
      budget: number;
      status: string;
      total_cost: number | null;
      summary: string | null;
      baseline_utility: number | null;
      optimized_utility: number | null;
      created_at: string;
    } | null;
  };
}

export interface ApiErrorBody {
  error: { code: string; message: string; details: Record<string, unknown> };
}
