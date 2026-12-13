import type { Status } from "../api";
import { STATUS } from "../lib/status";

export default function StatusBadge({ status }: { status: Status }) {
  const { icon: Icon, badge } = STATUS[status];
  return (
    <span className={`badge ${badge}`}>
      <Icon aria-hidden="true" className="size-3.5" />
      {status.replace("_", " ")}
    </span>
  );
}
