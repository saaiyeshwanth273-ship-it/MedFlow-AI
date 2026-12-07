import express, { type Request, type Response } from "express";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { ScenarioKey, UserProfile } from "./frontend/src/api/types.ts";
import {
  MedFlowState,
  SEEDED_USERS,
  buildProjectionResponse,
  paginate,
} from "./server/domain.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "frontend");
const FRONTEND_DIST = path.resolve(FRONTEND_ROOT, "dist");
const ROOT_DIST = path.resolve(__dirname, "dist");

const state = new MedFlowState();

function parseScenario(raw: unknown): ScenarioKey {
  return raw === "demo" ? "demo" : "main";
}

function parsePage(raw: unknown, fallback = 1): number {
  const n = Number(raw);
  return Number.isFinite(n) && n >= 1 ? Math.floor(n) : fallback;
}

function parseOptionalInt(raw: unknown): number | undefined {
  if (raw === undefined || raw === "") return undefined;
  const n = Number(raw);
  return Number.isFinite(n) ? Math.floor(n) : undefined;
}

function sendError(res: Response, status: number, code: string, message: string): void {
  res.status(status).json({ code, message });
}

function requireUser(req: Request, res: Response): UserProfile | null {
  if (!state.currentUser) {
    sendError(res, 401, "UNAUTHORIZED", "Authentication required.");
    return null;
  }
  return state.currentUser;
}

function requireOfficer(req: Request, res: Response): UserProfile | null {
  const user = requireUser(req, res);
  if (!user) return null;
  if (user.role !== "supply_officer") {
    sendError(res, 403, "FORBIDDEN", "Only Supply Officers may perform this action.");
    return null;
  }
  return user;
}

async function startServer() {
  const app = express();
  app.use(express.json());

  app.get("/api/v1/health", (_req, res) => {
    res.json({ status: "ok", service: "medflow-ai", as_of_date: state.mainDataset.asOfDate });
  });

  app.post("/api/v1/auth/login", (req, res) => {
    const username = typeof req.body?.username === "string" ? req.body.username.trim() : "";
    const password = typeof req.body?.password === "string" ? req.body.password : "";
    if (!username || !password) {
      sendError(res, 422, "VALIDATION_ERROR", "Username and password are required.");
      return;
    }
    const profile = SEEDED_USERS[username];
    if (!profile) {
      state.recordAudit(null, "LOGIN", "user", username, "DENIED", {
        reason: "unknown_username",
      });
      sendError(
        res,
        401,
        "INVALID_CREDENTIALS",
        "Invalid username or password. Use officer_1, officer_2, manager_a, or viewer_1.",
      );
      return;
    }
    state.currentUser = profile;
    state.recordAudit(profile, "LOGIN", "user", String(profile.id), "SUCCESS", {
      role: profile.role,
    });
    res.cookie("medflow_csrf", profile.csrf_token ?? "csrf-tok", {
      httpOnly: false,
      sameSite: "lax",
      path: "/",
    });
    res.json(profile);
  });

  app.post("/api/v1/auth/logout", (_req, res) => {
    if (state.currentUser) {
      state.recordAudit(
        state.currentUser,
        "LOGOUT",
        "user",
        String(state.currentUser.id),
        "SUCCESS",
      );
    }
    state.currentUser = null;
    res.clearCookie("medflow_csrf", { path: "/" });
    res.status(204).end();
  });

  app.get("/api/v1/auth/me", (_req, res) => {
    const me = state.getAuthMe();
    if (!me) {
      sendError(res, 401, "UNAUTHORIZED", "Not signed in.");
      return;
    }
    res.cookie("medflow_csrf", me.user.csrf_token ?? "csrf-tok", {
      httpOnly: false,
      sameSite: "lax",
      path: "/",
    });
    res.json(me);
  });

  app.get("/api/v1/dashboard", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    res.json(state.getDashboard(scenario));
  });

  app.get("/api/v1/facilities", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 50);
    const dataset = state.getDataset(scenario);
    res.json(paginate(dataset.facilities, page, pageSize));
  });

  app.get("/api/v1/stockout-risk", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const facilityId = parseOptionalInt(req.query.facility_id);
    const riskLevel = typeof req.query.risk_level === "string" ? req.query.risk_level : "";
    const search = typeof req.query.search === "string" ? req.query.search.trim().toLowerCase() : "";
    const sortBy = typeof req.query.sort_by === "string" ? req.query.sort_by : "risk";
    const sortDir = req.query.sort_dir === "desc" ? "desc" : "asc";
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 25);

    const ev = state.getEvaluated(scenario);
    let rows = ev.stockoutRisks.filter((r) => {
      if (facilityId !== undefined && r.facility_id !== facilityId) return false;
      if (riskLevel && r.risk_level !== riskLevel) return false;
      if (
        search &&
        !r.facility_name.toLowerCase().includes(search) &&
        !r.medicine_name.toLowerCase().includes(search) &&
        !r.medicine_code.toLowerCase().includes(search)
      ) {
        return false;
      }
      return true;
    });

    const rankMap: Record<string, number> = {
      CRITICAL: 0,
      HIGH: 1,
      UNKNOWN: 2,
      MEDIUM: 3,
      LOW: 4,
    };
    const mult = sortDir === "desc" ? -1 : 1;
    rows = rows.slice().sort((a, b) => {
      if (sortBy === "days_to_stockout") {
        return ((a.days_to_stockout_p50 ?? 9999) - (b.days_to_stockout_p50 ?? 9999)) * mult;
      }
      if (sortBy === "probability") {
        return ((b.stockout_probability ?? -1) - (a.stockout_probability ?? -1)) * mult;
      }
      if (sortBy === "usable_stock") {
        return (a.usable_stock - b.usable_stock) * mult;
      }
      return (
        ((rankMap[a.risk_level] ?? 9) - (rankMap[b.risk_level] ?? 9) ||
          (a.days_to_stockout_p50 ?? 9999) - (b.days_to_stockout_p50 ?? 9999)) * mult
      );
    });

    res.json(paginate(rows, page, pageSize));
  });

  app.get("/api/v1/stockout-risk/:facilityId/:medicineId/projection", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const facilityId = Number(req.params.facilityId);
    const medicineId = Number(req.params.medicineId);
    const dataset = state.getDataset(scenario);
    const ev = state.getEvaluated(scenario);
    const proj = buildProjectionResponse(dataset, ev, facilityId, medicineId);
    if (!proj) {
      sendError(res, 404, "NOT_FOUND", "Facility-medicine pair not found in this scenario.");
      return;
    }
    res.json(proj);
  });

  app.get("/api/v1/expiry-risk", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const facilityId = parseOptionalInt(req.query.facility_id);
    const action = typeof req.query.action === "string" ? req.query.action : "";
    const onlyAtRisk = req.query.only_at_risk === "true";
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 25);

    const ev = state.getEvaluated(scenario);
    const rows = ev.expiryRisks
      .filter((e) => {
        if (facilityId !== undefined && e.facility_id !== facilityId) return false;
        if (action && e.recommended_action !== action) return false;
        if (onlyAtRisk && e.units_at_risk <= 0) return false;
        return true;
      })
      .sort((a, b) => b.cost_at_risk - a.cost_at_risk || a.days_to_expiry - b.days_to_expiry);

    res.json(paginate(rows, page, pageSize));
  });

  app.get("/api/v1/redistribution/proposals", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const status = typeof req.query.status === "string" ? req.query.status : "";
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 20);

    const rows = state
      .getTransfersForScenario(scenario)
      .filter((t) => !status || t.status === status);
    res.json(paginate(rows, page, pageSize));
  });

  app.post("/api/v1/redistribution/generate", (req, res) => {
    const user = requireUser(req, res);
    if (!user) return;
    if (user.role === "viewer") {
      sendError(res, 403, "FORBIDDEN", "Viewers cannot generate transfer proposals.");
      return;
    }
    const scenario = parseScenario(req.body?.scenario);
    res.json(state.generateTransfers(scenario, user));
  });

  app.post("/api/v1/redistribution/proposals/:id/approve", (req, res) => {
    const user = requireOfficer(req, res);
    if (!user) return;
    const id = Number(req.params.id);
    const note = typeof req.body?.decision_note === "string" ? req.body.decision_note : "";
    const updated = state.decideTransfer(id, "approve", note, user);
    if (!updated) {
      sendError(res, 404, "NOT_FOUND", "Transfer proposal not found.");
      return;
    }
    res.json(updated);
  });

  app.post("/api/v1/redistribution/proposals/:id/reject", (req, res) => {
    const user = requireOfficer(req, res);
    if (!user) return;
    const id = Number(req.params.id);
    const note = typeof req.body?.decision_note === "string" ? req.body.decision_note.trim() : "";
    if (note.length < 3) {
      sendError(res, 422, "VALIDATION_ERROR", "Rejection reason must be at least 3 characters.");
      return;
    }
    const updated = state.decideTransfer(id, "reject", note, user);
    if (!updated) {
      sendError(res, 404, "NOT_FOUND", "Transfer proposal not found.");
      return;
    }
    res.json(updated);
  });

  app.post("/api/v1/redistribution/proposals/:id/complete", (req, res) => {
    const user = requireOfficer(req, res);
    if (!user) return;
    const id = Number(req.params.id);
    const note = typeof req.body?.decision_note === "string" ? req.body.decision_note : "";
    const updated = state.decideTransfer(id, "complete", note, user);
    if (!updated) {
      sendError(res, 404, "NOT_FOUND", "Transfer proposal not found.");
      return;
    }
    res.json(updated);
  });

  app.get("/api/v1/procurement/recommendations", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const facilityId = parseOptionalInt(req.query.facility_id);
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 20);

    const ev = state.getEvaluated(scenario);
    const rows = ev.procurementRecs.filter(
      (r) => facilityId === undefined || r.facility_id === facilityId,
    );
    res.json(paginate(rows, page, pageSize));
  });

  app.get("/api/v1/procurement/proposals", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const status = typeof req.query.status === "string" ? req.query.status : "";
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 25);

    const rows = state.procurements.filter(
      (p) => p.scenario_key === scenario && (!status || p.status === status),
    );
    res.json(paginate(rows, page, pageSize));
  });

  app.post("/api/v1/procurement/proposals", (req, res) => {
    const user = requireUser(req, res);
    if (!user) return;
    if (user.role === "viewer") {
      sendError(res, 403, "FORBIDDEN", "Viewers cannot create procurement proposals.");
      return;
    }
    const scenario = parseScenario(req.body?.scenario);
    const facilityId = Number(req.body?.facility_id);
    const medicineId = Number(req.body?.medicine_id);
    if (user.role === "facility_manager" && user.facility_id !== facilityId) {
      sendError(
        res,
        403,
        "FORBIDDEN",
        "Facility Managers may only draft orders for their assigned facility.",
      );
      return;
    }
    const created = state.createProcurement(scenario, facilityId, medicineId, user);
    if (!created) {
      sendError(res, 404, "NOT_FOUND", "Facility or medicine not found.");
      return;
    }
    res.status(201).json(created);
  });

  app.post("/api/v1/procurement/proposals/:id/approve", (req, res) => {
    const user = requireOfficer(req, res);
    if (!user) return;
    const id = Number(req.params.id);
    const note = typeof req.body?.decision_note === "string" ? req.body.decision_note : "";
    const updated = state.decideProcurement(id, "approve", note, user);
    if (!updated) {
      sendError(res, 404, "NOT_FOUND", "Procurement proposal not found.");
      return;
    }
    res.json(updated);
  });

  app.post("/api/v1/procurement/proposals/:id/reject", (req, res) => {
    const user = requireOfficer(req, res);
    if (!user) return;
    const id = Number(req.params.id);
    const note = typeof req.body?.decision_note === "string" ? req.body.decision_note.trim() : "";
    if (note.length < 3) {
      sendError(res, 422, "VALIDATION_ERROR", "Rejection reason must be at least 3 characters.");
      return;
    }
    const updated = state.decideProcurement(id, "reject", note, user);
    if (!updated) {
      sendError(res, 404, "NOT_FOUND", "Procurement proposal not found.");
      return;
    }
    res.json(updated);
  });

  app.get("/api/v1/insights", (req, res) => {
    if (!requireUser(req, res)) return;
    const scenario = parseScenario(req.query.scenario);
    const riskLevel = typeof req.query.risk_level === "string" ? req.query.risk_level : "";
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 20);

    const ev = state.getEvaluated(scenario);
    const rows = ev.insights.filter((i) => !riskLevel || i.risk_level === riskLevel);
    res.json(paginate(rows, page, pageSize));
  });

  app.get("/api/v1/demo/scenario", (req, res) => {
    if (!requireUser(req, res)) return;
    res.json(state.getDemoScenarioView());
  });

  app.post("/api/v1/demo/reset", (req, res) => {
    const user = requireOfficer(req, res);
    if (!user) return;
    res.json(state.resetDemoScenario(user));
  });

  app.get("/api/v1/audit-logs", (req, res) => {
    if (!requireOfficer(req, res)) return;
    const action = typeof req.query.action === "string" ? req.query.action : "";
    const outcome = typeof req.query.outcome === "string" ? req.query.outcome : "";
    const page = parsePage(req.query.page, 1);
    const pageSize = parsePage(req.query.page_size, 25);

    const rows = state.auditLogs.filter((log) => {
      if (action && !log.action.includes(action)) return false;
      if (outcome && log.outcome !== outcome) return false;
      return true;
    });
    res.json(paginate(rows, page, pageSize));
  });

  const isProd = process.env.NODE_ENV === "production";
  const builtDir = fs.existsSync(path.join(FRONTEND_DIST, "index.html"))
    ? FRONTEND_DIST
    : fs.existsSync(path.join(ROOT_DIST, "index.html"))
      ? ROOT_DIST
      : null;

  if (!isProd && !process.env.K_SERVICE) {
    const { createServer: createViteServer } = await import("vite");
    const vite = await createViteServer({
      root: FRONTEND_ROOT,
      configFile: path.resolve(FRONTEND_ROOT, "vite.config.ts"),
      server: { middlewareMode: true, hmr: false },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else if (builtDir) {
    app.use(express.static(builtDir));
    app.get("/{*splat}", (_req, res) => {
      res.sendFile(path.join(builtDir, "index.html"));
    });
  } else {
    const { createServer: createViteServer } = await import("vite");
    const vite = await createViteServer({
      root: FRONTEND_ROOT,
      configFile: path.resolve(FRONTEND_ROOT, "vite.config.ts"),
      server: { middlewareMode: true, hmr: false },
      appType: "spa",
    });
    app.use(vite.middlewares);
  }

  const port = Number(process.env.PORT) || 3000;
  app.listen(port, "0.0.0.0", () => {
    console.log(`[MedFlow AI] Server listening on http://0.0.0.0:${port}`);
  });
}

startServer().catch((err) => {
  console.error("[MedFlow AI] Failed to start server:", err);
  process.exit(1);
});
