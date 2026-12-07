import { memo, useMemo, useState } from "react";
import type { ProjectionPoint, StockoutProjectionResponse } from "../api/types";

const CHART_W = 760;
const CHART_H = 260;
const PAD_L = 54;
const PAD_R = 20;
const PAD_T = 18;
const PAD_B = 34;

interface ProjectionGeometry {
  bandPolygon: string;
  p50Line: string;
  stockLine: string;
  maxDemand: number;
  maxStock: number;
  plotH: number;
}

interface ProjectionSvgProps {
  geometry: ProjectionGeometry;
  medicineName: string;
  unit: string;
  firstDate: string;
  lastDate: string;
  textSummary: string;
}

function computeGeometry(pts: ProjectionPoint[]): ProjectionGeometry {
  const count = Math.max(1, pts.length);
  const maxDemand = Math.max(1, ...pts.map((p) => p.demand_p90));
  const maxStock = Math.max(1, ...pts.map((p) => p.projected_usable_stock));
  const plotW = CHART_W - PAD_L - PAD_R;
  const plotH = CHART_H - PAD_T - PAD_B;
  const xOf = (idx: number) => PAD_L + (idx / Math.max(1, count - 1)) * plotW;
  const yDemand = (val: number) => PAD_T + plotH - (val / maxDemand) * plotH;
  const yStock = (val: number) => PAD_T + plotH - (val / maxStock) * plotH;
  const upper = pts.map((p, i) => `${xOf(i).toFixed(1)},${yDemand(p.demand_p90).toFixed(1)}`);
  const lower = [...pts].reverse().map((p, revIdx) => {
    const i = pts.length - 1 - revIdx;
    return `${xOf(i).toFixed(1)},${yDemand(p.demand_p10).toFixed(1)}`;
  });
  const p50Line = pts.map((p, i) => `${xOf(i).toFixed(1)},${yDemand(p.demand_p50).toFixed(1)}`).join(" ");
  const stockLine = pts.map((p, i) => `${xOf(i).toFixed(1)},${yStock(p.projected_usable_stock).toFixed(1)}`).join(" ");
  return { bandPolygon: [...upper, ...lower].join(" "), p50Line, stockLine, maxDemand, maxStock, plotH };
}

function buildTextSummary(data: StockoutProjectionResponse, firstDate: string, lastDate: string): string {
  const { summary } = data;
  return (
    `Forecast projection for ${summary.medicine_name} at ${summary.facility_name} ` +
    `from ${firstDate} to ${lastDate} (${summary.horizon_days}-day unified horizon). ` +
    `Current usable stock is ${summary.usable_stock} ${summary.unit} ` +
    `(safety stock ${summary.safety_stock.toFixed(1)}). ` +
    `Median daily demand is ${summary.daily_demand_p50.toFixed(2)} ${summary.unit}/day ` +
    `using ${summary.forecast_method}. Projected depletion: ${summary.days_to_stockout_label}.`
  );
}

function ProjectionSvg(props: ProjectionSvgProps) {
  const { geometry } = props;
  return (
    <svg
      className="chart-svg"
      viewBox={`0 0 ${CHART_W} ${CHART_H}`}
      role="img"
      aria-labelledby="proj-chart-title proj-chart-desc"
    >
      <title id="proj-chart-title">
        Demand confidence band and FEFO usable stock projection for {props.medicineName}
      </title>
      <desc id="proj-chart-desc">{props.textSummary}</desc>
      {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
        const y = PAD_T + geometry.plotH * (1 - frac);
        return (
          <g key={frac}>
            <line x1={PAD_L} y1={y} x2={CHART_W - PAD_R} y2={y} stroke="#cbd5e1" strokeWidth="1" strokeDasharray="3 3" />
            <text x={PAD_L - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#374151">
              {(geometry.maxDemand * frac).toFixed(1)}
            </text>
          </g>
        );
      })}
      <polygon points={geometry.bandPolygon} fill="#bfdbfe" fillOpacity="0.55" />
      <polyline points={geometry.p50Line} fill="none" stroke="#0b5394" strokeWidth="2.5" />
      <polyline points={geometry.stockLine} fill="none" stroke="#047857" strokeWidth="2.5" strokeDasharray="6 3" />
      <text x={PAD_L} y={CHART_H - 8} fontSize="11" fill="#374151">{props.firstDate}</text>
      <text x={CHART_W - PAD_R} y={CHART_H - 8} textAnchor="end" fontSize="11" fill="#374151">
        {props.lastDate} (scaled stock max: {geometry.maxStock.toFixed(0)} {props.unit})
      </text>
    </svg>
  );
}

function ProjectionLegend({ unit }: { unit: string }) {
  return (
    <div className="chart-legend" aria-hidden="true">
      <span className="legend-item"><span className="legend-swatch swatch-band" />P10–P90 Daily Demand Band</span>
      <span className="legend-item"><span className="legend-swatch swatch-demand" />P50 Daily Demand ({unit}/day)</span>
      <span className="legend-item"><span className="legend-swatch swatch-stock" />Projected FEFO Usable Stock (dashed, normalized)</span>
    </div>
  );
}

function ProjectionDataTable({
  rows,
  medicineName,
  facilityName,
  unit,
}: {
  rows: ProjectionPoint[];
  medicineName: string;
  facilityName: string;
  unit: string;
}) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption>Sampled projection schedule for {medicineName} at {facilityName}</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Demand P10 ({unit})</th>
            <th scope="col">Demand P50 ({unit})</th>
            <th scope="col">Demand P90 ({unit})</th>
            <th scope="col">Projected Usable Stock ({unit})</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.date}>
              <td className="nowrap">{row.date}</td>
              <td>{row.demand_p10.toFixed(2)}</td>
              <td>{row.demand_p50.toFixed(2)}</td>
              <td>{row.demand_p90.toFixed(2)}</td>
              <td>{row.projected_usable_stock.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const ProjectionChart = memo(function ProjectionChart({
  data,
}: {
  data: StockoutProjectionResponse;
}) {
  const [showTable, setShowTable] = useState(false);
  const geometry = useMemo(() => computeGeometry(data.projection), [data.projection]);
  const { summary } = data;
  const firstDate = data.projection[0]?.date ?? data.as_of_date;
  const lastDate = data.projection[data.projection.length - 1]?.date ?? data.as_of_date;
  const textSummary = buildTextSummary(data, firstDate, lastDate);
  const sampledRows = data.projection.filter(
    (_, idx) => idx === 0 || idx === data.projection.length - 1 || (idx + 1) % 7 === 0,
  );

  return (
    <section className="chart-wrapper" aria-label="Demand forecast and FEFO depletion chart">
      <h2>
        60-Day Demand Forecast &amp; FEFO Stock Projection: {summary.medicine_name} (
        {summary.facility_name})
      </h2>
      <p>{textSummary}</p>
      <ProjectionSvg
        geometry={geometry}
        medicineName={summary.medicine_name}
        unit={summary.unit}
        firstDate={firstDate}
        lastDate={lastDate}
        textSummary={textSummary}
      />
      <ProjectionLegend unit={summary.unit} />
      <div className="action-row">
        <button
          type="button"
          className="btn btn-secondary"
          aria-expanded={showTable}
          onClick={() => setShowTable((prev) => !prev)}
        >
          {showTable ? "Hide projection data table" : "Show projection data table"}
        </button>
      </div>
      {showTable && (
        <ProjectionDataTable
          rows={sampledRows}
          medicineName={summary.medicine_name}
          facilityName={summary.facility_name}
          unit={summary.unit}
        />
      )}
    </section>
  );
});
