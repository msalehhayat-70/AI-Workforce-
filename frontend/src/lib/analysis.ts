/** Data Analyst ka output, server se unknown ki tarah aata hai: har cheez check ho kar nikalti hai, kuch bhi bharosa nahi. */
export type ChartKind = "bar" | "histogram" | "line";

export interface ChartPoint {
  label: string;
  value: number;
}
export interface ChartSpec {
  id: string;
  kind: ChartKind;
  title: string;
  xLabel: string;
  yLabel: string;
  data: ChartPoint[];
}
export interface Insight {
  text: string;
  facts: string[];
}
export interface ColumnInfo {
  name: string;
  type: "number" | "date" | "text";
  count: number;
  missing: number;
  distinct: number;
  identifier: boolean;
  stats: Record<string, number | string> | null;
}
export interface AnalysisView {
  simulated: boolean;
  filename: string;
  rows: number;
  columnCount: number;
  raggedRows: number;
  summary: string;
  insights: Insight[];
  facts: { id: string; text: string }[];
  charts: ChartSpec[];
  columns: ColumnInfo[];
  notes: string[];
  narrativeSource: string;
}

export const MAX_CHART_POINTS = 60;
export const MAX_CHARTS = 5;

const isStr = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const nonNegInt = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) && v >= 0 ? Math.floor(v) : 0);
const KINDS: readonly string[] = ["bar", "histogram", "line"];

function parseChart(c: unknown): ChartSpec | null {
  if (!isObj(c) || !isStr(c["id"]) || !isStr(c["title"]) || typeof c["type"] !== "string" || !KINDS.includes(c["type"])) return null;
  if (!Array.isArray(c["data"])) return null;
  const data: ChartPoint[] = [];
  for (const p of c["data"].slice(0, MAX_CHART_POINTS)) {
    if (isObj(p) && typeof p["label"] === "string" && typeof p["value"] === "number" && Number.isFinite(p["value"])) {
      data.push({ label: p["label"], value: p["value"] });
    }
  }
  if (data.length === 0) return null;
  return {
    id: c["id"],
    kind: c["type"] as ChartKind,
    title: c["title"],
    xLabel: typeof c["x_label"] === "string" ? c["x_label"] : "",
    yLabel: typeof c["y_label"] === "string" ? c["y_label"] : "",
    data,
  };
}

function parseColumn(c: unknown): ColumnInfo | null {
  if (!isObj(c) || !isStr(c["name"]) || (c["type"] !== "number" && c["type"] !== "date" && c["type"] !== "text")) return null;
  let stats: Record<string, number | string> | null = null;
  if (isObj(c["stats"])) {
    stats = {};
    for (const [k, v] of Object.entries(c["stats"])) {
      if (typeof v === "string" || (typeof v === "number" && Number.isFinite(v))) stats[k] = v;
    }
  }
  return {
    name: c["name"],
    type: c["type"],
    count: nonNegInt(c["count"]),
    missing: nonNegInt(c["missing"]),
    distinct: nonNegInt(c["distinct"]),
    identifier: c["identifier"] === true,
    stats,
  };
}

export function parseAnalysis(output: Record<string, unknown> | null | undefined): AnalysisView | null {
  if (!output || !isObj(output["dataset"]) || !Array.isArray(output["insights"]) || !Array.isArray(output["charts"])) return null;
  const ds = output["dataset"];
  const filename = ds["filename"];
  if (!isStr(filename)) return null;
  const facts: { id: string; text: string }[] = [];
  for (const f of Array.isArray(output["facts"]) ? output["facts"] : []) {
    if (isObj(f) && isStr(f["id"]) && isStr(f["text"])) facts.push({ id: f["id"], text: f["text"] });
  }
  const known = new Set(facts.map((f) => f.id));
  const insights: Insight[] = [];
  for (const i of output["insights"]) {
    if (!isObj(i) || !isStr(i["text"])) continue;
    const cited = (Array.isArray(i["facts"]) ? i["facts"] : []).filter((x): x is string => typeof x === "string" && known.has(x));
    if (cited.length > 0) insights.push({ text: i["text"], facts: cited }); // bina maujood fact wali baat nahi dikhti
  }
  const charts = output["charts"].map(parseChart).filter((c): c is ChartSpec => c !== null).slice(0, MAX_CHARTS);
  const columns = (Array.isArray(output["columns"]) ? output["columns"] : []).map(parseColumn).filter((c): c is ColumnInfo => c !== null);
  return {
    simulated: output["simulated"] === true,
    filename,
    rows: nonNegInt(ds["rows"]),
    columnCount: nonNegInt(ds["columns"]),
    raggedRows: nonNegInt(ds["ragged_rows"]),
    summary: isStr(output["summary"]) ? output["summary"] : "",
    insights,
    facts,
    charts,
    columns,
    notes: (Array.isArray(output["notes"]) ? output["notes"] : []).filter(isStr),
    narrativeSource: typeof output["narrative_source"] === "string" ? output["narrative_source"] : "rules",
  };
}

/** "rules" ya "llm:<model>" -> insan ke liye. */
export function narrativeLabel(source: string): string {
  return source.startsWith("llm:") ? `Explained by ${source.slice(4) || "an AI model"}; every number was checked against your file` : "Explained by fixed rules from the calculated numbers";
}

/** Column ka ek line ka khulasa (table ke liye). */
export function columnSummary(c: ColumnInfo): string {
  if (c.identifier) return "Identifier (not analysed)";
  const s = c.stats;
  if (c.type === "number" && s && typeof s["mean"] === "number" && typeof s["min"] === "number" && typeof s["max"] === "number") {
    return `mean ${fmt(s["mean"])}, range ${fmt(s["min"])} to ${fmt(s["max"])}`;
  }
  if (c.type === "date" && s && typeof s["min"] === "string" && typeof s["max"] === "string") return `${s["min"]} to ${s["max"]}`;
  return `${c.distinct} distinct value${c.distinct === 1 ? "" : "s"}`;
}

function fmt(n: number): string {
  return n.toLocaleString("en-US", { maximumFractionDigits: 4 });
}
