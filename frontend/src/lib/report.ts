import { isRateLimited, RATE_LIMITED_MESSAGE } from "./errors";
/** Report download: kab mumkin hai, file ka naam, aur saaf error. Header/blob ka kaam api/report.ts mein. */
export type ReportFormat = "pdf" | "docx";

const READY = ["completed", "needs_review", "waiting_approval"];
export const canDownloadReport = (status: string): boolean => READY.includes(status);

export const FORMAT_LABEL: Record<ReportFormat, string> = { pdf: "PDF", docx: "Word" };

/** Server ka `Content-Disposition` parha jata hai, magar naam sirf [A-Za-z0-9._-] ke baad hi use hota hai (path/HTML ka khatra nahi). */
export function reportFilename(disposition: string | null, fallback: string): string {
  const m = disposition ? /filename="?([^";]+)"?/i.exec(disposition) : null;
  const name = m ? m[1].trim() : "";
  return /^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$/.test(name) && !name.includes("..") ? name : fallback;
}

export function reportErrorMessage(status: number, code: string): string {
  if (isRateLimited(status, code)) return RATE_LIMITED_MESSAGE;
  if (code === "REPORT_NOT_READY" || status === 409) return "The report is available once the task has finished.";
  if (status === 404) return "This task no longer exists.";
  if (code === "NETWORK_ERROR") return "Cannot reach the server. Check that the backend is running, then try again.";
  return "Could not create the report. Try again.";
}
