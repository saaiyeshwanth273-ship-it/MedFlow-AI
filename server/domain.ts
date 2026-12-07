import type {
  AuditLogItem,
  AuthMeResponse,
  DashboardKpis,
  DashboardResponse,
  DemoScenarioResponse,
  DemoStockCell,
  EvidenceItem,
  ExpiryRiskItem,
  FacilityItem,
  GenerateProposalsResponse,
  HistoryPoint,
  InsightItem,
  PaginatedResponse,
  ProcurementProposalItem,
  ProcurementRecommendationItem,
  ProjectionPoint,
  RankedActionItem,
  RiskLevel,
  ScenarioKey,
  StockoutProjectionResponse,
  StockoutRiskItem,
  TransferProposalItem,
  UserProfile,
} from "../frontend/src/api/types.ts";

export interface MedicineSpec {
  id: number;
  code: string;
  generic_name: string;
  unit: string;
  pack_size: number;
  moq: number;
  shelf_life_days: number;
  requires_cold_chain: boolean;
  unit_cost: number;
  criticality: "VITAL" | "ESSENTIAL" | "NECESSARY";
  base_rate: number;
}

export interface BatchRecord {
  id: number;
  batch_code: string;
  facility_id: number;
  medicine_id: number;
  quantity_on_hand: number;
  reserved_quantity: number;
  expiry_date: string;
  received_date: string;
}

export interface LeadTimeRecord {
  facility_id: number;
  medicine_id: number;
  mean_lead_time_days: number;
  std_lead_time_days: number;
  on_order_quantity: number;
}

export const AS_OF_DATE = "2026-06-30";

export const MAIN_FACILITIES: FacilityItem[] = [
  { id: 1, code: "DH-01", name: "North District General Hospital", facility_type: "DISTRICT_HOSPITAL", latitude: 17.44, longitude: 78.48, storage_capacity_units: 45000, has_cold_chain: true, vehicle_capacity_units: 3000 },
  { id: 2, code: "DH-02", name: "South District Medical Center", facility_type: "DISTRICT_HOSPITAL", latitude: 17.28, longitude: 78.52, storage_capacity_units: 42000, has_cold_chain: true, vehicle_capacity_units: 2800 },
  { id: 3, code: "CHC-01", name: "East Valley CHC", facility_type: "CHC", latitude: 17.41, longitude: 78.63, storage_capacity_units: 18000, has_cold_chain: true, vehicle_capacity_units: 1200 },
  { id: 4, code: "CHC-02", name: "West Ridge CHC", facility_type: "CHC", latitude: 17.43, longitude: 78.32, storage_capacity_units: 17000, has_cold_chain: true, vehicle_capacity_units: 1100 },
  { id: 5, code: "CHC-03", name: "Riverbend CHC", facility_type: "CHC", latitude: 17.25, longitude: 78.36, storage_capacity_units: 16000, has_cold_chain: false, vehicle_capacity_units: 1000 },
  { id: 6, code: "CHC-04", name: "Highland CHC", facility_type: "CHC", latitude: 17.56, longitude: 78.47, storage_capacity_units: 17000, has_cold_chain: true, vehicle_capacity_units: 1100 },
  { id: 7, code: "PHC-01", name: "Greenfield Rural PHC", facility_type: "PHC", latitude: 17.47, longitude: 78.57, storage_capacity_units: 9000, has_cold_chain: false, vehicle_capacity_units: 600 },
  { id: 8, code: "PHC-02", name: "Lakeside Rural PHC", facility_type: "PHC", latitude: 17.34, longitude: 78.42, storage_capacity_units: 9500, has_cold_chain: true, vehicle_capacity_units: 650 },
  { id: 9, code: "PHC-03", name: "Meadowbrook PHC", facility_type: "PHC", latitude: 17.21, longitude: 78.6, storage_capacity_units: 8500, has_cold_chain: false, vehicle_capacity_units: 550 },
  { id: 10, code: "PHC-04", name: "Hilltop Rural PHC", facility_type: "PHC", latitude: 17.53, longitude: 78.35, storage_capacity_units: 9000, has_cold_chain: false, vehicle_capacity_units: 600 },
];

export const MAIN_MEDICINES: MedicineSpec[] = [
  { id: 1, code: "MED-01", generic_name: "Amoxicillin 500mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.25, criticality: "VITAL", base_rate: 12.0 },
  { id: 2, code: "MED-02", generic_name: "Paracetamol 500mg", unit: "tablets", pack_size: 10, moq: 30, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.08, criticality: "ESSENTIAL", base_rate: 18.0 },
  { id: 3, code: "MED-03", generic_name: "ORS Rehydration Salts", unit: "sachets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.35, criticality: "VITAL", base_rate: 14.0 },
  { id: 4, code: "MED-04", generic_name: "Insulin Glargine 100IU", unit: "vials", pack_size: 5, moq: 10, shelf_life_days: 180, requires_cold_chain: true, unit_cost: 14.5, criticality: "VITAL", base_rate: 3.2 },
  { id: 5, code: "MED-05", generic_name: "Oxytocin 10IU", unit: "ampoules", pack_size: 5, moq: 10, shelf_life_days: 180, requires_cold_chain: true, unit_cost: 1.8, criticality: "VITAL", base_rate: 4.0 },
  { id: 6, code: "MED-06", generic_name: "Azithromycin 500mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.65, criticality: "ESSENTIAL", base_rate: 7.5 },
  { id: 7, code: "MED-07", generic_name: "Metformin 500mg", unit: "tablets", pack_size: 20, moq: 40, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.12, criticality: "ESSENTIAL", base_rate: 15.0 },
  { id: 8, code: "MED-08", generic_name: "Amlodipine 5mg", unit: "tablets", pack_size: 20, moq: 40, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.14, criticality: "ESSENTIAL", base_rate: 13.0 },
  { id: 9, code: "MED-09", generic_name: "Ceftriaxone 1g", unit: "vials", pack_size: 5, moq: 10, shelf_life_days: 270, requires_cold_chain: false, unit_cost: 2.4, criticality: "VITAL", base_rate: 5.0 },
  { id: 10, code: "MED-10", generic_name: "Salbutamol Inhaler", unit: "inhalers", pack_size: 5, moq: 10, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 3.2, criticality: "VITAL", base_rate: 3.5 },
  { id: 11, code: "MED-11", generic_name: "Omeprazole 20mg", unit: "capsules", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.18, criticality: "ESSENTIAL", base_rate: 11.0 },
  { id: 12, code: "MED-12", generic_name: "Ibuprofen 400mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.1, criticality: "NECESSARY", base_rate: 12.0 },
  { id: 13, code: "MED-13", generic_name: "Artemether-Lumefantrine", unit: "blisters", pack_size: 5, moq: 10, shelf_life_days: 270, requires_cold_chain: false, unit_cost: 1.9, criticality: "VITAL", base_rate: 4.5 },
  { id: 14, code: "MED-14", generic_name: "Epinephrine 1mg/mL", unit: "ampoules", pack_size: 5, moq: 10, shelf_life_days: 240, requires_cold_chain: false, unit_cost: 2.1, criticality: "VITAL", base_rate: 1.2 },
  { id: 15, code: "MED-15", generic_name: "Tetanus Toxoid Vaccine", unit: "vials", pack_size: 5, moq: 10, shelf_life_days: 180, requires_cold_chain: true, unit_cost: 3.4, criticality: "VITAL", base_rate: 2.8 },
  { id: 16, code: "MED-16", generic_name: "Ciprofloxacin 500mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.3, criticality: "ESSENTIAL", base_rate: 6.5 },
  { id: 17, code: "MED-17", generic_name: "Zinc Sulfate 20mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.09, criticality: "ESSENTIAL", base_rate: 8.0 },
  { id: 18, code: "MED-18", generic_name: "Ferrous Fumarate + Folic", unit: "tablets", pack_size: 20, moq: 40, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.07, criticality: "ESSENTIAL", base_rate: 14.0 },
  { id: 19, code: "MED-19", generic_name: "Atorvastatin 20mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.28, criticality: "NECESSARY", base_rate: 7.0 },
  { id: 20, code: "MED-20", generic_name: "Losartan 50mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.22, criticality: "ESSENTIAL", base_rate: 8.5 },
  { id: 21, code: "MED-21", generic_name: "Dexamethasone 4mg", unit: "ampoules", pack_size: 5, moq: 10, shelf_life_days: 270, requires_cold_chain: false, unit_cost: 0.95, criticality: "VITAL", base_rate: 3.0 },
  { id: 22, code: "MED-22", generic_name: "Ringer Lactate 500mL", unit: "bags", pack_size: 5, moq: 15, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 1.6, criticality: "VITAL", base_rate: 9.0 },
  { id: 23, code: "MED-23", generic_name: "Normal Saline 0.9%", unit: "bags", pack_size: 5, moq: 15, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 1.4, criticality: "VITAL", base_rate: 11.0 },
  { id: 24, code: "MED-24", generic_name: "Doxycycline 100mg", unit: "capsules", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.2, criticality: "ESSENTIAL", base_rate: 5.5 },
  { id: 25, code: "MED-25", generic_name: "Metronidazole 400mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 365, requires_cold_chain: false, unit_cost: 0.15, criticality: "ESSENTIAL", base_rate: 7.5 },
  { id: 26, code: "MED-26", generic_name: "Rabies Vaccine", unit: "vials", pack_size: 2, moq: 6, shelf_life_days: 180, requires_cold_chain: true, unit_cost: 11.2, criticality: "VITAL", base_rate: 0.9 },
  { id: 27, code: "MED-27", generic_name: "Snake Antivenom Polyvalent", unit: "vials", pack_size: 2, moq: 4, shelf_life_days: 240, requires_cold_chain: true, unit_cost: 24.0, criticality: "VITAL", base_rate: 0.6 },
  { id: 28, code: "MED-28", generic_name: "Atropine Sulfate 1mg", unit: "ampoules", pack_size: 5, moq: 10, shelf_life_days: 270, requires_cold_chain: false, unit_cost: 1.1, criticality: "VITAL", base_rate: 0.8 },
  { id: 29, code: "MED-29", generic_name: "Cetirizine 10mg", unit: "tablets", pack_size: 10, moq: 20, shelf_life_days: 540, requires_cold_chain: false, unit_cost: 0.09, criticality: "NECESSARY", base_rate: 9.5 },
  { id: 30, code: "MED-30", generic_name: "Magnesium Sulfate 50%", unit: "ampoules", pack_size: 5, moq: 10, shelf_life_days: 270, requires_cold_chain: false, unit_cost: 1.75, criticality: "VITAL", base_rate: 1.0 },
];

export const DEMO_FACILITIES: FacilityItem[] = [
  { id: 1, code: "FAC-A", name: "Facility A (Rural Clinic)", facility_type: "PHC", latitude: 17.4, longitude: 78.4, storage_capacity_units: 500, has_cold_chain: true, vehicle_capacity_units: 200 },
  { id: 2, code: "FAC-B", name: "Facility B (District Depot)", facility_type: "DISTRICT_HOSPITAL", latitude: 17.42, longitude: 78.6, storage_capacity_units: 1200, has_cold_chain: true, vehicle_capacity_units: 300 },
  { id: 3, code: "FAC-C", name: "Facility C (Community Hub)", facility_type: "CHC", latitude: 17.24, longitude: 78.46, storage_capacity_units: 800, has_cold_chain: true, vehicle_capacity_units: 250 },
];

export const DEMO_MEDICINES: MedicineSpec[] = [
  { id: 1, code: "MED-X", generic_name: "Medicine X (Amoxicillin 500mg)", unit: "units", pack_size: 5, moq: 10, shelf_life_days: 180, requires_cold_chain: false, unit_cost: 2.5, criticality: "VITAL", base_rate: 1.25 },
  { id: 2, code: "MED-Y", generic_name: "Medicine Y (ORS Formula)", unit: "units", pack_size: 5, moq: 10, shelf_life_days: 180, requires_cold_chain: false, unit_cost: 1.5, criticality: "ESSENTIAL", base_rate: 1.2 },
  { id: 3, code: "MED-Z", generic_name: "Medicine Z (Paracetamol 500mg)", unit: "units", pack_size: 5, moq: 10, shelf_life_days: 180, requires_cold_chain: false, unit_cost: 1.0, criticality: "ESSENTIAL", base_rate: 1.5 },
];

export function addDaysIso(baseIso: string, offsetDays: number): string {
  const [y, m, d] = baseIso.split("-").map(Number);
  const dt = new Date(Date.UTC(y ?? 2026, (m ?? 6) - 1, (d ?? 30) + offsetDays));
  return dt.toISOString().slice(0, 10);
}

export function diffDaysIso(targetIso: string, baseIso: string): number {
  const [y1, m1, d1] = targetIso.split("-").map(Number);
  const [y2, m2, d2] = baseIso.split("-").map(Number);
  const t1 = Date.UTC(y1 ?? 2026, (m1 ?? 6) - 1, d1 ?? 30);
  const t2 = Date.UTC(y2 ?? 2026, (m2 ?? 6) - 1, d2 ?? 30);
  return Math.round((t1 - t2) / 86_400_000);
}

export function haversineRoadDistance(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number,
): { distanceKm: number; etaHours: number } {
  if (Math.abs(lat1 - lat2) < 1e-9 && Math.abs(lon1 - lon2) < 1e-9) {
    return { distanceKm: 0, etaHours: 0 };
  }
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const p1 = toRad(lat1);
  const p2 = toRad(lat2);
  const dphi = toRad(lat2 - lat1);
  const dlmb = toRad(lon2 - lon1);
  const a =
    Math.sin(dphi / 2) ** 2 +
    Math.cos(p1) * Math.cos(p2) * Math.sin(dlmb / 2) ** 2;
  const straightKm = 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(a)));
  const distanceKm = Number((straightKm * 1.3).toFixed(2));
  const etaHours = Number((distanceKm / 40).toFixed(2));
  return { distanceKm, etaHours };
}

function createSeededRng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function classifyStockoutRisk(
  stockoutProb: number | null,
  daysP50: number | null,
  usableStock: number,
  hasHistory: boolean,
): RiskLevel {
  if (usableStock <= 0) return "CRITICAL";
  if (!hasHistory || stockoutProb === null || daysP50 === null) return "UNKNOWN";
  if (daysP50 <= 7 || stockoutProb >= 0.7) return "CRITICAL";
  if (daysP50 <= 14 || stockoutProb >= 0.4) return "HIGH";
  if (daysP50 <= 30 || stockoutProb >= 0.15) return "MEDIUM";
  return "LOW";
}

function formatProbPct(prob: number | null): string {
  if (prob === null) return "unknown";
  if (prob >= 0.995) return ">99%";
  if (prob <= 0.005) return "<1%";
  return `${(prob * 100).toFixed(1)}%`;
}

export interface ScenarioDataset {
  scenarioKey: ScenarioKey;
  asOfDate: string;
  facilities: FacilityItem[];
  medicines: MedicineSpec[];
  batches: BatchRecord[];
  dailyRates: Map<string, number>;
  historyByPair: Map<string, HistoryPoint[]>;
  leadTimes: Map<string, LeadTimeRecord>;
}

export function buildInitialDemoDataset(): ScenarioDataset {
  const specs: Array<[number, number, string, number, number]> = [
    [1, 1, "DEMO-A-X-01", 5, 90],
    [2, 1, "DEMO-B-X-01", 60, 35],
    [2, 1, "DEMO-B-X-02", 40, 150],
    [3, 1, "DEMO-C-X-01", 20, 110],
    [1, 2, "DEMO-A-Y-01", 50, 38],
    [1, 2, "DEMO-A-Y-02", 30, 140],
    [2, 2, "DEMO-B-Y-01", 10, 95],
    [3, 2, "DEMO-C-Y-01", 15, 100],
    [1, 3, "DEMO-A-Z-01", 20, 105],
    [2, 3, "DEMO-B-Z-01", 15, 90],
    [3, 3, "DEMO-C-Z-01", 75, 36],
    [3, 3, "DEMO-C-Z-02", 45, 155],
  ];
  const batches: BatchRecord[] = specs.map(([fid, mid, code, qty, expDays], idx) => ({
    id: idx + 1,
    batch_code: code,
    facility_id: fid,
    medicine_id: mid,
    quantity_on_hand: qty,
    reserved_quantity: 0,
    expiry_date: addDaysIso(AS_OF_DATE, expDays),
    received_date: addDaysIso(AS_OF_DATE, -30),
  }));

  const rates: Array<[number, number, number]> = [
    [1, 1, 1.25],
    [2, 1, 1.0],
    [3, 1, 1.0],
    [1, 2, 0.9],
    [2, 2, 2.0],
    [3, 2, 1.2],
    [1, 3, 1.1],
    [2, 3, 2.5],
    [3, 3, 1.1],
  ];
  const dailyRates = new Map<string, number>();
  const historyByPair = new Map<string, HistoryPoint[]>();
  const leadTimes = new Map<string, LeadTimeRecord>();
  const rng = createSeededRng(42);

  for (const [fid, mid, rate] of rates) {
    const key = `${fid}:${mid}`;
    dailyRates.set(key, rate);
    const pts: HistoryPoint[] = [];
    for (let i = 0; i < 60; i++) {
      const dateStr = addDaysIso(AS_OF_DATE, -(59 - i));
      const seasonal = 1 + 0.08 * Math.sin((2 * Math.PI * (i % 7)) / 7);
      const noise = (rng() - 0.5) * 0.22 * rate;
      pts.push({
        date: dateStr,
        quantity: Number(Math.max(0.15, rate * seasonal + noise).toFixed(2)),
      });
    }
    historyByPair.set(key, pts);
    leadTimes.set(key, {
      facility_id: fid,
      medicine_id: mid,
      mean_lead_time_days: 10.0,
      std_lead_time_days: 2.6,
      on_order_quantity: 0,
    });
  }

  return {
    scenarioKey: "demo",
    asOfDate: AS_OF_DATE,
    facilities: DEMO_FACILITIES,
    medicines: DEMO_MEDICINES,
    batches,
    dailyRates,
    historyByPair,
    leadTimes,
  };
}

export function buildInitialMainDataset(): ScenarioDataset {
  const rng = createSeededRng(142);
  const batches: BatchRecord[] = [];
  const dailyRates = new Map<string, number>();
  const historyByPair = new Map<string, HistoryPoint[]>();
  const leadTimes = new Map<string, LeadTimeRecord>();
  const facScale: Record<string, number> = {
    DISTRICT_HOSPITAL: 1.6,
    CHC: 1.0,
    PHC: 0.55,
  };

  let nextBid = 100;
  for (const fac of MAIN_FACILITIES) {
    const scale = facScale[fac.facility_type] ?? 1.0;
    for (const med of MAIN_MEDICINES) {
      if (med.requires_cold_chain && !fac.has_cold_chain) continue;
      const key = `${fac.id}:${med.id}`;
      const rate = Number(Math.max(0.3, med.base_rate * scale).toFixed(2));
      dailyRates.set(key, rate);

      const isUnknown = fac.id === 10 && (med.id === 29 || med.id === 30);
      const span = isUnknown ? 4 : 60;
      const pts: HistoryPoint[] = [];
      for (let i = 0; i < span; i++) {
        const dateStr = addDaysIso(AS_OF_DATE, -(span - 1 - i));
        const wave = 1 + 0.1 * Math.sin((2 * Math.PI * (i % 7)) / 7);
        const qty = Number(Math.max(0.1, rate * wave + (rng() - 0.5) * 0.25 * rate).toFixed(2));
        pts.push({ date: dateStr, quantity: qty });
      }
      historyByPair.set(key, pts);

      const isTight =
        (fac.facility_type === "PHC" && med.id % 3 === 1) ||
        ((fac.id === 3 || fac.id === 4) && [1, 3, 4, 9].includes(med.id));
      const isSurplus =
        fac.facility_type === "DISTRICT_HOSPITAL" || (fac.id === 6 && med.id % 2 === 1);

      if (isTight) {
        const daysCover = 3.5 + rng() * 3.0;
        batches.push({
          id: nextBid++,
          batch_code: `${fac.code}-${med.code}-B1`,
          facility_id: fac.id,
          medicine_id: med.id,
          quantity_on_hand: Math.max(3, Math.round(rate * daysCover)),
          reserved_quantity: 0,
          expiry_date: addDaysIso(AS_OF_DATE, 85),
          received_date: addDaysIso(AS_OF_DATE, -25),
        });
      } else if (isSurplus) {
        batches.push({
          id: nextBid++,
          batch_code: `${fac.code}-${med.code}-B1`,
          facility_id: fac.id,
          medicine_id: med.id,
          quantity_on_hand: Math.max(20, Math.round(rate * 48)),
          reserved_quantity: 0,
          expiry_date: addDaysIso(AS_OF_DATE, 34),
          received_date: addDaysIso(AS_OF_DATE, -60),
        });
        batches.push({
          id: nextBid++,
          batch_code: `${fac.code}-${med.code}-B2`,
          facility_id: fac.id,
          medicine_id: med.id,
          quantity_on_hand: Math.max(25, Math.round(rate * 40)),
          reserved_quantity: 0,
          expiry_date: addDaysIso(AS_OF_DATE, 150),
          received_date: addDaysIso(AS_OF_DATE, -15),
        });
      } else {
        batches.push({
          id: nextBid++,
          batch_code: `${fac.code}-${med.code}-B1`,
          facility_id: fac.id,
          medicine_id: med.id,
          quantity_on_hand: Math.max(10, Math.round(rate * 24)),
          reserved_quantity: 0,
          expiry_date: addDaysIso(AS_OF_DATE, 110),
          received_date: addDaysIso(AS_OF_DATE, -20),
        });
      }

      if ((fac.id + med.id) % 11 === 0) {
        batches.push({
          id: nextBid++,
          batch_code: `${fac.code}-${med.code}-EXP`,
          facility_id: fac.id,
          medicine_id: med.id,
          quantity_on_hand: Math.max(5, Math.round(rate * 3)),
          reserved_quantity: 0,
          expiry_date: addDaysIso(AS_OF_DATE, -5),
          received_date: addDaysIso(AS_OF_DATE, -120),
        });
      }

      const hasOnOrder = (fac.id + med.id) % 5 === 0;
      leadTimes.set(key, {
        facility_id: fac.id,
        medicine_id: med.id,
        mean_lead_time_days: Number((7 + (fac.id % 4) * 1.2).toFixed(1)),
        std_lead_time_days: 2.0,
        on_order_quantity: hasOnOrder ? Math.round(rate * 10) : 0,
      });
    }
  }

  return {
    scenarioKey: "main",
    asOfDate: AS_OF_DATE,
    facilities: MAIN_FACILITIES,
    medicines: MAIN_MEDICINES,
    batches,
    dailyRates,
    historyByPair,
    leadTimes,
  };
}

export interface EvaluatedScenario {
  stockoutRisks: StockoutRiskItem[];
  stockoutByPair: Map<string, StockoutRiskItem>;
  expiryRisks: ExpiryRiskItem[];
  transferCandidates: Omit<TransferProposalItem, "id">[];
  procurementRecs: ProcurementRecommendationItem[];
  insights: InsightItem[];
  kpis: DashboardKpis;
}

export function evaluateScenario(
  dataset: ScenarioDataset,
  persistedTransfers: TransferProposalItem[],
): EvaluatedScenario {
  const facMap = new Map(dataset.facilities.map((f) => [f.id, f]));
  const medMap = new Map(dataset.medicines.map((m) => [m.id, m]));

  const batchesByPair = new Map<string, BatchRecord[]>();
  for (const b of dataset.batches) {
    const key = `${b.facility_id}:${b.medicine_id}`;
    const list = batchesByPair.get(key) ?? [];
    list.push(b);
    batchesByPair.set(key, list);
  }

  const stockoutRisks: StockoutRiskItem[] = [];
  const stockoutByPair = new Map<string, StockoutRiskItem>();
  const expiryRisks: ExpiryRiskItem[] = [];
  const expiryUnitsByPair = new Map<string, number>();

  for (const fac of dataset.facilities) {
    for (const med of dataset.medicines) {
      const key = `${fac.id}:${med.id}`;
      const rate = dataset.dailyRates.get(key);
      if (rate === undefined) continue;
      const pairBatches = (batchesByPair.get(key) ?? []).slice().sort((a, b) =>
        a.expiry_date.localeCompare(b.expiry_date) || a.id - b.id,
      );
      const history = dataset.historyByPair.get(key) ?? [];
      const hasHistory = history.length >= 14;
      const lt = dataset.leadTimes.get(key) ?? {
        facility_id: fac.id,
        medicine_id: med.id,
        mean_lead_time_days: 10,
        std_lead_time_days: 2,
        on_order_quantity: 0,
      };

      let usableStock = 0;
      let expiredExcluded = 0;
      const usableBatches: BatchRecord[] = [];
      for (const b of pairBatches) {
        const avail = Math.max(0, b.quantity_on_hand - b.reserved_quantity);
        const daysLeft = diffDaysIso(b.expiry_date, dataset.asOfDate);
        if (daysLeft <= 0) {
          expiredExcluded += avail;
          expiryRisks.push({
            batch_id: b.id,
            batch_code: b.batch_code,
            facility_id: fac.id,
            facility_name: fac.name,
            medicine_id: med.id,
            medicine_name: med.generic_name,
            unit: med.unit,
            usable_quantity: 0,
            expiry_date: b.expiry_date,
            days_to_expiry: daysLeft,
            projected_consumed_before_expiry: 0,
            units_at_risk: avail,
            cost_at_risk: Number((avail * med.unit_cost).toFixed(2)),
            recommended_action: "FLAG_FOR_DISPOSAL",
          });
        } else if (avail > 0) {
          usableStock += avail;
          usableBatches.push(b);
        }
      }

      const safetyStock = hasHistory
        ? Number((rate * 3.6).toFixed(1))
        : 0;
      const rawDaysP50 = hasHistory && rate > 0 ? Number((usableStock / rate).toFixed(1)) : null;
      const censoredP50 = rawDaysP50 !== null && rawDaysP50 > 60;
      const daysP50 = rawDaysP50 === null ? null : censoredP50 ? null : rawDaysP50;
      const daysP10 = daysP50 === null ? null : Number(Math.max(0.5, daysP50 * 0.85).toFixed(1));
      const daysP90 = daysP50 === null ? null : Number(Math.min(60, daysP50 * 1.15).toFixed(1));

      let prob: number | null = null;
      if (hasHistory) {
        if (usableStock <= 0) prob = 1.0;
        else if (rawDaysP50 !== null) {
          const ratio = rawDaysP50 / lt.mean_lead_time_days;
          if (ratio <= 0.45) prob = 0.98;
          else if (ratio <= 0.7) prob = 0.84;
          else if (ratio <= 1.0) prob = 0.56;
          else if (ratio <= 1.4) prob = 0.22;
          else if (ratio <= 2.0) prob = 0.06;
          else prob = 0.0;
        }
      }

      const riskLevel = classifyStockoutRisk(prob, daysP50 ?? (censoredP50 ? 61 : null), usableStock, hasHistory);
      const label = !hasHistory
        ? "Unknown (insufficient consumption history)"
        : usableStock <= 0
          ? "0.0 days (out of stock)"
          : censoredP50
            ? "No stockout within 60-day horizon"
            : `${daysP50?.toFixed(1)} days`;

      const item: StockoutRiskItem = {
        facility_id: fac.id,
        facility_code: fac.code,
        facility_name: fac.name,
        medicine_id: med.id,
        medicine_code: med.code,
        medicine_name: med.generic_name,
        unit: med.unit,
        usable_stock: usableStock,
        expired_stock_excluded: expiredExcluded,
        safety_stock: safetyStock,
        daily_demand_p50: rate,
        demand_trend_pct: 1.8,
        days_to_stockout_p10: daysP10,
        days_to_stockout_p50: daysP50,
        days_to_stockout_p90: daysP90,
        censored_p10: censoredP50,
        censored_p50: censoredP50,
        censored_p90: censoredP50,
        horizon_days: 60,
        days_to_stockout_label: label,
        stockout_probability: prob,
        risk_level: riskLevel,
        forecast_method: !hasHistory
          ? "INSUFFICIENT_HISTORY"
          : med.id >= 26
            ? "CROSTON_SBA"
            : "HOLT_WINTERS_DAMPED",
        confidence: !hasHistory ? "LOW" : "HIGH",
        data_quality_flags: !hasHistory ? ["INSUFFICIENT_HISTORY"] : [],
      };
      stockoutRisks.push(item);
      stockoutByPair.set(key, item);

      // Simulate FEFO batch consumption for usable batches
      let remDays = 0;
      const donorKeep = Math.ceil(rate * 30 + safetyStock);
      const donorHasSurplus = usableStock > donorKeep;
      for (const b of usableBatches) {
        const avail = Math.max(0, b.quantity_on_hand - b.reserved_quantity);
        const daysLeft = diffDaysIso(b.expiry_date, dataset.asOfDate);
        const effectiveWindow = Math.max(0, daysLeft - remDays);
        const consumed = hasHistory ? Math.min(avail, Number((effectiveWindow * rate).toFixed(2))) : 0;
        remDays += rate > 0 ? consumed / rate : 0;
        const unitsAtRisk = Math.max(0, Math.ceil(avail - consumed - 1e-6));
        const costAtRisk = Number((unitsAtRisk * med.unit_cost).toFixed(2));
        let action = "NO_ACTION";
        if (unitsAtRisk > 0) {
          if (daysLeft < 7) action = "FLAG_FOR_DISPOSAL";
          else if (donorHasSurplus && daysLeft >= 15) action = "REDISTRIBUTE";
          else if (daysLeft <= 45) action = "PRIORITISE_USE";
          else action = "REDUCE_NEXT_ORDER";
        }
        expiryRisks.push({
          batch_id: b.id,
          batch_code: b.batch_code,
          facility_id: fac.id,
          facility_name: fac.name,
          medicine_id: med.id,
          medicine_name: med.generic_name,
          unit: med.unit,
          usable_quantity: avail,
          expiry_date: b.expiry_date,
          days_to_expiry: daysLeft,
          projected_consumed_before_expiry: consumed,
          units_at_risk: unitsAtRisk,
          cost_at_risk: costAtRisk,
          recommended_action: action,
        });
        if (daysLeft > 0 && unitsAtRisk > 0) {
          expiryUnitsByPair.set(key, (expiryUnitsByPair.get(key) ?? 0) + unitsAtRisk);
        }
      }
    }
  }

  // Build constrained transfer candidates (shortage CRITICAL/HIGH receivers matched with surplus donors)
  const transferCandidates: Omit<TransferProposalItem, "id">[] = [];
  const shortageItems = stockoutRisks
    .filter((r) => r.risk_level === "CRITICAL" || r.risk_level === "HIGH")
    .sort((a, b) => (a.days_to_stockout_p50 ?? 999) - (b.days_to_stockout_p50 ?? 999));

  const usedDonorBatchQty = new Map<number, number>();

  for (const recRisk of shortageItems) {
    const recFac = facMap.get(recRisk.facility_id);
    const med = medMap.get(recRisk.medicine_id);
    if (!recFac || !med) continue;

    const targetCover = Math.ceil(recRisk.daily_demand_p50 * 24 + recRisk.safety_stock);
    const deficit = Math.max(0, targetCover - recRisk.usable_stock);
    if (deficit <= 0) continue;

    // Look for a donor facility with surplus of the same medicine
    for (const donorFac of dataset.facilities) {
      if (donorFac.id === recFac.id) continue;
      const donorKey = `${donorFac.id}:${med.id}`;
      const donorRisk = stockoutByPair.get(donorKey);
      if (!donorRisk) continue;
      const donorKeep = Math.ceil(donorRisk.daily_demand_p50 * 30 + donorRisk.safety_stock);
      const surplus = donorRisk.usable_stock - donorKeep;
      if (surplus <= 0) continue;

      const donorBatches = (batchesByPair.get(donorKey) ?? [])
        .filter((b) => diffDaysIso(b.expiry_date, dataset.asOfDate) >= 16)
        .sort((a, b) => a.expiry_date.localeCompare(b.expiry_date));

      const chosenBatch = donorBatches[0];
      if (!chosenBatch) continue;
      const alreadyUsed = usedDonorBatchQty.get(chosenBatch.id) ?? 0;
      const batchAvail = Math.max(
        0,
        chosenBatch.quantity_on_hand - chosenBatch.reserved_quantity - alreadyUsed,
      );
      const qty = Math.min(deficit, surplus, batchAvail, donorFac.vehicle_capacity_units);
      if (qty < 5) continue;

      usedDonorBatchQty.set(chosenBatch.id, alreadyUsed + qty);
      const { distanceKm, etaHours } = haversineRoadDistance(
        donorFac.latitude,
        donorFac.longitude,
        recFac.latitude,
        recFac.longitude,
      );
      const shelfOnArrival = Math.max(
        14,
        diffDaysIso(chosenBatch.expiry_date, dataset.asOfDate) - Math.ceil(etaHours / 24),
      );
      const donorExpRisk = expiryUnitsByPair.get(donorKey) ?? 0;
      const rescued = Math.min(qty, donorExpRisk);
      const costSaved = Number((rescued * med.unit_cost).toFixed(2));
      const estTransportCost = Number((12 + distanceKm * 0.45 + qty * 0.05).toFixed(2));

      const probBefore = recRisk.stockout_probability ?? 0.9;
      const probAfter = 0.0;
      const riskAfter: RiskLevel = "LOW";

      const actionSummary = `Approve transfer of ${qty} ${med.unit} (${chosenBatch.batch_code}) from ${donorFac.name} to ${recFac.name} (${distanceKm.toFixed(1)} km, ETA ${etaHours.toFixed(1)} h): est. stockout prob. ${formatProbPct(probBefore)} -> ${formatProbPct(probAfter)}, rescuing ${rescued} expiring units ($${costSaved.toFixed(2)}).`;
      const evidence: EvidenceItem = {
        headline: `Transfer ${qty} ${med.unit} of ${med.generic_name} from ${donorFac.name} to ${recFac.name}`,
        narrative: `${recFac.name} holds ${recRisk.usable_stock} usable ${med.unit} of ${med.generic_name} against ${recRisk.daily_demand_p50.toFixed(2)} ${med.unit}/day demand, giving ${recRisk.days_to_stockout_label} and ${formatProbPct(probBefore)} est. stockout prob. (${recRisk.risk_level}). ${donorFac.name} has ${donorExpRisk} units at expiry risk; transferring ${qty} ${med.unit} lowers est. prob. to ${formatProbPct(probAfter)} (${riskAfter}) and avoids ${rescued} wasted units ($${costSaved.toFixed(2)}).`,
        usable_stock: recRisk.usable_stock,
        daily_demand_p50: recRisk.daily_demand_p50,
        demand_trend_pct: recRisk.demand_trend_pct,
        lead_time_mean_days: 10,
        safety_stock: recRisk.safety_stock,
        days_to_stockout_p50: recRisk.days_to_stockout_p50,
        days_to_stockout_label: recRisk.days_to_stockout_label,
        stockout_prob_before: probBefore,
        stockout_prob_after: probAfter,
        expiry_units_at_risk: donorExpRisk,
        expiry_units_saved: rescued,
        wastage_cost_saved: costSaved,
        affected_facilities: [donorFac.name, recFac.name],
        ranked_actions: [
          {
            rank: 1,
            action_type: "APPROVE_TRANSFER",
            summary: actionSummary,
            risk_before: recRisk.risk_level,
            risk_after: riskAfter,
            stockout_prob_before: probBefore,
            stockout_prob_after: probAfter,
            expiry_units_saved: rescued,
            wastage_cost_saved: costSaved,
          },
        ],
        confidence: "HIGH",
        assumptions: [
          "FEFO dispensing of non-expired usable stock over a 60-day analysis horizon.",
          "Road transit estimated at 40 km/h (haversine x 1.3) plus 0.5-day dispatch buffer.",
          "Human approval is required before execution.",
        ],
        data_quality_warnings: [],
      };

      transferCandidates.push({
        scenario_key: dataset.scenarioKey,
        from_facility_id: donorFac.id,
        from_facility_name: donorFac.name,
        to_facility_id: recFac.id,
        to_facility_name: recFac.name,
        medicine_id: med.id,
        medicine_name: med.generic_name,
        unit: med.unit,
        batch_id: chosenBatch.id,
        batch_code: chosenBatch.batch_code,
        quantity: qty,
        distance_km: distanceKm,
        eta_hours: etaHours,
        remaining_shelf_life_on_arrival_days: shelfOnArrival,
        estimated_cost: estTransportCost,
        risk_before: recRisk.risk_level,
        risk_after: riskAfter,
        stockout_prob_before: probBefore,
        stockout_prob_after: probAfter,
        expiry_units_rescued: rescued,
        status: "PROPOSED",
        proposal_source: "OPTIMIZER",
        expires_on_date: addDaysIso(dataset.asOfDate, 3),
        requested_by_user_id: 1,
        requested_by_username: "system_optimizer",
        decided_by_user_id: null,
        decided_by_username: null,
        decision_note: null,
        version: 1,
        created_at_utc: "2026-06-30T00:00:00Z",
        updated_at_utc: "2026-06-30T00:00:00Z",
        evidence,
      });
      break;
    }
  }

  // Approved inbound transfers reduce procurement need
  const approvedInboundByPair = new Map<string, number>();
  for (const tr of persistedTransfers) {
    if (tr.status === "APPROVED") {
      const k = `${tr.to_facility_id}:${tr.medicine_id}`;
      approvedInboundByPair.set(k, (approvedInboundByPair.get(k) ?? 0) + tr.quantity);
    }
  }

  const procurementRecs: ProcurementRecommendationItem[] = [];
  for (const risk of stockoutRisks) {
    if (risk.forecast_method === "INSUFFICIENT_HISTORY") continue;
    const fac = facMap.get(risk.facility_id);
    const med = medMap.get(risk.medicine_id);
    if (!fac || !med) continue;
    const key = `${fac.id}:${med.id}`;
    const lt = dataset.leadTimes.get(key);
    const meanLt = lt?.mean_lead_time_days ?? 10;
    const onOrder = lt?.on_order_quantity ?? 0;
    const approvedIn = approvedInboundByPair.get(key) ?? 0;

    const rop = Number((risk.daily_demand_p50 * meanLt + risk.safety_stock).toFixed(2));
    const target = Number((rop + 30 * risk.daily_demand_p50).toFixed(2));
    const netPos = risk.usable_stock + onOrder + approvedIn;
    if (netPos > rop || target <= netPos) continue;

    const rawNeed = Math.max(med.moq, target - netPos);
    const recQty = Math.ceil(rawNeed / med.pack_size) * med.pack_size;
    const daysWait =
      risk.days_to_stockout_p50 !== null
        ? Math.max(0, Math.floor(risk.days_to_stockout_p50 - meanLt))
        : 0;
    const orderBy = addDaysIso(dataset.asOfDate, daysWait);
    const estCost = Number((recQty * med.unit_cost).toFixed(2));
    const reason = `Net stock (${netPos}) is below reorder point (${rop.toFixed(1)}) after ${approvedIn} approved inbound transfer units.`;

    const procEvidence: EvidenceItem = {
      headline: `Procure ${recQty} ${med.unit} of ${med.generic_name} for ${fac.name} by ${orderBy}`,
      narrative: `After ${approvedIn} approved inbound transfer units and ${onOrder} on-order, ${fac.name} net stock is ${netPos} ${med.unit}, below reorder point ${rop.toFixed(1)} (safety stock ${risk.safety_stock.toFixed(1)}, lead time ${meanLt.toFixed(1)}d). Ordering ${recQty} ${med.unit} (est. $${estCost.toFixed(2)}) by ${orderBy} restores coverage within MOQ (${med.moq}) and pack size (${med.pack_size}).`,
      usable_stock: risk.usable_stock,
      daily_demand_p50: risk.daily_demand_p50,
      demand_trend_pct: risk.demand_trend_pct,
      lead_time_mean_days: meanLt,
      safety_stock: risk.safety_stock,
      days_to_stockout_p50: risk.days_to_stockout_p50,
      days_to_stockout_label: risk.days_to_stockout_label,
      stockout_prob_before: risk.stockout_probability,
      stockout_prob_after: 0.05,
      expiry_units_at_risk: 0,
      expiry_units_saved: 0,
      wastage_cost_saved: 0,
      affected_facilities: [fac.name],
      ranked_actions: [
        {
          rank: 1,
          action_type: "APPROVE_PROCUREMENT",
          summary: `Order ${recQty} ${med.unit} by ${orderBy} ($${estCost.toFixed(2)}).`,
          risk_before: risk.risk_level,
          risk_after: "LOW",
          stockout_prob_before: risk.stockout_probability,
          stockout_prob_after: 0.05,
          expiry_units_saved: 0,
          wastage_cost_saved: 0,
        },
      ],
      confidence: risk.confidence,
      assumptions: [
        "FEFO dispensing of non-expired usable stock over a 60-day analysis horizon.",
        "Human approval is required before execution.",
      ],
      data_quality_warnings: risk.data_quality_flags,
    };

    procurementRecs.push({
      facility_id: fac.id,
      facility_name: fac.name,
      medicine_id: med.id,
      medicine_name: med.generic_name,
      unit: med.unit,
      recommended_quantity: recQty,
      reorder_point: rop,
      target_stock_level: target,
      net_stock_position: netPos,
      approved_inbound_transfers: approvedIn,
      on_order_quantity: onOrder,
      order_by_date: orderBy,
      urgency: risk.risk_level,
      estimated_cost: estCost,
      capped_by_shelf_life: false,
      capped_by_storage: false,
      reason,
      evidence: procEvidence,
    });
  }

  procurementRecs.sort((a, b) => a.order_by_date.localeCompare(b.order_by_date));

  // Build ranked Decision Insights
  const insights: InsightItem[] = [];
  const weightMap: Record<RiskLevel, number> = {
    CRITICAL: 100,
    HIGH: 70,
    UNKNOWN: 50,
    MEDIUM: 30,
    LOW: 5,
  };

  for (const risk of stockoutRisks) {
    const key = `${risk.facility_id}:${risk.medicine_id}`;
    const expUnits = expiryUnitsByPair.get(key) ?? 0;
    const matchingTransfer = transferCandidates.find(
      (tc) => tc.to_facility_id === risk.facility_id && tc.medicine_id === risk.medicine_id,
    );
    const matchingProc = procurementRecs.find(
      (pr) => pr.facility_id === risk.facility_id && pr.medicine_id === risk.medicine_id,
    );
    if (risk.risk_level === "LOW" && expUnits === 0 && !matchingProc) continue;

    const actions: RankedActionItem[] = [];
    if (matchingTransfer) {
      actions.push(...matchingTransfer.evidence.ranked_actions);
    }
    if (matchingProc) {
      for (const act of matchingProc.evidence.ranked_actions) {
        actions.push({ ...act, rank: actions.length + 1 });
      }
    }

    const score = Number(
      (
        weightMap[risk.risk_level] +
        (risk.stockout_probability ?? 0) * 20 +
        Math.min(25, expUnits * 0.2)
      ).toFixed(2),
    );
    const lt = dataset.leadTimes.get(key)?.mean_lead_time_days ?? 10;
    const savedUnits = actions.reduce((acc, a) => acc + a.expiry_units_saved, 0);
    const savedCost = Number(actions.reduce((acc, a) => acc + a.wastage_cost_saved, 0).toFixed(2));

    const evidence: EvidenceItem = {
      headline: `${risk.risk_level} stockout risk: ${risk.medicine_name} at ${risk.facility_name}`,
      narrative:
        risk.risk_level === "UNKNOWN"
          ? `${risk.facility_name} holds ${risk.usable_stock} usable ${risk.unit} of ${risk.medicine_name}, but only 4 observed days exist; risk is UNKNOWN until at least 14 days of history are recorded.`
          : `${risk.facility_name} holds ${risk.usable_stock} usable ${risk.unit} (${risk.expired_stock_excluded} expired excluded) with demand ${risk.daily_demand_p50.toFixed(2)} ${risk.unit}/day (lead time ${lt.toFixed(1)}d, safety stock ${risk.safety_stock.toFixed(1)}). Depletion is ${risk.days_to_stockout_label} with ${formatProbPct(risk.stockout_probability)} estimated stockout probability before replenishment (${risk.risk_level}).`,
      usable_stock: risk.usable_stock,
      daily_demand_p50: risk.daily_demand_p50,
      demand_trend_pct: risk.demand_trend_pct,
      lead_time_mean_days: lt,
      safety_stock: risk.safety_stock,
      days_to_stockout_p50: risk.days_to_stockout_p50,
      days_to_stockout_label: risk.days_to_stockout_label,
      stockout_prob_before: risk.stockout_probability,
      stockout_prob_after: actions[0]?.stockout_prob_after ?? null,
      expiry_units_at_risk: expUnits,
      expiry_units_saved: savedUnits,
      wastage_cost_saved: savedCost,
      affected_facilities: [risk.facility_name],
      ranked_actions: actions,
      confidence: risk.confidence,
      assumptions: [
        "FEFO dispensing of non-expired usable stock over a 60-day analysis horizon.",
        "Road transit estimated at 40 km/h (haversine x 1.3) plus 0.5-day dispatch buffer.",
        "Human approval is required before execution.",
      ],
      data_quality_warnings: risk.data_quality_flags,
    };

    insights.push({
      facility_id: risk.facility_id,
      medicine_id: risk.medicine_id,
      facility_name: risk.facility_name,
      medicine_name: risk.medicine_name,
      risk_level: risk.risk_level,
      priority_score: score,
      evidence,
    });
  }

  insights.sort(
    (a, b) =>
      b.priority_score - a.priority_score ||
      a.facility_id - b.facility_id ||
      a.medicine_id - b.medicine_id,
  );

  // Aggregate KPIs
  const riskCounts: Record<string, number> = {
    CRITICAL: 0,
    HIGH: 0,
    MEDIUM: 0,
    LOW: 0,
    UNKNOWN: 0,
  };
  for (const r of stockoutRisks) {
    riskCounts[r.risk_level] = (riskCounts[r.risk_level] ?? 0) + 1;
  }

  const usableExpiry = expiryRisks.filter((e) => e.days_to_expiry > 0);
  const unitsAtExpiryRisk = usableExpiry.reduce((s, e) => s + e.units_at_risk, 0);
  const costAtExpiryRisk = Number(
    usableExpiry.reduce((s, e) => s + e.cost_at_risk, 0).toFixed(2),
  );

  const realized = persistedTransfers.filter(
    (t) => t.status === "APPROVED" || t.status === "COMPLETED",
  );
  const proposed = persistedTransfers.filter((t) => t.status === "PROPOSED");

  const wastageAvoidedUnits = realized.reduce((s, t) => s + t.expiry_units_rescued, 0);
  const wastageAvoidedCost = Number(
    realized
      .reduce((s, t) => {
        const unitCost = medMap.get(t.medicine_id)?.unit_cost ?? 1;
        return s + t.expiry_units_rescued * unitCost;
      }, 0)
      .toFixed(2),
  );
  const stockoutsPrevented = new Set(
    realized
      .filter(
        (t) =>
          (t.risk_before === "CRITICAL" || t.risk_before === "HIGH") &&
          (t.risk_after === "LOW" || t.risk_after === "MEDIUM"),
      )
      .map((t) => `${t.to_facility_id}:${t.medicine_id}`),
  ).size;

  const potentialSource = proposed.length > 0 ? proposed : transferCandidates;
  const potentialWastageUnits = potentialSource.reduce((s, t) => s + t.expiry_units_rescued, 0);
  const potentialWastageCost = Number(
    potentialSource
      .reduce((s, t) => {
        const unitCost = medMap.get(t.medicine_id)?.unit_cost ?? 1;
        return s + t.expiry_units_rescued * unitCost;
      }, 0)
      .toFixed(2),
  );
  const potentialPrevented = new Set(
    potentialSource
      .filter(
        (t) =>
          (t.risk_before === "CRITICAL" || t.risk_before === "HIGH") &&
          (t.risk_after === "LOW" || t.risk_after === "MEDIUM"),
      )
      .map((t) => `${t.to_facility_id}:${t.medicine_id}`),
  ).size;

  const kpis: DashboardKpis = {
    medicines_at_risk: (riskCounts.CRITICAL ?? 0) + (riskCounts.HIGH ?? 0),
    unknown_risk_items: riskCounts.UNKNOWN ?? 0,
    units_at_expiry_risk: unitsAtExpiryRisk,
    cost_at_expiry_risk: costAtExpiryRisk,
    wastage_avoided_units: wastageAvoidedUnits,
    wastage_avoided_cost: wastageAvoidedCost,
    potential_wastage_avoided_units: potentialWastageUnits,
    potential_wastage_avoided_cost: potentialWastageCost,
    stockouts_prevented: stockoutsPrevented,
    potential_stockouts_prevented: potentialPrevented,
    risk_counts: riskCounts,
  };

  return {
    stockoutRisks,
    stockoutByPair,
    expiryRisks,
    transferCandidates,
    procurementRecs,
    insights,
    kpis,
  };
}

export function buildProjectionResponse(
  dataset: ScenarioDataset,
  evaluated: EvaluatedScenario,
  facilityId: number,
  medicineId: number,
): StockoutProjectionResponse | null {
  const key = `${facilityId}:${medicineId}`;
  const summary = evaluated.stockoutByPair.get(key);
  if (!summary) return null;

  const history = dataset.historyByPair.get(key) ?? [];
  const rate = summary.daily_demand_p50;
  const projection: ProjectionPoint[] = [];
  let remStock = summary.usable_stock;
  for (let i = 1; i <= 60; i++) {
    const date = addDaysIso(dataset.asOfDate, i);
    const p50 = Number(rate.toFixed(2));
    const p10 = Number(Math.max(0.1, rate * 0.82).toFixed(2));
    const p90 = Number((rate * 1.18).toFixed(2));
    remStock = Number(Math.max(0, remStock - p50).toFixed(2));
    projection.push({
      date,
      demand_p10: p10,
      demand_p50: p50,
      demand_p90: p90,
      projected_usable_stock: remStock,
    });
  }

  const insight = evaluated.insights.find(
    (ins) => ins.facility_id === facilityId && ins.medicine_id === medicineId,
  );
  const evidence: EvidenceItem = insight?.evidence ?? {
    headline: `${summary.risk_level} stockout risk: ${summary.medicine_name} at ${summary.facility_name}`,
    narrative: `${summary.facility_name} holds ${summary.usable_stock} usable ${summary.unit} with ${summary.daily_demand_p50.toFixed(2)} ${summary.unit}/day demand (${summary.days_to_stockout_label}).`,
    usable_stock: summary.usable_stock,
    daily_demand_p50: summary.daily_demand_p50,
    demand_trend_pct: summary.demand_trend_pct,
    lead_time_mean_days: 10,
    safety_stock: summary.safety_stock,
    days_to_stockout_p50: summary.days_to_stockout_p50,
    days_to_stockout_label: summary.days_to_stockout_label,
    stockout_prob_before: summary.stockout_probability,
    stockout_prob_after: null,
    expiry_units_at_risk: 0,
    expiry_units_saved: 0,
    wastage_cost_saved: 0,
    affected_facilities: [summary.facility_name],
    ranked_actions: [],
    confidence: summary.confidence,
    assumptions: ["FEFO dispensing over a 60-day analysis horizon."],
    data_quality_warnings: summary.data_quality_flags,
  };

  return {
    as_of_date: dataset.asOfDate,
    summary,
    history,
    projection,
    evidence,
  };
}

export function paginate<T>(items: T[], page: number, pageSize: number): PaginatedResponse<T> {
  const safePage = Math.max(1, page);
  const safeSize = Math.max(1, Math.min(100, pageSize));
  const start = (safePage - 1) * safeSize;
  return {
    items: items.slice(start, start + safeSize),
    total: items.length,
    page: safePage,
    page_size: safeSize,
  };
}

export const SEEDED_USERS: Record<string, UserProfile> = {
  officer_1: {
    id: 2,
    username: "officer_1",
    role: "supply_officer",
    facility_id: null,
    csrf_token: "medflow-csrf-token-officer1",
  },
  officer_2: {
    id: 3,
    username: "officer_2",
    role: "supply_officer",
    facility_id: null,
    csrf_token: "medflow-csrf-token-officer2",
  },
  manager_a: {
    id: 4,
    username: "manager_a",
    role: "facility_manager",
    facility_id: 1,
    csrf_token: "medflow-csrf-token-managera",
  },
  viewer_1: {
    id: 5,
    username: "viewer_1",
    role: "viewer",
    facility_id: null,
    csrf_token: "medflow-csrf-token-viewer1",
  },
};

export class MedFlowState {
  mainDataset: ScenarioDataset;
  demoDataset: ScenarioDataset;
  transfers: TransferProposalItem[] = [];
  procurements: ProcurementProposalItem[] = [];
  auditLogs: AuditLogItem[] = [];
  currentUser: UserProfile | null = SEEDED_USERS.officer_1 ?? null;
  private nextTransferId = 101;
  private nextProcurementId = 201;
  private nextAuditId = 1;

  constructor() {
    this.mainDataset = buildInitialMainDataset();
    this.demoDataset = buildInitialDemoDataset();
    // Seed initial optimizer proposals for main scenario so the queue is populated out of the box
    this.generateTransfers("main", SEEDED_USERS.officer_1!);
    this.recordAudit(
      SEEDED_USERS.officer_1!,
      "SYSTEM_SEED",
      "scenario",
      "main+demo",
      "SUCCESS",
      { as_of_date: AS_OF_DATE, facilities: 10, medicines: 30 },
    );
  }

  getDataset(scenario: ScenarioKey): ScenarioDataset {
    return scenario === "demo" ? this.demoDataset : this.mainDataset;
  }

  getTransfersForScenario(scenario: ScenarioKey): TransferProposalItem[] {
    return this.transfers.filter((t) => t.scenario_key === scenario);
  }

  getEvaluated(scenario: ScenarioKey): EvaluatedScenario {
    return evaluateScenario(this.getDataset(scenario), this.getTransfersForScenario(scenario));
  }

  recordAudit(
    actor: UserProfile | null,
    action: string,
    resourceType: string,
    resourceId: string,
    outcome: string,
    detail: Record<string, unknown> = {},
  ): void {
    const id = this.nextAuditId++;
    this.auditLogs.unshift({
      id,
      timestamp_utc: new Date().toISOString(),
      correlation_id: `corr-${String(id).padStart(6, "0")}`,
      actor_user_id: actor?.id ?? null,
      actor_username: actor?.username ?? "anonymous",
      actor_role: actor?.role ?? "anonymous",
      action,
      resource_type: resourceType,
      resource_id: resourceId,
      outcome,
      detail,
    });
  }

  getDashboard(scenario: ScenarioKey): DashboardResponse {
    const dataset = this.getDataset(scenario);
    const ev = this.getEvaluated(scenario);
    const rankOrder: Record<RiskLevel, number> = {
      CRITICAL: 0,
      HIGH: 1,
      UNKNOWN: 2,
      MEDIUM: 3,
      LOW: 4,
    };
    const topRisks = ev.stockoutRisks
      .slice()
      .sort(
        (a, b) =>
          rankOrder[a.risk_level] - rankOrder[b.risk_level] ||
          (a.days_to_stockout_p50 ?? 9999) - (b.days_to_stockout_p50 ?? 9999) ||
          (b.stockout_probability ?? 0) - (a.stockout_probability ?? 0),
      )
      .slice(0, 10);
    return {
      scenario_key: scenario,
      as_of_date: dataset.asOfDate,
      kpis: ev.kpis,
      top_risks: topRisks,
      top_insights: ev.insights.slice(0, 5),
    };
  }

  generateTransfers(scenario: ScenarioKey, actor: UserProfile): GenerateProposalsResponse {
    const ev = this.getEvaluated(scenario);
    const existingActive = this.transfers.filter(
      (t) =>
        t.scenario_key === scenario && (t.status === "PROPOSED" || t.status === "APPROVED"),
    );
    let createdCount = 0;
    let skippedDuplicates = 0;
    const created: TransferProposalItem[] = [];

    for (const cand of ev.transferCandidates) {
      const dup = existingActive.some(
        (e) =>
          e.from_facility_id === cand.from_facility_id &&
          e.to_facility_id === cand.to_facility_id &&
          e.medicine_id === cand.medicine_id &&
          e.batch_id === cand.batch_id,
      );
      if (dup) {
        skippedDuplicates++;
        continue;
      }
      const item: TransferProposalItem = {
        ...cand,
        id: this.nextTransferId++,
      };
      this.transfers.unshift(item);
      created.push(item);
      createdCount++;
    }

    this.recordAudit(actor, "REDISTRIBUTION_GENERATED", "scenario", scenario, "SUCCESS", {
      created_count: createdCount,
      skipped_duplicates: skippedDuplicates,
    });

    return {
      created_count: createdCount,
      skipped_duplicates: skippedDuplicates,
      expired_swept: 0,
      proposals: created,
    };
  }

  decideTransfer(
    id: number,
    action: "approve" | "reject" | "complete",
    note: string,
    actor: UserProfile,
  ): TransferProposalItem | null {
    const proposal = this.transfers.find((t) => t.id === id);
    if (!proposal) return null;

    if (action === "approve") {
      proposal.status = "APPROVED";
      proposal.decided_by_user_id = actor.id;
      proposal.decided_by_username = actor.username;
      proposal.decision_note = note || "Approved after constraint verification";
      proposal.version += 1;
      proposal.updated_at_utc = new Date().toISOString();
      this.recordAudit(actor, "TRANSFER_APPROVED", "transfer_proposal", String(id), "SUCCESS", {
        quantity: proposal.quantity,
        batch_code: proposal.batch_code,
      });
    } else if (action === "reject") {
      proposal.status = "REJECTED";
      proposal.decided_by_user_id = actor.id;
      proposal.decided_by_username = actor.username;
      proposal.decision_note = note;
      proposal.version += 1;
      proposal.updated_at_utc = new Date().toISOString();
      this.recordAudit(actor, "TRANSFER_REJECTED", "transfer_proposal", String(id), "SUCCESS", {
        reason: note,
      });
    } else if (action === "complete") {
      proposal.status = "COMPLETED";
      proposal.decided_by_user_id = actor.id;
      proposal.decided_by_username = actor.username;
      proposal.decision_note = note || "Simulated transfer completed";
      proposal.version += 1;
      proposal.updated_at_utc = new Date().toISOString();

      // Mutate batch inventory in scenario dataset
      const dataset = this.getDataset(proposal.scenario_key as ScenarioKey);
      const srcBatch = dataset.batches.find((b) => b.id === proposal.batch_id);
      if (srcBatch) {
        srcBatch.quantity_on_hand = Math.max(0, srcBatch.quantity_on_hand - proposal.quantity);
        dataset.batches.push({
          id: dataset.batches.length + 5000 + id,
          batch_code: `${srcBatch.batch_code}-TR${id}`,
          facility_id: proposal.to_facility_id,
          medicine_id: proposal.medicine_id,
          quantity_on_hand: proposal.quantity,
          reserved_quantity: 0,
          expiry_date: srcBatch.expiry_date,
          received_date: dataset.asOfDate,
        });
      }
      this.recordAudit(actor, "TRANSFER_COMPLETED", "transfer_proposal", String(id), "SUCCESS", {
        quantity: proposal.quantity,
      });
    }
    return proposal;
  }

  createProcurement(
    scenario: ScenarioKey,
    facilityId: number,
    medicineId: number,
    actor: UserProfile,
  ): ProcurementProposalItem | null {
    const ev = this.getEvaluated(scenario);
    const rec = ev.procurementRecs.find(
      (r) => r.facility_id === facilityId && r.medicine_id === medicineId,
    );
    const dataset = this.getDataset(scenario);
    const fac = dataset.facilities.find((f) => f.id === facilityId);
    const med = dataset.medicines.find((m) => m.id === medicineId);
    if (!fac || !med) return null;

    const item: ProcurementProposalItem = {
      id: this.nextProcurementId++,
      scenario_key: scenario,
      facility_id: fac.id,
      facility_name: fac.name,
      medicine_id: med.id,
      medicine_name: med.generic_name,
      unit: med.unit,
      recommended_quantity: rec?.recommended_quantity ?? med.moq,
      reorder_point: rec?.reorder_point ?? 20,
      target_stock_level: rec?.target_stock_level ?? 60,
      order_by_date: rec?.order_by_date ?? dataset.asOfDate,
      urgency: rec?.urgency ?? "HIGH",
      estimated_cost: rec?.estimated_cost ?? Number((med.moq * med.unit_cost).toFixed(2)),
      status: "PROPOSED",
      proposal_source: "HUMAN",
      expires_on_date: addDaysIso(dataset.asOfDate, 7),
      requested_by_user_id: actor.id,
      requested_by_username: actor.username,
      decided_by_user_id: null,
      decided_by_username: null,
      decision_note: null,
      version: 1,
      created_at_utc: new Date().toISOString(),
      updated_at_utc: new Date().toISOString(),
      evidence: rec?.evidence ?? {
        headline: `Procure ${med.moq} ${med.unit} of ${med.generic_name} for ${fac.name}`,
        narrative: `Order ${med.moq} ${med.unit} to restore safety stock coverage.`,
        usable_stock: 0,
        daily_demand_p50: med.base_rate,
        demand_trend_pct: 1.5,
        lead_time_mean_days: 10,
        safety_stock: 10,
        days_to_stockout_p50: 5,
        days_to_stockout_label: "5.0 days",
        stockout_prob_before: 0.85,
        stockout_prob_after: 0.05,
        expiry_units_at_risk: 0,
        expiry_units_saved: 0,
        wastage_cost_saved: 0,
        affected_facilities: [fac.name],
        ranked_actions: [],
        confidence: "HIGH",
        assumptions: ["FEFO dispensing over a 60-day analysis horizon."],
        data_quality_warnings: [],
      },
    };
    this.procurements.unshift(item);
    this.recordAudit(
      actor,
      "PROCUREMENT_PROPOSED",
      "procurement_proposal",
      String(item.id),
      "SUCCESS",
      { facility_id: facilityId, medicine_id: medicineId, quantity: item.recommended_quantity },
    );
    return item;
  }

  decideProcurement(
    id: number,
    action: "approve" | "reject",
    note: string,
    actor: UserProfile,
  ): ProcurementProposalItem | null {
    const proposal = this.procurements.find((p) => p.id === id);
    if (!proposal) return null;
    proposal.status = action === "approve" ? "APPROVED" : "REJECTED";
    proposal.decided_by_user_id = actor.id;
    proposal.decided_by_username = actor.username;
    proposal.decision_note = note || (action === "approve" ? "Approved order" : "Rejected");
    proposal.version += 1;
    proposal.updated_at_utc = new Date().toISOString();

    this.recordAudit(
      actor,
      action === "approve" ? "PROCUREMENT_APPROVED" : "PROCUREMENT_REJECTED",
      "procurement_proposal",
      String(id),
      "SUCCESS",
      { decision_note: proposal.decision_note },
    );
    return proposal;
  }

  getDemoScenarioView(): DemoScenarioResponse {
    const ev = this.getEvaluated("demo");
    const stockMatrix: DemoStockCell[] = [];
    for (const fac of this.demoDataset.facilities) {
      for (const med of this.demoDataset.medicines) {
        const risk = ev.stockoutByPair.get(`${fac.id}:${med.id}`);
        if (!risk) continue;
        stockMatrix.push({
          facility_code: fac.code,
          facility_name: fac.name,
          medicine_code: med.code,
          medicine_name: med.generic_name,
          usable_stock: risk.usable_stock,
          days_to_stockout_label: risk.days_to_stockout_label,
          risk_level: risk.risk_level,
        });
      }
    }
    return {
      as_of_date: this.demoDataset.asOfDate,
      kpis: ev.kpis,
      stock_matrix: stockMatrix,
      stockout_risks: ev.stockoutRisks,
      expiry_risks: ev.expiryRisks,
      proposals: this.getTransfersForScenario("demo"),
      procurement_recommendations: ev.procurementRecs,
      insights: ev.insights,
    };
  }

  resetDemoScenario(actor: UserProfile): DemoScenarioResponse {
    this.demoDataset = buildInitialDemoDataset();
    this.transfers = this.transfers.filter((t) => t.scenario_key !== "demo");
    this.procurements = this.procurements.filter((p) => p.scenario_key !== "demo");
    this.recordAudit(actor, "DEMO_RESET", "scenario", "demo", "SUCCESS", {
      as_of_date: AS_OF_DATE,
    });
    return this.getDemoScenarioView();
  }

  getAuthMe(): AuthMeResponse | null {
    if (!this.currentUser) return null;
    return {
      user: this.currentUser,
      as_of_date: this.mainDataset.asOfDate,
      demo_as_of_date: this.demoDataset.asOfDate,
    };
  }
}
