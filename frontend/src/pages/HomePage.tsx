import { ArrowRight, Globe, ScanSearch, ShieldCheck, UserCheck, WandSparkles } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { startScan } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import Reveal from "../components/Reveal";
import { EmptyState, Loading } from "../components/States";
import { useToast } from "../components/Toasts";
import { useScans } from "../hooks/useScans";
import { useTitle } from "../hooks/useTitle";
import { formatDate } from "../lib/dates";
import { count } from "../lib/plural";

const STEPS = [
  {
    name: "Scan",
    icon: ScanSearch,
    tile: "bg-primary-soft text-accent-text",
    edge: "border-l-primary",
    text: "A headless browser loads the page and axe checks it against WCAG 2.2 A and AA.",
  },
  {
    name: "Fix",
    icon: WandSparkles,
    tile: "bg-teal-soft text-teal-ink",
    edge: "border-l-teal",
    text: "An AI agent writes alt text and names; colour contrast is calculated.",
  },
  {
    name: "Verify",
    icon: ShieldCheck,
    tile: "bg-good-soft text-good-ink",
    edge: "border-l-good",
    text: "Each fix is applied to the page and checked with axe again.",
  },
  {
    name: "Review",
    icon: UserCheck,
    tile: "bg-moderate-soft text-moderate-ink",
    edge: "border-l-moderate",
    text: "You approve, edit or reject every proposal.",
  },
];

export default function HomePage() {
  useTitle("Scan a page");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const notify = useToast();
  const recent = useScans();

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!url.trim()) return;
    setBusy(true);
    setError("");
    try {
      const scan = await startScan(url.trim());
      navigate(`/scan/${scan.scan_id}`);
    } catch (failure) {
      setError((failure as Error).message);
      notify("error", "The scan did not finish.");
      setBusy(false);
    }
  }

  return (
    <div className="space-y-14">
      <section className="hero rounded-3xl border border-line px-4 py-12 text-center sm:px-10 sm:py-20">
        <Reveal className="mx-auto max-w-3xl space-y-8">
          <div className="space-y-4">
            <h1 className="text-balance text-4xl font-extrabold tracking-tight sm:text-6xl">
              Make any web page <span className="gradient-word">accessible</span>
            </h1>
            <p className="mx-auto max-w-xl text-muted sm:text-lg">
              Find accessibility violations, let an AI agent propose fixes, and check each one before you use it.
            </p>
          </div>
          <form onSubmit={submit} className="mx-auto max-w-2xl space-y-3 text-left">
            <label className="block text-center text-sm font-semibold" htmlFor="url">
              Page URL
            </label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="relative min-w-0 flex-1">
                <Globe aria-hidden="true" className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-muted" />
                <input
                  id="url"
                  type="text"
                  inputMode="url"
                  autoComplete="url"
                  required
                  value={url}
                  onChange={(event) => setUrl(event.target.value)}
                  placeholder="https://example.com"
                  className="input glow min-h-14 w-full !rounded-full !border-2 !pl-12 !text-base shadow-card"
                />
              </div>
              <button type="submit" disabled={busy} className="btn btn-primary min-h-14 !rounded-full px-8 !text-base !font-bold">
                {busy ? "Scanning…" : "Start scan"}
                <ArrowRight aria-hidden="true" className="size-5" />
              </button>
            </div>
            <p role="status" className="text-center text-sm text-muted empty:hidden">
              {busy ? "Loading the page and running axe. This can take up to a minute." : ""}
            </p>
            {error && <ErrorMessage message={error} />}
          </form>
        </Reveal>
      </section>

      <section aria-labelledby="how" className="space-y-6">
        <h2 id="how" className="text-center text-2xl font-bold tracking-tight">
          How it works
        </h2>
        <ol className="grid gap-6 lg:grid-cols-4">
          {STEPS.map(({ name, icon: Icon, tile, edge, text }, index) => (
            <Reveal as="li" key={name} delay={index * 0.1} className="relative flex">
              <div className={`card edge lift w-full space-y-3 ${edge}`}>
                <span aria-hidden="true" className={`tile ${tile}`}>
                  <Icon className="size-6" />
                </span>
                <h3 className="font-semibold">{name}</h3>
                <p className="text-sm text-muted">{text}</p>
              </div>
              {/* The line to the next step: down on a narrow screen, across on a wide one. */}
              {index < STEPS.length - 1 && (
                <span aria-hidden="true" className="absolute -bottom-6 left-1/2 z-10 text-accent-text lg:-right-5 lg:bottom-auto lg:left-auto lg:top-10">
                  <ArrowRight className="size-5 rotate-90 lg:rotate-0" />
                </span>
              )}
            </Reveal>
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
          <p className="text-sm text-muted">Recent scans are not available. {recent.error}</p>
        ) : !recent.scans ? (
          <Loading />
        ) : recent.scans.length === 0 ? (
          <EmptyState title="No scans yet" icon={ScanSearch}>
            Enter a URL above to run the first one.
          </EmptyState>
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {recent.scans.slice(0, 6).map((scan) => (
              <li key={scan.scan_id} className="card edge lift min-w-0 space-y-2 border-l-teal">
                <Link to={`/scan/${scan.scan_id}`} className="link block break-all">
                  {scan.final_url}
                </Link>
                <p className="text-sm text-muted">
                  {count(scan.issues_before, "issue")} · {formatDate(scan.created_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
