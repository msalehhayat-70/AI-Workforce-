/** Task templates: tayyar shuruaati request. Server par kuch nahi, isliye har template sirf form bharta hai; bhejna user karta hai. */
export interface Template {
  id: string; title: string; summary: string; agents: string[]; request: string; budget: string;
}

export const MIN_REQUEST = 10;
export const MAX_REQUEST = 5000;

export const TEMPLATES: readonly Template[] = [
  { id: "seo-audit", title: "SEO audit", summary: "Check a page and list what to fix first.", agents: ["SEO", "Content Writer"], budget: "0.50",
    request: "Audit the SEO of this page and list the problems in order of importance, with a fix for each:\n\n[paste the page HTML here]" },
  { id: "market-research", title: "Market research", summary: "A sourced summary of a market or competitor.", agents: ["Research", "Content Writer"], budget: "0.75",
    request: "Research the market for [topic or product] in [country or region]. Summarise the main players, typical prices and recent trends, and cite every source." },
  { id: "data-report", title: "Data report", summary: "Turn an uploaded CSV into numbers and charts.", agents: ["Data Analyst", "Content Writer"], budget: "0.50",
    request: "Analyse the attached CSV. Show the key numbers, the biggest changes over time and anything unusual, then write a short report for a non-technical reader." },
  { id: "blog-post", title: "Blog post", summary: "A researched draft that is reviewed before you see it.", agents: ["Research", "Content Writer", "QA"], budget: "0.75",
    request: "Write a 700-word blog post about [topic] for [audience]. Use a friendly, clear tone, include a short introduction and conclusion, and back claims with sources." },
  { id: "code-helper", title: "Small code task", summary: "Code you review yourself; it is never run for you.", agents: ["Developer"], budget: "0.50",
    request: "Write a [language] function that [what it should do]. Include a short explanation and two example inputs with the expected output." },
] as const;

export const templateById = (id: string | null | undefined): Template | undefined => TEMPLATES.find((t) => t.id === id);

/** `?template=seo-audit` se id nikalta hai (sirf ma'roof ids; baqi sab nazarandaz). */
export function templateFromSearch(search: string): Template | undefined {
  const id = new URLSearchParams(search).get("template");
  return templateById(id);
}

/** Maujooda likhe hue ko bachane ka usool: khali ya wahi purana template ho to badlo, warna pehle poochho. */
export function needsConfirm(current: string, applied: Template | undefined): boolean {
  const t = current.trim();
  if (!t) return false;
  return !(applied && t === applied.request.trim());
}
