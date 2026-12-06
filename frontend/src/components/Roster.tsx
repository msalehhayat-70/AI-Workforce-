import { AGENTS } from "../data/agents";

/** Staff directory: Manager upar, baqi agents uske neeche ek rail par. Har agent ka apna rang. */
export function Roster({ compact = false, soon = false }: { compact?: boolean; soon?: boolean }) {
  return (
    <ul className={compact ? "roster roster-compact" : "roster"} aria-label="The agents in your workforce">
      {AGENTS.map((agent) => (
        <li key={agent.id} className={agent.id === "manager" ? "roster-item roster-lead" : "roster-item"}>
          <span className="roster-dot" style={{ background: `var(--agent-${agent.id})` }} aria-hidden="true" />
          <span className="roster-name">{agent.name}</span>
          <span className="roster-role">{agent.role}</span>
          {soon && <span className="tag">Coming soon</span>}
        </li>
      ))}
    </ul>
  );
}
