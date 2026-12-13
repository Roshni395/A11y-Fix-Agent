import { useCountUp } from "../hooks/useCountUp";
import { scoreBand } from "../lib/score";

const RADIUS = 52;
const AROUND = 2 * Math.PI * RADIUS;

export default function ScoreRing({ score }: { score: number }) {
  const shown = useCountUp(score, 1.2);
  const band = scoreBand(score);
  return (
    <div className="flex flex-col items-center gap-1">
      <div role="img" aria-label={`Accessibility score ${score} out of 100: ${band.label}`} className="relative size-36">
        <svg viewBox="0 0 120 120" className="size-full -rotate-90">
          <circle cx="60" cy="60" r={RADIUS} fill="none" strokeWidth="12" stroke="var(--subtle)" />
          <circle
            data-testid="score-arc"
            cx="60"
            cy="60"
            r={RADIUS}
            fill="none"
            strokeWidth="12"
            strokeLinecap="round"
            stroke={band.color}
            strokeDasharray={AROUND}
            strokeDashoffset={AROUND * (1 - shown / 100)}
          />
        </svg>
        <span className="absolute inset-0 grid place-items-center text-4xl font-bold tabular-nums">{shown}</span>
      </div>
      <p aria-hidden="true" className={`text-sm font-bold ${band.text}`}>
        {band.label}
      </p>
    </div>
  );
}
