/** "1 element", "2 elements". */
export const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

/** The limit typed into a "max elements" box; null means all. */
export function parseMax(value: string): number | null {
  const number = Math.floor(Number(value));
  return value.trim() !== "" && number >= 1 ? number : null;
}
