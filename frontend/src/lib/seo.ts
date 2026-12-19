/** SEO agent ka output (server se unknown): har cheez check ho kar nikalti hai. */
export type Severity = "error" | "warning" | "info";

export interface SeoIssue {
  id: string;
  severity: Severity;
  message: string;
  fix: string;
}
export interface SeoView {
  simulated: boolean;
  target: "html" | "markdown";
  score: number;
  title: string;
  issues: SeoIssue[];
  stats: { label: string; value: string }[];
  keywords: { term: string; count: number }[];
  suggestedKeywords: string[];
  suggestedTitle: string;
  suggestedDescription: string;
  notes: string[];
  suggestionSource: "rules" | "ai";
}

const SEVERITIES: readonly string[] = ["error", "warning", "info"];
const isStr = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

export const MAX_ISSUES = 40;

export function parseSeo(out: unknown): SeoView | null {
  if (!isObj(out) || typeof out["score"] !== "number" || !Number.isFinite(out["score"])) return null;
  if (out["target"] !== "html" && out["target"] !== "markdown") return null;
  const issues: SeoIssue[] = [];
  if (Array.isArray(out["issues"])) {
    for (const i of out["issues"].slice(0, MAX_ISSUES)) {
      if (isObj(i) && isStr(i["id"]) && isStr(i["message"]) && typeof i["severity"] === "string" && SEVERITIES.includes(i["severity"])) {
        issues.push({ id: i["id"], severity: i["severity"] as Severity, message: i["message"], fix: typeof i["fix"] === "string" ? i["fix"] : "" });
      }
    }
  }
  const stats: { label: string; value: string }[] = [];
  if (isObj(out["stats"])) {
    for (const [k, v] of Object.entries(out["stats"]).slice(0, 12)) {
      if (typeof v === "number" && Number.isFinite(v)) stats.push({ label: statLabel(k), value: String(v) });
      else if (typeof v === "string" && v.length <= 80) stats.push({ label: statLabel(k), value: v });
      else if (typeof v === "boolean") stats.push({ label: statLabel(k), value: v ? "yes" : "no" });
    }
  }
  const keywords: { term: string; count: number }[] = [];
  if (Array.isArray(out["keywords"])) {
    for (const k of out["keywords"].slice(0, 8)) {
      if (isObj(k) && isStr(k["term"]) && typeof k["count"] === "number" && Number.isFinite(k["count"])) keywords.push({ term: k["term"], count: Math.max(0, Math.floor(k["count"])) });
    }
  }
  const sug = isObj(out["suggestions"]) ? out["suggestions"] : {};
  return {
    simulated: out["simulated"] === true,
    target: out["target"],
    score: Math.min(100, Math.max(0, Math.round(out["score"]))),
    title: typeof out["title"] === "string" ? out["title"] : "",
    issues,
    stats,
    keywords,
    suggestedKeywords: Array.isArray(out["suggested_keywords"]) ? out["suggested_keywords"].filter(isStr).slice(0, 8) : [],
    suggestedTitle: typeof sug["title"] === "string" ? sug["title"] : "",
    suggestedDescription: typeof sug["meta_description"] === "string" ? sug["meta_description"] : "",
    notes: Array.isArray(out["notes"]) ? out["notes"].filter(isStr).slice(0, 4) : [],
    suggestionSource: typeof out["suggestion_source"] === "string" && out["suggestion_source"].startsWith("llm:") ? "ai" : "rules",
  };
}

const STAT_LABELS: Record<string, string> = {
  words: "Words",
  title_length: "Title length",
  description_length: "Description length",
  h1_count: "Main headings",
  images: "Images",
  images_without_alt: "Images without alt text",
  links: "Links",
  internal_links: "Internal links",
  sentences: "Sentences",
  paragraphs: "Paragraphs",
  sections: "Sections",
};

export function statLabel(key: string): string {
  const known = STAT_LABELS[key];
  if (known) return known;
  const s = key.replace(/_/g, " ").trim();
  return s ? s[0]!.toUpperCase() + s.slice(1) : key;
}

export type ScoreBand = "good" | "fair" | "poor";
export function scoreBand(score: number): ScoreBand {
  return score >= 85 ? "good" : score >= 60 ? "fair" : "poor";
}
export function scoreLabel(score: number): string {
  const b = scoreBand(score);
  return b === "good" ? "Good" : b === "fair" ? "Needs work" : "Poor";
}

export function severityLabel(s: Severity): string {
  return s === "error" ? "Must fix" : s === "warning" ? "Should fix" : "Tip";
}

export function groupIssues(issues: SeoIssue[]): { severity: Severity; items: SeoIssue[] }[] {
  return (["error", "warning", "info"] as const)
    .map((severity) => ({ severity, items: issues.filter((i) => i.severity === severity) }))
    .filter((g) => g.items.length > 0);
}

export function lengthNote(text: string, min: number, max: number): string {
  const n = [...text].length;
  return n >= min && n <= max ? `${n} characters` : `${n} characters (aim for ${min} to ${max})`;
}
