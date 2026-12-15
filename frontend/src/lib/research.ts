/** Research agent ka output, server se unknown ki tarah aata hai: har cheez check ho kar nikalti hai, kuch bhi bharosa nahi. */
export interface ResearchSource {
  id: string;
  title: string;
  url: string;
  snippet: string;
}
export interface ResearchFinding {
  claim: string;
  sources: string[];
}
export interface ResearchView {
  simulated: boolean;
  summary: string;
  findings: ResearchFinding[];
  gaps: string[];
  sources: ResearchSource[];
}

const isStr = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

/** Sirf http/https links clickable hote hain: `javascript:`, `data:` waghera kabhi link nahi banti (XSS). */
export function safeUrl(url: unknown): string | null {
  if (typeof url !== "string") return null;
  try {
    const u = new URL(url);
    return (u.protocol === "https:" || u.protocol === "http:") && !u.username && !u.password ? u.toString() : null;
  } catch {
    return null;
  }
}

export function parseResearch(output: Record<string, unknown> | null | undefined): ResearchView | null {
  if (!output || !isStr(output["summary"]) || !Array.isArray(output["sources"])) return null;
  const sources: ResearchSource[] = [];
  for (const s of output["sources"]) {
    if (isObj(s) && isStr(s["id"]) && isStr(s["title"])) {
      sources.push({ id: s["id"], title: s["title"], url: typeof s["url"] === "string" ? s["url"] : "", snippet: typeof s["snippet"] === "string" ? s["snippet"] : "" });
    }
  }
  const known = new Set(sources.map((s) => s.id));
  const findings: ResearchFinding[] = [];
  for (const f of Array.isArray(output["findings"]) ? output["findings"] : []) {
    if (!isObj(f) || !isStr(f["claim"])) continue;
    const cited = (Array.isArray(f["sources"]) ? f["sources"] : []).filter((x): x is string => typeof x === "string" && known.has(x));
    if (cited.length > 0) findings.push({ claim: f["claim"], sources: cited }); // bina maujood source wali finding nahi dikhti
  }
  const gaps = (Array.isArray(output["gaps"]) ? output["gaps"] : []).filter(isStr);
  return { simulated: output["simulated"] === true, summary: output["summary"], findings, gaps, sources };
}
