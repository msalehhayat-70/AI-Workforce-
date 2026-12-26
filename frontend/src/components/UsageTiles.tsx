import type { Usage } from "../lib/usage";
import { averagePerTask, formatTokens } from "../lib/usage";
import { formatCost } from "../lib/taskStatus";

/** Kharcha aur tasks ke chaar chhote khane. Har khane mein label + qeemat + ek line ki wazahat. */
export function UsageTiles({ usage, pendingApprovals }: { usage: Usage; pendingApprovals?: number }) {
  const avg = averagePerTask(usage);
  const running = (usage.byStatus["running"] ?? 0) + (usage.byStatus["planning"] ?? 0) + (usage.byStatus["queued"] ?? 0);
  const tiles: { label: string; value: string; note: string }[] = [
    { label: "Spent", value: formatCost(usage.totals.cost), note: `${usage.totals.calls} AI calls, ${formatTokens(usage.totals.inputTokens + usage.totals.outputTokens)} tokens` },
    { label: "Tasks", value: String(usage.taskTotal), note: running > 0 ? `${running} in progress` : "None in progress" },
    { label: "Average per task", value: avg === null ? "None yet" : formatCost(avg), note: avg === null ? "Run a task to see this" : `Across ${usage.totals.tasks} task${usage.totals.tasks === 1 ? "" : "s"} that used AI` },
  ];
  if (pendingApprovals !== undefined) {
    tiles.push({ label: "Waiting for you", value: String(pendingApprovals), note: pendingApprovals === 1 ? "approval to review" : "approvals to review" });
  }
  return (
    <ul className="tiles" aria-label="Summary">
      {tiles.map((t) => (
        <li key={t.label} className="tile">
          <span className="tile-label">{t.label}</span>
          <span className="tile-value">{t.value}</span>
          <span className="tile-note">{t.note}</span>
        </li>
      ))}
    </ul>
  );
}
