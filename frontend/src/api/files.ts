import { apiFetch } from "./client";

export interface UploadedFile {
  id: string;
  filename: string;
  size_bytes: number;
  rows: number;
  columns: { name: string; type: string }[];
}

/** Server ki hadd (backend: AIW_MAX_UPLOAD_BYTES, default 2 MB). Yahan pehle check hota hai taake bekar upload na ho. */
export const MAX_UPLOAD_BYTES = 2_000_000;

/** Browser mein file ki pehli jaanch: sirf .csv aur size. Asli jaanch hamesha server karta hai. */
export function checkCsvFile(name: string, size: number): string | null {
  if (!name.toLowerCase().endsWith(".csv")) return "Choose a .csv file.";
  if (size === 0) return "That file is empty.";
  if (size > MAX_UPLOAD_BYTES) return `That file is larger than ${MAX_UPLOAD_BYTES / 1_000_000} MB.`;
  return null;
}

export const uploadFile = (filename: string, content: string): Promise<UploadedFile> =>
  apiFetch<UploadedFile>("/files", { method: "POST", body: JSON.stringify({ filename, content }) });

export const deleteFile = (id: string): Promise<void> => apiFetch<void>(`/files/${encodeURIComponent(id)}`, { method: "DELETE" });

export function formatBytes(n: number): string {
  if (n < 1000) return `${n} B`;
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)} KB`;
  return `${(n / 1_000_000).toFixed(1)} MB`;
}
