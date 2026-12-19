/** Developer agent ka output (server se unknown). Code sirf text ki tarah dikhaya jata hai, kabhi chalaya ya HTML ki tarah nahi. */
export type CheckStatus = "passed" | "failed" | "unchecked";

export interface DevFile {
  path: string;
  language: string;
  purpose: string;
  content: string;
  status: CheckStatus;
  tool: string;
  errors: string[];
}
export interface DevView {
  simulated: boolean;
  files: DevFile[];
  notes: string;
  repaired: boolean;
  allOk: boolean;
  needsReview: boolean;
  problems: string[];
}

export const MAX_DEV_FILES = 6;
export const MAX_DEV_CHARS = 40_000;
const STATUSES: readonly string[] = ["passed", "failed", "unchecked"];
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const strs = (v: unknown, n: number): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && x.trim() !== "").slice(0, n) : []);

export function parseDeveloper(out: unknown): DevView | null {
  if (!isObj(out) || !Array.isArray(out["files"])) return null;
  const files: DevFile[] = [];
  for (const f of out["files"].slice(0, MAX_DEV_FILES)) {
    if (!isObj(f) || typeof f["path"] !== "string" || f["path"].trim() === "" || typeof f["content"] !== "string") continue;
    const check = isObj(f["check"]) ? f["check"] : {};
    const status = typeof check["status"] === "string" && STATUSES.includes(check["status"]) ? (check["status"] as CheckStatus) : "unchecked";
    files.push({
      path: f["path"].slice(0, 80),
      language: typeof f["language"] === "string" ? f["language"] : "text",
      purpose: typeof f["purpose"] === "string" ? f["purpose"].slice(0, 200) : "",
      content: f["content"].slice(0, MAX_DEV_CHARS),
      status,
      tool: typeof check["tool"] === "string" ? check["tool"] : "",
      errors: strs(check["errors"], 5),
    });
  }
  if (files.length === 0) return null;
  const failed = files.some((f) => f.status === "failed");
  return {
    simulated: out["simulated"] === true,
    files,
    notes: typeof out["notes"] === "string" ? out["notes"].slice(0, 1500) : "",
    repaired: out["repaired"] === true,
    // Server ka flag nahi, hum khud bhi dekhte hain: koi file failed ho to "ok" kabhi nahi.
    allOk: out["all_checked_ok"] === true && !failed,
    needsReview: out["needs_review"] === true || failed,
    problems: strs(out["problems"], 5),
  };
}

export function statusLabel(s: CheckStatus): string {
  return s === "passed" ? "Syntax OK" : s === "failed" ? "Syntax error" : "Not checked";
}

export function lineCount(content: string): number {
  return content === "" ? 0 : content.replace(/\n$/, "").split("\n").length;
}

export function lineLabel(content: string): string {
  const n = lineCount(content);
  return `${n} line${n === 1 ? "" : "s"}`;
}

/** "none" ya khali tool ka matlab: koi jaanch nahi hui, is liye "Checked with ..." nahi dikhana. */
export function toolLabel(f: { status: CheckStatus; tool: string }): string {
  return f.status === "unchecked" || f.tool === "" || f.tool === "none" ? "" : `Checked with ${f.tool}`;
}

export function summaryLine(v: DevView): string {
  const n = v.files.length;
  const files = `${n} file${n === 1 ? "" : "s"}`;
  if (v.needsReview) return `${files}: needs your review`;
  if (v.allOk) return `${files}: all passed the syntax check${v.repaired ? " after one fix" : ""}`;
  return `${files}: some could not be checked`;
}
