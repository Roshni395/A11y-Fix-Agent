import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { startScan } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import { EmptyState, Loading } from "../components/States";
import { useScans } from "../hooks/useScans";
import { useTitle } from "../hooks/useTitle";
import { formatDate } from "../lib/dates";
import { count } from "../lib/plural";

const STEPS = [
  ["Scan", "A headless browser loads the page and axe checks it against WCAG 2.2 A and AA."],
  ["Fix", "An AI agent writes alt text and names; colour contrast is calculated."],
  ["Verify", "Each fix is applied to the page and checked with axe again."],
  ["Review", "You approve, edit or reject every proposal."],
];

export default function HomePage() {
  useTitle("Scan a page");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const recent = useScans();

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const scan = await startScan(url.trim());
      navigate(`/scan/${scan.scan_id}`);
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="space-y-12">
      <section className="mx-auto max-w-2xl space-y-6 pt-4 text-center">
        <div className="space-y-3">
          <h1 className="text-balance text-3xl font-bold tracking-tight sm:text-5xl">Make any web page easier to use</h1>
          <p className="text-slate-600 sm:text-lg">
            Find accessibility violations, let an AI agent propose fixes, and check each one before you use it.
          </p>
        </div>
        <form onSubmit={submit} className="card space-y-3 text-left">
          <label className="block text-sm font-semibold" htmlFor="url">
            Page URL
          </label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              id="url"
              type="text"
              inputMode="url"
              autoComplete="url"
              required
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder="https://example.com"
              className="input min-w-0 flex-1"
            />
            <button type="submit" disabled={busy || !url.trim()} className="btn btn-primary">
              {busy ? "Scanning…" : "Start scan"}
            </button>
          </div>
          <p role="status" className="text-sm text-slate-600 empty:hidden">
            {busy ? "Loading the page and running axe. This can take up to a minute." : ""}
          </p>
          {error && <ErrorMessage message={error} />}
        </form>
      </section>

      <section aria-labelledby="how" className="space-y-4">
        <h2 id="how" className="text-xl font-bold tracking-tight">
          How it works
        </h2>
        <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(([name, text], index) => (
            <li key={name} className="card space-y-2">
              <span aria-hidden="true" className="grid size-8 place-items-center rounded-full bg-indigo-50 text-sm font-bold text-indigo-800">
                {index + 1}
              </span>
              <h3 className="font-semibold">{name}</h3>
              <p className="text-sm text-slate-600">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="recent" className="space-y-4">
        <div className="flex items-baseline justify-between gap-4">
          <h2 id="recent" className="text-xl font-bold tracking-tight">
            Recent scans
          </h2>
          <Link to="/history" className="link inline-block py-1 text-sm">
            All scans
          </Link>
        </div>
        {recent.error ? (
          <p className="text-sm text-slate-600">Recent scans are not available. {recent.error}</p>
        ) : !recent.scans ? (
          <Loading />
        ) : recent.scans.length === 0 ? (
          <EmptyState title="No scans yet">Enter a URL above to run the first one.</EmptyState>
        ) : (
          <ul className="card divide-y divide-slate-100 !py-1">
            {recent.scans.slice(0, 5).map((scan) => (
              <li key={scan.scan_id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3">
                <Link to={`/scan/${scan.scan_id}`} className="link min-w-0 break-all">
                  {scan.final_url}
                </Link>
                <span className="text-sm text-slate-600">
                  {count(scan.issues_before, "issue")} · {formatDate(scan.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
