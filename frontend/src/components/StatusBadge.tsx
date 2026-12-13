import type { Status } from "../api";
import { STATUS_STYLE } from "../lib/status";

export default function StatusBadge({ status }: { status: Status }) {
  return <span className={`badge ${STATUS_STYLE[status]}`}>{status.replace("_", " ")}</span>;
}
