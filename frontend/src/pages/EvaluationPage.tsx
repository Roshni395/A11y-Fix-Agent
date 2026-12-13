import { ChartColumn } from "lucide-react";
import { useEffect, useState } from "react";
import { getEvalSummary, type EvalSummary, type EvalVariant } from "../api";
import Bars from "../components/charts/Bars";
import ChartCard from "../components/charts/ChartCard";
import ErrorMessage from "../components/ErrorMessage";
import PageHeader from "../components/PageHeader";
import { EmptyState, Loading } from "../components/States";

const percent = (value: number) => `${(value * 100).toFixed(1)}%`;
const whole = (value: number) => String(Math.round(value));
const two = (value: number) => value.toFixed(2);

type ChartProps = {
  title: string;
  variants: EvalVariant[];
  total: number;
  metric: "accuracy" | "unanswered" | "tokens_per_image";
  format: (value: number) => string;
  domain?: [number, number];
};

/** One figure for each variant that has results. The others are named, never drawn as 0. */
function VariantChart({ title, variants, total, metric, format, domain }: ChartProps) {
  const run = variants.filter((v) => v.images > 0);
  const missing = variants.filter((v) => v.images === 0).map((v) => v.id);
  const partial = run.filter((v) => v.images < total).map((v) => `${v.id} on ${v.images} of ${total}`);
  const shown = (value: number | null) => (value === null ? "not run" : format(value));
  return (
    <ChartCard
      title={title}
      note={
        <>
          {missing.length > 0 && `Not run on these images: ${missing.join(", ")}. `}
          {partial.length > 0 && `Partly run: ${partial.join(", ")}.`}
        </>
      }
      table={{
        headers: ["Variant", "Images", title],
        rows: variants.map((v) => [`${v.id} ${v.name}`, v.images, shown(v[metric])]),
      }}
    >
      <Bars
        data={run.map((v) => ({ name: v.id, value: v[metric] }))}
        series={[{ key: "value", name: title, color: "var(--primary)" }]}
        format={format}
        domain={domain}
      />
    </ChartCard>
  );
}

function Results({ data }: { data: EvalSummary }) {
  const [side, setSide] = useState<"content" | "all">("content");
  const { test, ratings } = data;
  const shown = test?.[side];
  const key: { id: string; name: string }[] = shown?.variants ?? ratings?.variants ?? [];
  return (
    <div className="space-y-6">
      <p className="text-sm text-muted">{key.map((v) => `${v.id}: ${v.name}`).join(" · ")}</p>

      {test && shown ? (
        <section aria-labelledby="test-heading" className="space-y-4">
          <h2 id="test-heading" className="text-xl font-bold tracking-tight">
            Test split
          </h2>
          <fieldset className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <legend className="sr-only">Images to include</legend>
            {(
              [
                ["content", "Judged by content"],
                ["all", "All test images"],
              ] as const
            ).map(([value, name]) => (
              <label key={value} className="flex min-h-8 items-center gap-2">
                <input type="radio" name="side" checked={side === value} onChange={() => setSide(value)} />
                {name} ({test[value].total})
              </label>
            ))}
          </fieldset>
          <div className="grid gap-4 lg:grid-cols-3">
            <VariantChart title="Role accuracy" metric="accuracy" format={percent} domain={[0, 1]} {...shown} />
            <VariantChart title="Unanswered images" metric="unanswered" format={whole} {...shown} />
            <VariantChart title="Tokens per image" metric="tokens_per_image" format={whole} {...shown} />
          </div>
          <p className="text-sm text-muted">An unanswered image counts as wrong in role accuracy.</p>
        </section>
      ) : (
        <EmptyState title="No test results yet">
          Run <code>python -m app.evaluation run</code> and then <code>compare</code>.
        </EmptyState>
      )}

      {ratings ? (
        <ChartCard
          title="Blind ratings, 1 (worst) to 5 (best)"
          note={`Only the ${ratings.rated} rated images, out of ${ratings.set_size} in the rating set.`}
          table={{
            headers: ["Variant", "Ratings", "Accuracy", "Usefulness", "Made-up info"],
            rows: ratings.variants.map((v) => [
              `${v.id} ${v.name}`,
              v.n,
              two(v.accuracy),
              two(v.usefulness),
              percent(v.made_up),
            ]),
          }}
        >
          <Bars
            data={ratings.variants.map((v) => ({ name: v.id, accuracy: v.accuracy, usefulness: v.usefulness }))}
            series={[
              { key: "accuracy", name: "Accuracy", color: "var(--primary)" },
              { key: "usefulness", name: "Usefulness", color: "var(--teal)" },
            ]}
            format={two}
            domain={[0, 5]}
            height={280}
          />
        </ChartCard>
      ) : (
        <EmptyState title="No blind ratings yet">Rate alt texts on the Rate page.</EmptyState>
      )}
    </div>
  );
}

export default function EvaluationPage() {
  const [data, setData] = useState<EvalSummary>();
  const [error, setError] = useState("");
  useEffect(() => {
    getEvalSummary().then(setData, (failure: Error) => setError(failure.message));
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader title="Evaluation" icon={ChartColumn}>
        Ways of writing alt text, compared.
        {data && ` Scored against ${data.labeller}'s labels. Model: ${data.model}.`}
      </PageHeader>
      {error ? (
        <ErrorMessage message={error} />
      ) : !data ? (
        <Loading />
      ) : !data.test && !data.ratings ? (
        <EmptyState title="No evaluation data">
          Label images, then run <code>python -m app.evaluation run</code>. Figures appear here once results exist.
        </EmptyState>
      ) : (
        <Results data={data} />
      )}
    </div>
  );
}
