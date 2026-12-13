import { History, TrendingDown } from "lucide-react";
import { Link } from "react-router-dom";
import ErrorMessage from "../components/ErrorMessage";
import PageHeader from "../components/PageHeader";
import { EmptyState, Loading } from "../components/States";
import { useScans } from "../hooks/useScans";
import { formatDate } from "../lib/dates";

export default function HistoryPage() {
  const { scans, error } = useScans();
  return (
    <div className="space-y-6">
      <PageHeader title="History" icon={History}>
        Issues are failing elements. &ldquo;After&rdquo; is measured by the latest fix run, on the page as it reopened.
      </PageHeader>
      {error ? (
        <ErrorMessage message={error} />
      ) : !scans ? (
        <Loading />
      ) : scans.length === 0 ? (
        <EmptyState title="No scans yet">
          <Link to="/" className="link inline-block py-1">
            Scan a page
          </Link>
        </EmptyState>
      ) : (
        <>
        <p className="text-xs text-muted sm:hidden">Scroll the table sideways to see every column.</p>
        <div role="region" aria-label="Past scans" tabIndex={0} className="card overflow-x-auto !p-0">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <caption className="sr-only">Past scans, newest first</caption>
            <thead className="border-b border-line bg-primary-soft text-accent-text">
              <tr>
                <th scope="col" className="px-4 py-3">Date</th>
                <th scope="col" className="px-4 py-3">URL</th>
                <th scope="col" className="px-4 py-3 text-right">Issues before</th>
                <th scope="col" className="px-4 py-3 text-right">Issues after</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {scans.map((scan) => (
                <tr key={scan.scan_id} className="hover:bg-subtle">
                  <td className="whitespace-nowrap px-4 py-3">{formatDate(scan.created_at)}</td>
                  <th scope="row" className="break-all px-4 py-3 font-normal">
                    <Link to={`/scan/${scan.scan_id}`} className="link inline-block py-0.5">
                      {scan.final_url}
                    </Link>
                  </th>
                  <td className="px-4 py-3 text-right tabular-nums">{scan.issues_before}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {scan.issues_after === null ? (
                      <span className="text-muted">not run</span>
                    ) : scan.issues_after < scan.issues_before ? (
                      <span className="badge bg-good-soft text-good-ink">
                        <TrendingDown aria-hidden="true" className="size-3.5" />
                        {scan.issues_after}
                      </span>
                    ) : (
                      scan.issues_after
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}
    </div>
  );
}
