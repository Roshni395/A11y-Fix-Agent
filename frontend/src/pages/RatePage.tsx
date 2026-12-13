import { Star } from "lucide-react";
import { useCallback, useState } from "react";
import { assetUrl, getNextRating, type RateItem, type RateState, sendRatings } from "../api";
import ErrorMessage from "../components/ErrorMessage";
import PageHeader from "../components/PageHeader";

const NAME_KEY = "rater";

const CONTEXT_NAMES: [string, string][] = [
  ["page_title", "Page title"],
  ["nearest_heading", "Nearest heading"],
  ["figcaption", "Caption"],
  ["surrounding_text", "Surrounding text"],
  ["parent_text", "Text of the surrounding link or button"],
  ["file_name", "File name"],
  ["source_url", "Image URL"],
];

type Mark = { accuracy: number; usefulness: number; made_up: boolean };

function Scale({ name, label, value, onChange }: { name: string; label: string; value: number; onChange: (v: number) => void }) {
  return (
    <fieldset className="flex flex-wrap items-center gap-2 text-sm">
      <legend className="sr-only">{label}</legend>
      <span className="w-24 font-medium" aria-hidden="true">
        {label}
      </span>
      {[1, 2, 3, 4, 5].map((n) => (
        <label
          key={n}
          className="flex min-h-9 cursor-pointer items-center gap-1.5 rounded-xl border border-line px-2.5 has-checked:border-accent-text has-checked:bg-primary-soft"
        >
          <input type="radio" name={name} aria-label={`${label} ${n}`} checked={value === n} onChange={() => onChange(n)} />
          <span aria-hidden="true">{n}</span>
        </label>
      ))}
    </fieldset>
  );
}

function Form({ item, busy, onSubmit }: { item: RateItem; busy: boolean; onSubmit: (marks: Record<number, Mark>) => void }) {
  const [marks, setMarks] = useState<Record<number, Partial<Mark>>>({});
  const set = (slot: number, change: Partial<Mark>) => setMarks((old) => ({ ...old, [slot]: { ...old[slot], ...change } }));
  const complete = item.texts.every(({ slot }) => marks[slot]?.accuracy && marks[slot]?.usefulness);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    onSubmit(
      Object.fromEntries(
        item.texts.map(({ slot }) => [
          slot,
          { accuracy: marks[slot]!.accuracy!, usefulness: marks[slot]!.usefulness!, made_up: Boolean(marks[slot]!.made_up) },
        ]),
      ),
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {item.texts.map(({ slot, text }, index) => (
        <section key={slot} aria-label={`Text ${index + 1}`} className="card edge space-y-3 border-l-primary">
          <h2 className="text-sm font-semibold text-muted">Text {index + 1}</h2>
          {text ? <p className="text-base">{text}</p> : <p className="italic text-muted">(no alt text)</p>}
          <Scale name={`acc-${slot}`} label="Accuracy" value={marks[slot]?.accuracy ?? 0} onChange={(v) => set(slot, { accuracy: v })} />
          <Scale name={`use-${slot}`} label="Usefulness" value={marks[slot]?.usefulness ?? 0} onChange={(v) => set(slot, { usefulness: v })} />
          <label className="flex min-h-6 items-center gap-2 text-sm">
            <input type="checkbox" checked={Boolean(marks[slot]?.made_up)} onChange={(e) => set(slot, { made_up: e.target.checked })} />
            Contains made-up info
          </label>
        </section>
      ))}
      <button type="submit" disabled={!complete || busy} className="btn btn-primary">
        Save and next
      </button>
    </form>
  );
}

export default function RatePage() {
  const [draft, setDraft] = useState(() => localStorage.getItem(NAME_KEY) ?? "");
  const [rater, setRater] = useState("");
  const [state, setState] = useState<RateState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const call = useCallback(async (action: () => Promise<RateState>) => {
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
    setRater(name);
    call(() => getNextRating(name));
  }

  if (!rater) {
    return (
      <div className="mx-auto max-w-xl space-y-6">
        <PageHeader title="Rate alt texts" icon={Star}>
          Each image comes with three texts in a random order. Rate each for accuracy and usefulness, from 1 (worst) to 5
          (best).
        </PageHeader>
        <form onSubmit={start} className="card edge space-y-3 border-l-primary">
          <label className="block text-sm font-semibold" htmlFor="rater">
            Your name
          </label>
          <div className="flex flex-wrap gap-2">
            <input id="rater" type="text" autoComplete="name" maxLength={40} value={draft} onChange={(e) => setDraft(e.target.value)} className="input glow min-w-0 flex-1" />
            <button type="submit" disabled={!draft.trim()} className="btn btn-primary">
              Start
            </button>
          </div>
          {error && <ErrorMessage message={error} />}
        </form>
      </div>
    );
  }

  const item = state?.item ?? null;
  return (
    <div className="space-y-6">
      <PageHeader title="Rate alt texts" icon={Star}>
        <p>
          {rater} · {state ? `${state.done} of ${state.total} done` : "Loading…"} ·{" "}
          <button type="button" className="link min-h-6" onClick={() => { setRater(""); setState(null); }}>
            Change name
          </button>
        </p>
      </PageHeader>
      {error && <ErrorMessage message={error} />}
      {state && !item && state.done === state.total && <p>All images are rated. Thank you.</p>}
      {state && !item && state.done < state.total && (
        <p>
          {state.waiting} image{state.waiting === 1 ? " is" : "s are"} still waiting for the model run to finish. Come back later.
        </p>
      )}
      {item && (
        <>
          <article className="card edge space-y-4 border-l-teal">
            <div className="flex flex-wrap items-start gap-6">
              <img src={assetUrl(item.screenshot_url)} alt="The image as shown on the page" className="max-h-72 max-w-full rounded-xl border border-line" onError={(e) => (e.currentTarget.hidden = true)} />
              <img src={assetUrl(item.image_url)} alt="The image file" className="checkerboard max-h-72 max-w-full rounded-xl border border-line" />
            </div>
            <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[max-content_1fr] sm:gap-y-2">
              <dt className="font-medium">Page</dt>
              <dd className="break-all">{item.page_url}</dd>
              {CONTEXT_NAMES.filter(([key]) => item.context[key]).map(([key, name]) => (
                <div key={key} className="contents">
                  <dt className="font-medium">{name}</dt>
                  <dd className="break-words">{item.context[key]}</dd>
                </div>
              ))}
            </dl>
          </article>
          <Form
            key={item.image_id}
            item={item}
            busy={busy}
            onSubmit={(marks) =>
              call(() =>
                sendRatings(
                  item.image_id,
                  rater,
                  item.texts.map(({ slot }) => ({ slot, ...marks[slot] })),
                ),
              )
            }
          />
        </>
      )}
    </div>
  );
}
