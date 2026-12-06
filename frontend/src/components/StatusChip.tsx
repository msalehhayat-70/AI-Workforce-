import type { TaskStatus } from "../api/tasks";
import { STATUS_LABEL } from "../lib/taskStatus";

export function StatusChip({ status }: { status: TaskStatus }) {
  return <span className={`chip chip-${status}`}>{STATUS_LABEL[status]}</span>;
}
