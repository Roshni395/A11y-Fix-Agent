import { useCountUp } from "../hooks/useCountUp";

/** A figure that counts up. Screen readers get the final value, never a step on the way. */
export default function CountUp({ value }: { value: number }) {
  const shown = useCountUp(value);
  if (shown === value) return <>{value}</>;
  return (
    <>
      <span aria-hidden="true">{shown}</span>
      <span className="sr-only">{value}</span>
    </>
  );
}
