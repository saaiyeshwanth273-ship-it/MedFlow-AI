import type {
  AuditLogItem,
  AuthMeResponse,
  DashboardResponse,
  DemoScenarioResponse,
  ExpiryRiskItem,
  FacilityItem,
  GenerateProposalsResponse,
  InsightItem,
  PaginatedResponse,
  ProcurementProposalItem,
  ProcurementRecommendationItem,
  ScenarioKey,
  StockoutProjectionResponse,
  StockoutRiskItem,
  TransferProposalItem,
  UserProfile,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

let inMemoryCsrfToken: string | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function registerUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return inMemoryCsrfToken;
  }
  const match = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith("medflow_csrf="));
  if (match) {
    return decodeURIComponent(match.slice("medflow_csrf=".length));
  }
  return inMemoryCsrfToken;
}

async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {};
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (method !== "GET" && method !== "HEAD" && path !== "/api/v1/auth/login") {
    const csrf = readCsrfCookie();
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const resp = await fetch(path, {
    method,
    headers,
    credentials: "include",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (resp.status === 204) {
    return undefined as T;
  }

  const text = await resp.text();
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      parsed = {};
    }
  }
  if (!resp.ok) {
    if (resp.status === 401 && path !== "/api/v1/auth/login" && path !== "/api/v1/auth/me") {
      setCsrfToken(null);
      unauthorizedHandler?.();
      throw new ApiError(401, "SESSION_EXPIRED", "Your session has expired. Please sign in again.");
    }
    const code = typeof parsed.code === "string" ? parsed.code : "API_ERROR";
    const msg = typeof parsed.message === "string" ? parsed.message : "Request failed.";
    throw new ApiError(resp.status, code, msg);
  }
  return parsed as T;
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") {
      qs.set(k, String(v));
    }
  }
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : "";
}

export const api = {
  login: async (username: string, password: string): Promise<UserProfile> => {
    const user = await request<UserProfile>("/api/v1/auth/login", {
      method: "POST",
      body: { username, password },
    });
    setCsrfToken(user.csrf_token);
    return user;
  },
  logout: async (): Promise<void> => {
    await request<void>("/api/v1/auth/logout", { method: "POST" });
    setCsrfToken(null);
  },
  me: async (): Promise<AuthMeResponse> => {
    const data = await request<AuthMeResponse>("/api/v1/auth/me");
    setCsrfToken(data.user.csrf_token);
    return data;
  },
  getDashboard: (scenario: ScenarioKey = "main"): Promise<DashboardResponse> =>
    request(`/api/v1/dashboard${buildQuery({ scenario })}`),
  getFacilities: (scenario: ScenarioKey = "main"): Promise<PaginatedResponse<FacilityItem>> =>
    request(`/api/v1/facilities${buildQuery({ scenario, page_size: 100 })}`),
  getStockoutRisks: (params: {
    scenario?: ScenarioKey;
    facility_id?: number;
    risk_level?: string;
    search?: string;
    sort_by?: string;
    sort_dir?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<StockoutRiskItem>> =>
    request(`/api/v1/stockout-risk${buildQuery(params)}`),
  getProjection: (
    facilityId: number,
    medicineId: number,
    scenario: ScenarioKey = "main",
  ): Promise<StockoutProjectionResponse> =>
    request(
      `/api/v1/stockout-risk/${facilityId}/${medicineId}/projection${buildQuery({ scenario })}`,
    ),
  getExpiryRisks: (params: {
    scenario?: ScenarioKey;
    facility_id?: number;
    action?: string;
    only_at_risk?: boolean;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<ExpiryRiskItem>> =>
    request(`/api/v1/expiry-risk${buildQuery(params)}`),
  getTransferProposals: (params: {
    scenario?: ScenarioKey;
    status?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<TransferProposalItem>> =>
    request(`/api/v1/redistribution/proposals${buildQuery(params)}`),
  generateTransfers: (scenario: ScenarioKey = "main"): Promise<GenerateProposalsResponse> =>
    request("/api/v1/redistribution/generate", { method: "POST", body: { scenario } }),
  approveTransfer: (id: number, decision_note: string): Promise<TransferProposalItem> =>
    request(`/api/v1/redistribution/proposals/${id}/approve`, {
      method: "POST",
      body: { decision_note },
    }),
  rejectTransfer: (id: number, decision_note: string): Promise<TransferProposalItem> =>
    request(`/api/v1/redistribution/proposals/${id}/reject`, {
      method: "POST",
      body: { decision_note },
    }),
  completeTransfer: (id: number, decision_note: string): Promise<TransferProposalItem> =>
    request(`/api/v1/redistribution/proposals/${id}/complete`, {
      method: "POST",
      body: { decision_note },
    }),
  getProcurementRecommendations: (params: {
    scenario?: ScenarioKey;
    facility_id?: number;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<ProcurementRecommendationItem>> =>
    request(`/api/v1/procurement/recommendations${buildQuery(params)}`),
  getProcurementProposals: (params: {
    scenario?: ScenarioKey;
    status?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<ProcurementProposalItem>> =>
    request(`/api/v1/procurement/proposals${buildQuery(params)}`),
  createProcurementProposal: (payload: {
    scenario: ScenarioKey;
    facility_id: number;
    medicine_id: number;
  }): Promise<ProcurementProposalItem> =>
    request("/api/v1/procurement/proposals", { method: "POST", body: payload }),
  approveProcurement: (id: number, decision_note: string): Promise<ProcurementProposalItem> =>
    request(`/api/v1/procurement/proposals/${id}/approve`, {
      method: "POST",
      body: { decision_note },
    }),
  rejectProcurement: (id: number, decision_note: string): Promise<ProcurementProposalItem> =>
    request(`/api/v1/procurement/proposals/${id}/reject`, {
      method: "POST",
      body: { decision_note },
    }),
  getInsights: (params: {
    scenario?: ScenarioKey;
    risk_level?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<InsightItem>> =>
    request(`/api/v1/insights${buildQuery(params)}`),
  getDemoScenario: (): Promise<DemoScenarioResponse> => request("/api/v1/demo/scenario"),
  resetDemoScenario: (): Promise<DemoScenarioResponse> =>
    request("/api/v1/demo/reset", { method: "POST" }),
  getAuditLogs: (params: {
    action?: string;
    outcome?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<AuditLogItem>> =>
    request(`/api/v1/audit-logs${buildQuery(params)}`),
};
