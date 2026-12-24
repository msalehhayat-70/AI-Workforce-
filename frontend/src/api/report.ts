import { apiStream } from "./client";
import { reportFilename, type ReportFormat } from "../lib/report";

/** Report ko Authorization header ke saath fetch karke browser ki download mein badalta hai (seedha link header nahi bhej sakta). */
export async function downloadReport(taskId: string, format: ReportFormat): Promise<string> {
  const res = await apiStream(`/tasks/${encodeURIComponent(taskId)}/report?format=${format}`);
  const blob = await res.blob();
  const name = reportFilename(res.headers.get("Content-Disposition"), `report.${format}`);
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }
  return name;
}
