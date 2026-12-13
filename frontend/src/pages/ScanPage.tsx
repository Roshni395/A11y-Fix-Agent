import { CircleCheck, ClipboardCheck, ScanSearch, ShieldCheck, TriangleAlert, WandSparkles, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getScan, startFix, type Scan } from "../api";
import RuleChart from "../components/charts/RuleChart";
import SeverityDonut from "../components/charts/SeverityDonut";
import CountUp from "../components/CountUp";
import ErrorMessage from "../components/ErrorMessage";
import ImpactBadge from "../components/ImpactBadge";
import MaxElementsInput from "../components/MaxElementsInput";
import PageHeader from "../components/PageHeader";
import ScoreRing from "../components/ScoreRing";
import { EmptyState, Loading, Stat } from "../components/States";
import { useToast } from "../components/Toasts";
import Warning from "../components/Warning";
import { count, parseMax } from "../lib/plural";
import { accessibilityScore } from "../lib/score";
import { severity } from "../lib/severity";
import { groupByImpact, groupByRule, totalElements } from "../lib/violations";

type Filter = { kind: "rule" | "impact"; value: string } | null;

export default function ScanPage() {
  const id = Number(useParams().scanId);
  const [scan, setScan] = useState<Scan>();
  const [error, setError] = useState("");
  const [max, setMax] = useState("5");
  const [starting, setStarting] = useState(false);
  const [filter, setFilter] = useState<Filter>(null);
  const navigate = useNavigate();
  const notify = useToast();

  useEffect(() => {
    getScan(id).then(setScan, (failure: Error) => setError(failure.message));
  }, [id]);

  if (!scan) return error ? <ErrorMessage message={error} /> : <Loading />;

  function startFixing() {
    setStarting(true);
    setError("");
    startFix(id, parseMax(max)).then(
      () => navigate(`/scan/${id}/fix`),
      (failure: Error) => {
        setError(failure.message);
        notify("error", "The fix job did not start.");
        setStarting(false);
      },
    );
  }

  const rules = groupByRule(scan.violations);
  const total = totalElements(scan.violations);
  const severe = totalElements(scan.violations.filter((v) => v.impact === "critical" || v.impact === "serious"));
  const score = accessibilityScore(scan.passes_count, scan.violations);
  const groups = groupByImpact(rules).map(([impact, group]) => ({
    impact,
    count: group.reduce((sum, rule) => sum + rule.count, 0),
  }));
  const shown = rules.filter(
    (rule) => !filter || (filter.kind === "rule" ? rule.rule_id === filter.value : (rule.impact ?? "unknown") === filter.value),
  );
  const toggle = (kind: "rule" | "impact", value: string) =>
    setFilter((current) => (current?.kind === kind && current.value === value ? null : { kind, value }));
  const chip = (kind: "rule" | "impact", value: string) => {
    const pressed = filter?.kind === kind && filter.value === value;
    return {
      type: "button" as const,
      "aria-pressed": pressed,
      onClick: () => toggle(kind, value),
      className: `btn btn-sm !rounded-full ${pressed ? "btn-primary" : "btn-secondary"}`,
    };
  };

  return (
    <div className="space-y-6">
      <PageHeader title={`Scan ${scan.scan_id}`} icon={ScanSearch}>
        <p className="break-all">{scan.final_url}</p>
      </PageHeader>
      {scan.warnings.map((warning) => (
        <Warning key={warning}>{warning}</Warning>
      ))}

      <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
        {score !== null && (
          <section aria-label="Score" className="card flex flex-col items-center justify-center gap-2 lg:w-64">
            <ScoreRing score={score} />
            <details className="text-center text-xs text-muted">
              <summary className="link inline-block py-1">How is this scored?</summary>
              <p className="mt-1">
                Passed rules ÷ (passed rules + failed rules weighted by severity: critical 4, serious 3, moderate 2, minor
                1). Our own measure, not a WCAG conformance level.
              </p>
            </details>
          </section>
        )}
        <dl className="grid gap-4 sm:grid-cols-3">
          <Stat label="Total issues" value={<CountUp value={total} />} note="Failing elements" icon={TriangleAlert} />
          <Stat
            label="Critical or serious"
            value={<CountUp value={severe} />}
            note="Fix these first"
            icon={severity("critical").icon}
            edge="border-l-critical"
            tile={severity("critical").tile}
          />
          <Stat
            label="Rules passed"
            value={<CountUp value={scan.passes_count} />}
            note="axe rules with no failures"
            icon={ShieldCheck}
            edge="border-l-good"
            tile="bg-good-soft text-good-ink"
          />
        </dl>
      </div>
      <p className="text-sm text-muted">
        {count(rules.length, "rule")} failed on {count(total, "element")}. {count(scan.passes_count, "rule")} passed.
      </p>

      {error && <ErrorMessage message={error} />}
      <div className="card edge flex flex-wrap items-center gap-3 border-l-primary">
        <MaxElementsInput value={max} onChange={setMax} />
        <button type="button" onClick={startFixing} disabled={starting} className="btn btn-primary">
          <WandSparkles aria-hidden="true" className="size-4" />
          {starting ? "Starting…" : "Fix with AI"}
        </button>
        <Link to={`/scan/${id}/review`} className="btn btn-secondary">
          <ClipboardCheck aria-hidden="true" className="size-4" />
          Review fixes
        </Link>
      </div>

      {rules.length === 0 ? (
        <EmptyState title="No violations found" icon={CircleCheck}>
          Automated checks cannot find every problem.
        </EmptyState>
      ) : (
        <>
          <div className="grid items-start gap-4 lg:grid-cols-[2fr_1fr]">
            <RuleChart rules={rules} selected={filter?.kind === "rule" ? filter.value : null} onSelect={(v) => toggle("rule", v)} />
            <SeverityDonut groups={groups} selected={filter?.kind === "impact" ? filter.value : null} onSelect={(v) => toggle("impact", v)} />
          </div>

          <div className="card space-y-3">
            <div role="group" aria-label="Filter by severity" className="flex flex-wrap gap-2">
              {groups.map(({ impact, count: elements }) => {
                const { icon: Icon } = severity(impact);
                return (
                  <button key={impact} {...chip("impact", impact)}>
                    <Icon aria-hidden="true" className="size-4" />
                    <span className="capitalize">{impact}</span> ({elements})
                  </button>
                );
              })}
            </div>
            <div role="group" aria-label="Filter by rule" className="flex flex-wrap gap-2">
              {rules.map((rule) => (
                <button key={rule.rule_id} {...chip("rule", rule.rule_id)}>
                  {rule.rule_id}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <p role="status" className="text-sm text-muted">
                Showing {shown.length} of {count(rules.length, "rule")}.
              </p>
              {filter && (
                <button type="button" onClick={() => setFilter(null)} className="btn btn-secondary btn-sm">
                  <X aria-hidden="true" className="size-4" />
                  Clear filter
                </button>
              )}
            </div>
          </div>

          {groupByImpact(shown).map(([impact, group]) => (
            <section key={impact} aria-labelledby={`impact-${impact}`} className="space-y-3">
              <h2 id={`impact-${impact}`} className="flex items-center gap-2 text-lg font-bold">
                <ImpactBadge impact={impact} />
                <span className="text-sm font-medium text-muted">{count(group.length, "rule")}</span>
              </h2>
              <ul className="grid items-start gap-3 md:grid-cols-2">
                {group.map((rule) => (
                  <li key={rule.rule_id} className={`card edge lift min-w-0 md:only:col-span-2 ${severity(rule.impact).edge}`}>
                    <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                      <a href={rule.help_url} target="_blank" rel="noreferrer" className="link inline-block py-0.5">
                        {rule.rule_id}
                        <span className="sr-only"> (help, opens in a new tab)</span>
                      </a>
                      <span className="text-sm font-semibold tabular-nums">{count(rule.count, "element")}</span>
                    </div>
                    <p className="text-sm text-muted">{rule.help}</p>
                    <details className="mt-1 text-sm">
                      <summary className="inline-block py-1 text-muted">Show selectors</summary>
                      <ul className="mt-1 space-y-1">
                        {rule.nodes.map((node, index) => (
                          <li key={index}>
                            <code className="break-all rounded bg-subtle px-1.5 py-0.5 text-xs">{node.selector}</code>
                          </li>
                        ))}
                      </ul>
                    </details>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </>
      )}
    </div>
  );
}
