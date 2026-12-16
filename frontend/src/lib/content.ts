import { safeUrl } from "./research";

/** Content writer ka output (draft + QA ka faisla). Server se unknown ki tarah aata hai: har cheez check ho kar nikalti hai. */
export interface QaIssue {
  severity: "major" | "minor";
  text: string;
}
export interface QaReviewView {
  revisionNo: number;
  verdict: "pass" | "fail";
  score: number;
  issues: QaIssue[];
}
export interface ContentView {
  simulated: boolean;
  title: string;
  body: string;
  sources: { id: string; title: string; url: string }[];
  revisions: number;
  needsReview: boolean;
  qa: { verdict: "pass" | "fail"; score: number; issues: QaIssue[] } | null;
  reviews: QaReviewView[];
}

const isStr = (v: unknown): v is string => typeof v === "string" && v.trim() !== "";
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isScore = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v) && v >= 0 && v <= 100;

function issues(raw: unknown): QaIssue[] {
  const out: QaIssue[] = [];
  for (const i of Array.isArray(raw) ? raw : []) {
    if (isObj(i) && isStr(i["text"])) out.push({ severity: i["severity"] === "major" ? "major" : "minor", text: i["text"] });
  }
  return out;
}

export function parseContent(output: Record<string, unknown> | null | undefined): ContentView | null {
  if (!output || !isStr(output["body"]) || !isStr(output["title"]) || !isObj(output["qa"])) return null;
  const qa = output["qa"];
  const verdict = qa["verdict"] === "pass" || qa["verdict"] === "fail" ? qa["verdict"] : null;
  const reviews: QaReviewView[] = [];
  for (const r of Array.isArray(output["qa_reviews"]) ? output["qa_reviews"] : []) {
    if (isObj(r) && (r["verdict"] === "pass" || r["verdict"] === "fail") && isScore(r["score"]) && typeof r["revision_no"] === "number") {
      reviews.push({ revisionNo: r["revision_no"], verdict: r["verdict"], score: r["score"], issues: issues(r["issues"]) });
    }
  }
  const sources = [];
  for (const s of Array.isArray(output["sources"]) ? output["sources"] : []) {
    if (isObj(s) && isStr(s["id"]) && isStr(s["title"])) sources.push({ id: s["id"], title: s["title"], url: typeof s["url"] === "string" ? s["url"] : "" });
  }
  return {
    simulated: output["simulated"] === true,
    title: output["title"],
    body: output["body"],
    sources,
    revisions: typeof output["revisions"] === "number" && output["revisions"] >= 0 ? output["revisions"] : 0,
    // QA ne pass na kiya ho ya faisla hi na parha ja sake: "needs review" (kabhi chupke se "pass" nahi)
    needsReview: output["needs_review"] === true || verdict !== "pass",
    qa: verdict && isScore(qa["score"]) ? { verdict, score: qa["score"], issues: issues(qa["issues"]) } : null,
    reviews,
  };
}

export type Block = { kind: "heading"; level: 2 | 3 | 4; text: string } | { kind: "paragraph"; text: string } | { kind: "list"; items: string[] };

/** Markdown ka chhota, safe hissa: headings, bullet lists, paragraphs. HTML kabhi nahi banta (React text escape karta hai). */
export function toBlocks(body: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  let list: string[] = [];
  const flush = () => {
    if (para.length) blocks.push({ kind: "paragraph", text: para.join(" ") });
    if (list.length) blocks.push({ kind: "list", items: list });
    para = [];
    list = [];
  };
  for (const raw of body.split("\n")) {
    const line = raw.trim();
    const h = /^(#{1,3})\s+(.+)$/.exec(line);
    const li = /^[-*]\s+(.+)$/.exec(line);
    if (h) {
      flush();
      blocks.push({ kind: "heading", level: (h[1].length + 1) as 2 | 3 | 4, text: h[2] });
    } else if (li) {
      if (para.length) flush();
      list.push(li[1]);
    } else if (line === "") {
      flush();
    } else {
      if (list.length) flush();
      para.push(line);
    }
  }
  flush();
  return blocks;
}

export type Inline = { kind: "text"; text: string } | { kind: "cite"; id: string };

/** `[S1]` markers ko chips banata hai, lekin sirf maujood sources ke; baqi saada text rehta hai. */
export function inlineParts(text: string, known: Set<string>): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const m of text.matchAll(/\[(S\d+)\]/g)) {
    if (!known.has(m[1])) continue;
    if (m.index! > last) out.push({ kind: "text", text: text.slice(last, m.index) });
    out.push({ kind: "cite", id: m[1] });
    last = m.index! + m[0].length;
  }
  if (last < text.length) out.push({ kind: "text", text: text.slice(last) });
  return out;
}

export { safeUrl };
