import test from "node:test";
import assert from "node:assert/strict";
import {
  AS_OF_DATE,
  MedFlowState,
  SEEDED_USERS,
  classifyStockoutRisk,
  haversineRoadDistance,
} from "./domain.ts";

test("haversineRoadDistance calculates road distance and transit time deterministically", () => {
  const same = haversineRoadDistance(17.4, 78.4, 17.4, 78.4);
  assert.equal(same.distanceKm, 0);
  assert.equal(same.etaHours, 0);

  const ab = haversineRoadDistance(17.4, 78.4, 17.42, 78.6);
  assert.ok(ab.distanceKm > 20 && ab.distanceKm < 35);
  assert.ok(ab.etaHours > 0.5 && ab.etaHours < 1.0);
});

test("classifyStockoutRisk assigns CRITICAL, HIGH, MEDIUM, LOW, and UNKNOWN tiers", () => {
  assert.equal(classifyStockoutRisk(0.98, 4.0, 5, true), "CRITICAL");
  assert.equal(classifyStockoutRisk(0.55, 11.0, 15, true), "HIGH");
  assert.equal(classifyStockoutRisk(0.2, 22.0, 30, true), "MEDIUM");
  assert.equal(classifyStockoutRisk(0.0, 45.0, 100, true), "LOW");
  assert.equal(classifyStockoutRisk(null, null, 20, false), "UNKNOWN");
});

test("MedFlowState canonical Demo Scenario reproduces A/B/C x X/Y/Z matrix and B->A transfer", () => {
  const state = new MedFlowState();
  const demoBefore = state.getDemoScenarioView();
  assert.equal(demoBefore.as_of_date, AS_OF_DATE);
  assert.equal(demoBefore.stock_matrix.length, 9);

  const cellAX = demoBefore.stock_matrix.find(
    (c) => c.facility_code === "FAC-A" && c.medicine_code === "MED-X",
  );
  assert.ok(cellAX);
  assert.equal(cellAX.usable_stock, 5);
  assert.equal(cellAX.days_to_stockout_label, "4.0 days");
  assert.equal(cellAX.risk_level, "CRITICAL");

  const gen = state.generateTransfers("demo", SEEDED_USERS.officer_1!);
  assert.ok(gen.created_count >= 1);
  const transferBA = gen.proposals.find(
    (p) => p.from_facility_id === 2 && p.to_facility_id === 1 && p.medicine_id === 1,
  );
  assert.ok(transferBA);
  assert.equal(transferBA.status, "PROPOSED");

  const approved = state.decideTransfer(transferBA.id, "approve", "Approved test", SEEDED_USERS.officer_1!);
  assert.equal(approved?.status, "APPROVED");

  const completed = state.decideTransfer(transferBA.id, "complete", "Delivered", SEEDED_USERS.officer_1!);
  assert.equal(completed?.status, "COMPLETED");

  const demoAfter = state.getDemoScenarioView();
  const cellAXAfter = demoAfter.stock_matrix.find(
    (c) => c.facility_code === "FAC-A" && c.medicine_code === "MED-X",
  );
  assert.ok(cellAXAfter && cellAXAfter.usable_stock > 5);
});
