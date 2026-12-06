export interface AgentInfo {
  id: "manager" | "research" | "data" | "content" | "seo" | "developer" | "qa";
  name: string;
  role: string;
}

// Architecture ke mutabiq 7 agents. Har agent ka apna rang styles.css mein --agent-<id> se aata hai.
export const AGENTS: AgentInfo[] = [
  { id: "manager", name: "Manager", role: "Understands the task, plans it and delegates" },
  { id: "research", name: "Research", role: "Finds and cites sources on the web" },
  { id: "data", name: "Data Analyst", role: "Cleans data and calculates the numbers" },
  { id: "content", name: "Content Writer", role: "Drafts clear, professional writing" },
  { id: "seo", name: "SEO", role: "Audits pages and suggests keywords" },
  { id: "developer", name: "Developer", role: "Writes and debugs code" },
  { id: "qa", name: "QA", role: "Checks every result before you see it" },
];
