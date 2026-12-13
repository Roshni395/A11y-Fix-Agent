import { ClipboardCheck } from "lucide-react";
import { Link } from "react-router-dom";
import ErrorMessage from "../components/ErrorMessage";
import PageHeader from "../components/PageHeader";
import { EmptyState, Loading } from "../components/States";
import { useScans } from "../hooks/useScans";
import { formatDate } from "../lib/dates";
import { count } from "../lib/plural";

export default function ReviewIndexPage() {
  const { scans, error } = useScans();
  const reviewable = scans?.filter((scan) => scan.fix_count > 0);
  return (
    <div className="space-y-6">
      <PageHeader title="Review" icon={ClipboardCheck}>Choose a scan to review its proposed fixes.</PageHeader>
      {error ? (
        <ErrorMessage message={error} />
      ) : !reviewable ? (
        <Loading />
      ) : reviewable.length === 0 ? (
        <EmptyState title="Nothing to review yet">
          <Link to="/" className="link inline-block py-1">
            Scan a page
          </Link>{" "}
          and run a fix job first.
        </EmptyState>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {reviewable.map((scan) => (
            <li key={scan.scan_id} className="card edge lift space-y-2 border-l-primary">
              <h2 className="break-all font-semibold">
                <Link to={`/scan/${scan.scan_id}/review`} className="link">
                  {scan.final_url}
                </Link>
              </h2>
              <p className="text-sm text-muted">
                {count(scan.fix_count, "element")} · scanned {formatDate(scan.created_at)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
