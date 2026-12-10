import { useCallback, useState } from "react";
import { assetUrl, getNextRating, type RateItem, type RateState, sendRatings } from "../api";
import ErrorMessage from "../components/ErrorMessage";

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
    <fieldset className="flex items-center gap-3 text-sm">
      <legend className="sr-only">{label}</legend>
      <span className="w-24 font-medium" aria-hidden>
        {label}
      </span>
      {[1, 2, 3, 4, 5].map((n) => (
        <label key={n} className="flex items-center gap-1">
          <input type="radio" name={name} checked={value === n} onChange={() => onChange(n)} />
          <span aria-label={`${label} ${n}`}>{n}</span>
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
        <section key={slot} aria-label={`Text ${index + 1}`} className="space-y-2 rounded border border-slate-200 bg-white p-3">
          <h2 className="text-sm font-semibold">Text {index + 1}</h2>
          {text ? <p className="text-base">{text}</p> : <p className="italic text-slate-600">(no alt text)</p>}
          <Scale name={`acc-${slot}`} label="Accuracy" value={marks[slot]?.accuracy ?? 0} onChange={(v) => set(slot, { accuracy: v })} />
          <Scale name={`use-${slot}`} label="Usefulness" value={marks[slot]?.usefulness ?? 0} onChange={(v) => set(slot, { usefulness: v })} />
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={Boolean(marks[slot]?.made_up)} onChange={(e) => set(slot, { made_up: e.target.checked })} />
            Contains made-up info
          </label>
        </section>
      ))}
      <button type="submit" disabled={!complete || busy} className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-50">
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
      <form onSubmit={start} className="space-y-4">
        <h1 className="text-2xl font-semibold">Rate alt texts</h1>
        <p className="text-sm text-slate-600">
          Each image comes with three texts in a random order. Rate each for accuracy and usefulness, from 1 (worst) to 5 (best).
        </p>
        <label className="block text-sm font-medium" htmlFor="rater">
          Your name
        </label>
        <div className="flex gap-2">
          <input id="rater" type="text" maxLength={40} value={draft} onChange={(e) => setDraft(e.target.value)} className="flex-1 rounded border border-slate-300 px-3 py-2" />
          <button type="submit" disabled={!draft.trim()} className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-50">
            Start
          </button>
        </div>
        {error && <ErrorMessage message={error} />}
      </form>
    );
  }

  const item = state?.item ?? null;
  return (
    <div className="space-y-4">
      <div className="flex items-baseline justify-between gap-4">
        <h1 className="text-2xl font-semibold">Rate alt texts</h1>
        <p className="text-sm text-slate-600">
          {rater} · {state ? `${state.done} of ${state.total} done` : "Loading…"} ·{" "}
          <button type="button" className="underline" onClick={() => { setRater(""); setState(null); }}>
            Change name
          </button>
        </p>
      </div>
      {error && <ErrorMessage message={error} />}
      {state && !item && state.done === state.total && <p>All images are rated. Thank you.</p>}
      {state && !item && state.done < state.total && (
        <p>
          {state.waiting} image{state.waiting === 1 ? " is" : "s are"} still waiting for the model run to finish. Come back later.
        </p>
      )}
      {item && (
        <>
          <article className="space-y-3 rounded border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-start gap-6">
              <img src={assetUrl(item.screenshot_url)} alt="The image as shown on the page" className="max-h-72 max-w-full border border-slate-200" onError={(e) => (e.currentTarget.hidden = true)} />
              <img src={assetUrl(item.image_url)} alt="The image file" className="max-h-72 max-w-full border border-slate-200 bg-[repeating-conic-gradient(#e2e8f0_0_25%,#fff_0_50%)] bg-[length:16px_16px]" />
            </div>
            <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-2 text-sm">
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
