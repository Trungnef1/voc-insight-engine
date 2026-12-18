export type RoleType = "admin" | "reviewer" | "viewer";

export type ViewType =
  | "overview"
  | "explorer"
  | "themes"
  | "review"
  | "priority"
  | "intake"
  | "reports"
  | "governance"
  | "copilot";

export interface AspectPrediction {
  theme_id: string;
  theme_label: string;
  sentiment: "positive" | "negative" | "mixed" | "neutral" | string;
  evidence_span: string;
  span_start: number;
  span_end: number;
  confidence: number;
}

export interface FeedbackItem {
  record_id: string;
  case_id: string;
  customer_id: string;
  channel: string;
  site: string;
  product_id: string;
  event_time: string;
  author_role: string;
  attribution_type: string;
  label_stage: string;
  needs_review: boolean;
  uncertainty_reason: string;
  priority_flag: boolean;
  priority_keywords: string[] | string;
  aspects: AspectPrediction[];
  review_history?: Array<{
    reviewer: string;
    old_theme: string;
    new_theme: string;
    old_sentiment: string;
    new_sentiment: string;
    reason: string;
    label_stage: string;
    corrected_at: string;
  }>;
  text_preview?: string;
  full_text: string;
  passage_anchor?: string;
}

export interface ThemeMetric {
  theme_id: string;
  theme_label: string;
  item_count: number;
  case_count: number;
  item_share_pct: number;
  sentiment_breakdown: Record<string, number>;
}

export interface OverviewData {
  role: string;
  batch_meta: {
    batch_id: string;
    source_version: string;
    taxonomy_version: string;
    model_version: string;
  };
  units: {
    item_count: number;
    known_case_count: number;
    known_customer_count: number;
    needs_review_items: number;
    priority_flagged_items: number;
    reviewed_items: number;
    reviewed_coverage_pct: number;
    unknown_event_time_items: number;
  };
  disclosure_control?: {
    min_distinct_customers: number;
    suppressed_theme_ids: string[];
    suppressed_channels: string[];
  };
  measurement_views?: {
    new_case_cohorts: Array<{ cohort_month?: string; month?: string; new_cases: number }>;
    unknown_first_event_cases: number;
    open_issues: {
      open_case_count: number;
      needs_review_case_count: number;
      priority_case_count: number;
    };
  };
  period_comparison?: {
    available?: boolean;
    comparable?: boolean;
    current_period?: string;
    previous_period?: string;
    current_items?: number;
    previous_items?: number;
    delta_items?: number;
    delta_pct?: number | null;
    excluded_unknown_date_items?: number;
    series_break?: boolean;
    series_break_reason?: string | null;
    note?: string;
  };
  survey_nps: {
    available: boolean;
    valid_responses: number;
    promoters: number;
    passives: number;
    detractors: number;
    nps_score: number | null;
  };
  sentiment_overview: Record<string, number>;
  channel_counts: Record<string, number>;
  theme_metrics: ThemeMetric[];
  regional_sentiment: Array<{
    site: string;
    mode?: string;
    total: number;
    positive: number;
    neutral: number;
    mixed: number;
    negative: number;
  }>;
  trend_series: Array<{ date: string; items: number; positive: number; negative: number }>;
  evaluation: {
    at01_theme_macro_f1?: number;
    at01_per_theme_f1?: Record<string, number>;
    at03_safety_recall?: number;
  };
  filter_options: {
    channels: string[];
    sites: string[];
    products: string[];
  };
}

export interface AIProviderInfo {
  id: string;
  name: string;
  type: string;
  available: boolean;
  model_version?: string;
  description: string;
}
