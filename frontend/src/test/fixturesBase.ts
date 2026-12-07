import type {
  AuthMeResponse,
  EvidenceItem,
  ExpiryRiskItem,
  FacilityItem,
  StockoutProjectionResponse,
  StockoutRiskItem,
  TransferProposalItem,
} from "../api/types";

export const SAMPLE_EVIDENCE: EvidenceItem = {
  headline: "Transfer 25 units of Medicine X from Facility B to Facility A",
  narrative:
    "Facility A holds 5 usable units against 1.25 units/day demand (4.0 days). Transferring 25 units lowers stockout probability from 98.0% to <1%.",
  usable_stock: 5,
  daily_demand_p50: 1.25,
  demand_trend_pct: 2.5,
  lead_time_mean_days: 10,
  safety_stock: 4.5,
  days_to_stockout_p50: 4.0,
  days_to_stockout_label: "4.0 days",
  stockout_prob_before: 0.98,
  stockout_prob_after: 0.0,
  expiry_units_at_risk: 25,
  expiry_units_saved: 25,
  wastage_cost_saved: 62.5,
  affected_facilities: ["Facility B (District Depot)", "Facility A (Rural Clinic)"],
  ranked_actions: [
    {
      rank: 1,
      action_type: "APPROVE_TRANSFER",
      summary: "Approve transfer of 25 units from Facility B to Facility A.",
      risk_before: "CRITICAL",
      risk_after: "LOW",
      stockout_prob_before: 0.98,
      stockout_prob_after: 0.0,
      expiry_units_saved: 25,
      wastage_cost_saved: 62.5,
    },
  ],
  confidence: "HIGH",
  assumptions: ["FEFO dispensing over a 60-day horizon."],
  data_quality_warnings: ["MISSING_DAYS_IMPUTED"],
};

export const OFFICER_ME: AuthMeResponse = {
  user: {
    id: 2,
    username: "officer_1",
    role: "supply_officer",
    facility_id: null,
    csrf_token: "csrf-test-token",
  },
  as_of_date: "2026-06-30",
  demo_as_of_date: "2026-06-30",
};

export const VIEWER_ME: AuthMeResponse = {
  user: {
    id: 5,
    username: "viewer_1",
    role: "viewer",
    facility_id: null,
    csrf_token: "csrf-viewer-token",
  },
  as_of_date: "2026-06-30",
  demo_as_of_date: "2026-06-30",
};

export const MANAGER_ME: AuthMeResponse = {
  user: {
    id: 4,
    username: "manager_a",
    role: "facility_manager",
    facility_id: 1,
    csrf_token: "csrf-manager-token",
  },
  as_of_date: "2026-06-30",
  demo_as_of_date: "2026-06-30",
};

export const SAMPLE_FACILITIES: FacilityItem[] = [
  {
    id: 1,
    code: "FAC-A",
    name: "Facility A (Rural Clinic)",
    facility_type: "PHC",
    latitude: 17.4,
    longitude: 78.4,
    storage_capacity_units: 500,
    has_cold_chain: true,
    vehicle_capacity_units: 200,
  },
];

export const SAMPLE_STOCKOUT: StockoutRiskItem = {
  facility_id: 1,
  facility_code: "FAC-A",
  facility_name: "Facility A (Rural Clinic)",
  medicine_id: 1,
  medicine_code: "MED-X",
  medicine_name: "Medicine X (Amoxicillin 500mg)",
  unit: "units",
  usable_stock: 5,
  expired_stock_excluded: 2,
  safety_stock: 4.5,
  daily_demand_p50: 1.25,
  demand_trend_pct: 2.5,
  days_to_stockout_p10: 3.5,
  days_to_stockout_p50: 4.0,
  days_to_stockout_p90: 4.5,
  censored_p10: false,
  censored_p50: false,
  censored_p90: false,
  horizon_days: 60,
  days_to_stockout_label: "4.0 days",
  stockout_probability: 0.98,
  risk_level: "CRITICAL",
  forecast_method: "HOLT_WINTERS_DAMPED",
  confidence: "HIGH",
  data_quality_flags: [],
};

export const SAMPLE_PROJECTION: StockoutProjectionResponse = {
  as_of_date: "2026-06-30",
  summary: SAMPLE_STOCKOUT,
  history: [{ date: "2026-06-29", quantity: 1.3 }],
  projection: Array.from({ length: 14 }, (_, i) => ({
    date: `2026-07-${String(i + 1).padStart(2, "0")}`,
    demand_p10: 1.0,
    demand_p50: 1.25,
    demand_p90: 1.5,
    projected_usable_stock: Math.max(0, 5 - (i + 1) * 1.25),
  })),
  evidence: SAMPLE_EVIDENCE,
};

export const SAMPLE_EXPIRY: ExpiryRiskItem = {
  batch_id: 10,
  batch_code: "DEMO-B-X-01",
  facility_id: 2,
  facility_name: "Facility B (District Depot)",
  medicine_id: 1,
  medicine_name: "Medicine X (Amoxicillin 500mg)",
  unit: "units",
  usable_quantity: 60,
  expiry_date: "2026-08-04",
  days_to_expiry: 35,
  projected_consumed_before_expiry: 35,
  units_at_risk: 25,
  cost_at_risk: 62.5,
  recommended_action: "REDISTRIBUTE",
};

export const SAMPLE_PROPOSAL: TransferProposalItem = {
  id: 101,
  scenario_key: "main",
  from_facility_id: 2,
  from_facility_name: "Facility B (District Depot)",
  to_facility_id: 1,
  to_facility_name: "Facility A (Rural Clinic)",
  medicine_id: 1,
  medicine_name: "Medicine X (Amoxicillin 500mg)",
  unit: "units",
  batch_id: 10,
  batch_code: "DEMO-B-X-01",
  quantity: 25,
  distance_km: 27.6,
  eta_hours: 0.69,
  remaining_shelf_life_on_arrival_days: 34,
  estimated_cost: 25.96,
  risk_before: "CRITICAL",
  risk_after: "LOW",
  stockout_prob_before: 0.98,
  stockout_prob_after: 0.0,
  expiry_units_rescued: 25,
  status: "PROPOSED",
  proposal_source: "OPTIMIZER",
  expires_on_date: "2026-07-03",
  requested_by_user_id: 1,
  requested_by_username: "system_optimizer",
  decided_by_user_id: null,
  decided_by_username: null,
  decision_note: null,
  version: 1,
  created_at_utc: "2026-06-30T00:00:00Z",
  updated_at_utc: "2026-06-30T00:00:00Z",
  evidence: SAMPLE_EVIDENCE,
};
