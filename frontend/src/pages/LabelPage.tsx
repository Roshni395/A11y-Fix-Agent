import { Tags } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  assetUrl,
  getNextGold,
  GOLD_LABELS,
  type GoldCandidate,
  type GoldLabel,
  type GoldLinks,
  type GoldState,
  labelGold,
  undoGold,
} from "../api";
import CardBoundary from "../components/CardBoundary";
import ErrorMessage from "../components/ErrorMessage";
import PageHeader from "../components/PageHeader";

const NAME_KEY = "gold-labeller";
const SHORTCUTS_KEY = "gold-shortcuts";

const CONTEXT_NAMES: [string, string][] = [
  ["page_title", "Page title"],
  ["nearest_heading", "Nearest heading"],
  ["figcaption", "Caption"],
  ["surrounding_text", "Surrounding text"],
  ["parent_text", "Text of the surrounding link or button"],
  ["file_name", "File name"],
  ["source_url", "Image URL"],
];

const answer = (value: boolean | undefined) => (value === undefined ? "unknown" : value ? "yes" : "no");

/** The server may send no link facts (an older server) or only some of them. */
function LinkFacts({ links }: { links?: Partial<GoldLinks> | null }) {
  if (!links) {
    return <span className="italic text-muted">Not available: the server sent no link facts.</span>;
  }
  const rule = links.decided_role
    ? links.decided_role
    : links.link_to_self
      ? "ignore the link, judge by content"
      : links.in_link === false
        ? "no link, judge by content"
        : "unknown";
  return (
    <ul aria-label="Link facts" className="list-none space-y-0.5">
      <li>In a link or button: {answer(links.in_link)}</li>
      {links.in_link !== false && <li>Link has its own text or name: {answer(links.link_has_own_text)}</li>}
      {links.in_link !== false && (
        <li>Link only leads to the image itself, its file page or a gallery: {answer(links.link_to_self)}</li>
      )}
      <li>Link rule: {rule}</li>
    </ul>
  );
}

/** The card is its own component so that the boundary around it catches errors in its content. */
function CandidateCard({ candidate }: { candidate: GoldCandidate }) {
  return (
  <article className="card edge space-y-4 border-l-teal">
    <div className="flex flex-wrap items-start gap-6">
      {candidate.screenshot_url && (
        <figure className="space-y-1">
          <img
            src={assetUrl(candidate.screenshot_url)}
            alt="The image as shown on the page"
            className="max-h-80 max-w-full rounded-xl border border-line"
          />
          <figcaption className="text-xs text-muted">
            On the page ({candidate.width}×{candidate.height}px)
          </figcaption>
        </figure>
      )}
      <figure className="space-y-1">
        <img
          src={assetUrl(candidate.image_url)}
          alt="The image file"
          className="checkerboard max-h-80 max-w-full rounded-xl border border-line"
        />
        <figcaption className="text-xs text-muted">Image file</figcaption>
      </figure>
    </div>

    <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[max-content_1fr] sm:gap-y-2">
      <dt className="font-medium">Site's alt (reference only)</dt>
      <dd>
        {candidate.alt_kind === "missing" && (
          <span className="italic text-muted">none (no alt attribute)</span>
        )}
        {candidate.alt_kind === "empty" && <span className="italic text-muted">empty (alt="")</span>}
        {candidate.alt_kind === "text" && <q>{candidate.alt}</q>}
      </dd>
      <dt className="font-medium">Page</dt>
      <dd className="break-all">
        <a href={candidate.page_url} target="_blank" rel="noreferrer noopener" className="link">
          {candidate.page_url}
        </a>
      </dd>
      <dt className="font-medium">Link facts</dt>
      <dd>
        <LinkFacts links={candidate.links} />
      </dd>
      {CONTEXT_NAMES.filter(([key]) => candidate.context[key]).map(([key, name]) => (
        <div key={key} className="contents">
          <dt className="font-medium">{name}</dt>
          <dd className="break-words">{candidate.context[key]}</dd>
        </div>
      ))}
    </dl>
    <details className="text-sm">
      <summary className="inline-block py-1">HTML</summary>
      <pre className="mt-2 whitespace-pre-wrap break-all rounded-xl bg-subtle p-3 text-xs">
        {candidate.context.outer_html}
        {candidate.context.parent_interactive && `\n\nInside:\n${candidate.context.parent_interactive}`}
      </pre>
    </details>
  </article>
  );
}

export default function LabelPage() {
  const [draft, setDraft] = useState(() => localStorage.getItem(NAME_KEY) ?? "");
  const [labeller, setLabeller] = useState("");
  const [state, setState] = useState<GoldState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Single-key shortcuts must be able to be turned off (WCAG 2.1.4).
  const [shortcuts, setShortcuts] = useState(() => localStorage.getItem(SHORTCUTS_KEY) !== "off");

  const call = useCallback(async (action: () => Promise<GoldState>) => {
    setBusy(true);
    setError("");
    try {
      setState(await action());
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }, []);

  function start(event: React.FormEvent) {
    event.preventDefault();
    const name = draft.trim();
    if (!name) return;
    localStorage.setItem(NAME_KEY, name);
    setLabeller(name);
    call(() => getNextGold(name));
  }

  const candidate = state?.candidate ?? null;
  // Keys 1, 2, 3... follow the order of the choices, so five roles keep their usual keys.
  const choices = useMemo(
    () => (state?.choices ?? GOLD_LABELS).filter((label) => label !== "skip"),
    [state?.choices],
  );

  const give = useCallback(
    (label: GoldLabel) => {
      if (!candidate || busy) return;
      call(() => labelGold(candidate.id, labeller, label));
    },
    [candidate, busy, call, labeller],
  );
  const undo = useCallback(() => {
    if (!labeller || busy) return;
    call(() => undoGold(labeller));
  }, [labeller, busy, call]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (!shortcuts || event.ctrlKey || event.metaKey || event.altKey) return;
      if (target.closest("input, textarea, select")) return;
      const key = event.key.toLowerCase();
      const chosen = choices[Number(key) - 1];
      if (key === "z") undo();
      else if (key === "s") give("skip");
      else if (/^[1-9]$/.test(key) && chosen) give(chosen);
      else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [give, undo, choices, shortcuts]);

  if (!labeller) {
    return (
      <div className="mx-auto max-w-xl space-y-6">
        <PageHeader title="Label images" icon={Tags}>
          Each image is labelled by its role. Two people label the same images separately, so use your own name.
        </PageHeader>
        <form onSubmit={start} className="card edge space-y-3 border-l-primary">
          <label className="block text-sm font-semibold" htmlFor="labeller">
            Your name
          </label>
          <div className="flex flex-wrap gap-2">
            <input
              id="labeller"
              type="text"
              autoComplete="name"
              maxLength={40}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              className="input glow min-w-0 flex-1"
            />
            <button type="submit" disabled={!draft.trim()} className="btn btn-primary">
              Start
            </button>
          </div>
        </form>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Label images" icon={Tags}>
        <p>
          {labeller} · {state ? `${state.done} of ${state.total} done` : "Loading…"} ·{" "}
          <button type="button" className="link min-h-6" onClick={() => setLabeller("")}>
            Change name
          </button>
        </p>
      </PageHeader>
      {error && <ErrorMessage message={error} />}

      <div className="card space-y-3 !p-4">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Labels">
          {choices.map((label, index) => (
            <button
              key={label}
              type="button"
              disabled={!candidate || busy}
              onClick={() => give(label)}
              className="btn btn-secondary btn-sm"
            >
              <kbd className="kbd">{index + 1}</kbd>
              {label}
            </button>
          ))}
          <button type="button" disabled={!candidate || busy} onClick={() => give("skip")} className="btn btn-secondary btn-sm">
            <kbd className="kbd">S</kbd>skip
          </button>
          <button type="button" disabled={busy || !state || state.done === 0} onClick={undo} className="btn btn-secondary btn-sm">
            <kbd className="kbd">Z</kbd>undo
          </button>
        </div>
        <label className="flex min-h-6 items-center gap-2 text-sm text-muted">
          <input
            type="checkbox"
            checked={shortcuts}
            onChange={(event) => {
              setShortcuts(event.target.checked);
              localStorage.setItem(SHORTCUTS_KEY, event.target.checked ? "on" : "off");
              // Otherwise the keys would be ignored while the box keeps the focus.
              event.target.blur();
            }}
          />
          Keyboard shortcuts
        </label>
      </div>

      {state && !candidate && <p>All images are labelled. Thank you.</p>}
      {candidate && (
        <CardBoundary key={candidate.id} label="This image">
          <CandidateCard candidate={candidate} />
        </CardBoundary>
      )}
    </div>
  );
}
