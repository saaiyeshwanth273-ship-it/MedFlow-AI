export type ScenarioKey = "main" | "demo";
export type RiskLevel = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "UNKNOWN";

export interface UserProfile {
  id: number;
  username: string;
  role: "viewer" | "facility_manager" | "supply_officer";
  facility_id: number | null;
  csrf_token: string | null;
}

export interface AuthMeResponse {
  user: UserProfile;
  as_of_date: string;
  demo_as_of_date: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface FacilityItem {
  id: number;
  code: string;
  name: string;
  facility_type: string;
  latitude: number;
  longitude: number;
  storage_capacity_units: number;
  has_cold_chain: boolean;
  vehicle_capacity_units: number;
}

export interface RankedActionItem {
  rank: number;
  action_type: string;
  summary: string;
  risk_before: RiskLevel;
  risk_after: RiskLevel;
  stockout_prob_before: number | null;
  stockout_prob_after: number | null;
  expiry_units_saved: number;
  wastage_cost_saved: number;
}

export interface EvidenceItem {
  headline: string;
  narrative: string;
  usable_stock: number;
  daily_demand_p50: number;
  demand_trend_pct: number;
  lead_time_mean_days: number;
  safety_stock: number;
  days_to_stockout_p50: number | null;
  days_to_stockout_label: string;
  stockout_prob_before: number | null;
  stockout_prob_after: number | null;
  expiry_units_at_risk: number;
  expiry_units_saved: number;
  wastage_cost_saved: number;
  affected_facilities: string[];
  ranked_actions: RankedActionItem[];
  confidence: string;
  assumptions: string[];
  data_quality_warnings: string[];
}

export interface StockoutRiskItem {
  facility_id: number;
  facility_code: string;
  facility_name: string;
  medicine_id: number;
  medicine_code: string;
  medicine_name: string;
  unit: string;
  usable_stock: number;
  expired_stock_excluded: number;
  safety_stock: number;
  daily_demand_p50: number;
  demand_trend_pct: number;
  days_to_stockout_p10: number | null;
  days_to_stockout_p50: number | null;
  days_to_stockout_p90: number | null;
  censored_p10: boolean;
  censored_p50: boolean;
  censored_p90: boolean;
  horizon_days: number;
  days_to_stockout_label: string;
  stockout_probability: number | null;
  risk_level: RiskLevel;
  forecast_method: string;
  confidence: string;
  data_quality_flags: string[];
}

export interface ProjectionPoint {
  date: string;
  demand_p10: number;
  demand_p50: number;
  demand_p90: number;
  projected_usable_stock: number;
}

export interface HistoryPoint {
  date: string;
  quantity: number;
}

export interface StockoutProjectionResponse {
  as_of_date: string;
  summary: StockoutRiskItem;
  history: HistoryPoint[];
  projection: ProjectionPoint[];
  evidence: EvidenceItem;
}

export interface ExpiryRiskItem {
  batch_id: number;
  batch_code: string;
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  unit: string;
  usable_quantity: number;
  expiry_date: string;
  days_to_expiry: number;
  projected_consumed_before_expiry: number;
  units_at_risk: number;
  cost_at_risk: number;
  recommended_action: string;
}

export interface TransferProposalItem {
  id: number;
  scenario_key: string;
  from_facility_id: number;
  from_facility_name: string;
  to_facility_id: number;
  to_facility_name: string;
  medicine_id: number;
  medicine_name: string;
  unit: string;
  batch_id: number;
  batch_code: string;
  quantity: number;
  distance_km: number;
  eta_hours: number;
  remaining_shelf_life_on_arrival_days: number;
  estimated_cost: number;
  risk_before: RiskLevel;
  risk_after: RiskLevel;
  stockout_prob_before: number;
  stockout_prob_after: number;
  expiry_units_rescued: number;
  status: string;
  proposal_source: string;
  expires_on_date: string;
  requested_by_user_id: number;
  requested_by_username: string;
  decided_by_user_id: number | null;
  decided_by_username: string | null;
  decision_note: string | null;
  version: number;
  created_at_utc: string;
  updated_at_utc: string;
  evidence: EvidenceItem;
}

export interface GenerateProposalsResponse {
  created_count: number;
  skipped_duplicates: number;
  expired_swept: number;
  proposals: TransferProposalItem[];
}

export interface ProcurementRecommendationItem {
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  unit: string;
  recommended_quantity: number;
  reorder_point: number;
  target_stock_level: number;
  net_stock_position: number;
  approved_inbound_transfers: number;
  on_order_quantity: number;
  order_by_date: string;
  urgency: RiskLevel;
  estimated_cost: number;
  capped_by_shelf_life: boolean;
  capped_by_storage: boolean;
  reason: string;
  evidence: EvidenceItem;
}

export interface ProcurementProposalItem {
  id: number;
  scenario_key: string;
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  unit: string;
  recommended_quantity: number;
  reorder_point: number;
  target_stock_level: number;
  order_by_date: string;
  urgency: RiskLevel;
  estimated_cost: number;
  status: string;
  proposal_source: string;
  expires_on_date: string;
  requested_by_user_id: number;
  requested_by_username: string;
  decided_by_user_id: number | null;
  decided_by_username: string | null;
  decision_note: string | null;
  version: number;
  created_at_utc: string;
  updated_at_utc: string;
  evidence: EvidenceItem;
}

export interface InsightItem {
  facility_id: number;
  medicine_id: number;
  facility_name: string;
  medicine_name: string;
  risk_level: RiskLevel;
  priority_score: number;
  evidence: EvidenceItem;
}

export interface DashboardKpis {
  medicines_at_risk: number;
  unknown_risk_items: number;
  units_at_expiry_risk: number;
  cost_at_expiry_risk: number;
  wastage_avoided_units: number;
  wastage_avoided_cost: number;
  potential_wastage_avoided_units: number;
  potential_wastage_avoided_cost: number;
  stockouts_prevented: number;
  potential_stockouts_prevented: number;
  risk_counts: Record<string, number>;
}

export interface DashboardResponse {
  scenario_key: string;
  as_of_date: string;
  kpis: DashboardKpis;
  top_risks: StockoutRiskItem[];
  top_insights: InsightItem[];
}

export interface DemoStockCell {
  facility_code: string;
  facility_name: string;
  medicine_code: string;
  medicine_name: string;
  usable_stock: number;
  days_to_stockout_label: string;
  risk_level: RiskLevel;
}

export interface DemoScenarioResponse {
  as_of_date: string;
  kpis: DashboardKpis;
  stock_matrix: DemoStockCell[];
  stockout_risks: StockoutRiskItem[];
  expiry_risks: ExpiryRiskItem[];
  proposals: TransferProposalItem[];
  procurement_recommendations: ProcurementRecommendationItem[];
  insights: InsightItem[];
}

export interface AuditLogItem {
  id: number;
  timestamp_utc: string;
  correlation_id: string;
  actor_user_id: number | null;
  actor_username: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  outcome: string;
  detail: Record<string, unknown>;
}
