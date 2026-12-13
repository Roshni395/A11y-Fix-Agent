/// <reference types="node" />
// The contrast of every colour pair the app uses, in both themes. axe cannot judge text
// over a gradient and never sees hover colours, so they are checked from the tokens.
import { readFileSync } from "node:fs";
import { contrastRatio } from "./lib/contrast";

const css = readFileSync("src/index.css", "utf8");

function tokens(selector: string): Record<string, string> {
  const block = new RegExp(`^${selector} \\{([^}]*)\\}`, "m").exec(css)![1];
  return Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6});/g)].map((m) => [m[1], m[2]]));
}

const light = tokens(":root");
const dark = { ...light, ...tokens("\\.dark") };

const SURFACES = ["page", "card", "subtle"];
const HERO = ["hero-from", "hero-via", "hero-to"];
const KINDS = ["critical", "serious", "moderate", "minor", "good"];
const on = (inks: string[], grounds: string[]) => inks.flatMap((ink) => grounds.map((ground) => [ink, ground]));

// Text needs 4.5:1.
const TEXT = [
  ...on(["ink", "muted", "accent-text"], [...SURFACES, ...HERO, "primary-soft"]),
  ...on(["word-from", "word-via", "word-to"], HERO),
  ...on(["on-primary"], ["primary", "primary-hover"]),
  ...KINDS.map((kind) => [`${kind}-ink`, `${kind}-soft`]),
  ...on(KINDS.map((kind) => `${kind}-ink`), ["card", "page"]),
  ["teal-ink", "teal-soft"],
];

// Field borders, focus rings, chart marks and card edges need 3:1.
const MARKS = on(
  ["field", "accent-text", "primary", "teal", "critical", "serious", "moderate", "minor", "good"],
  ["card", "page"],
);

describe.each([
  ["light", light],
  ["dark", dark],
])("%s theme", (_name, theme) => {
  const ratio = ([a, b]: string[]) => contrastRatio(theme[a], theme[b])!;

  test("text reaches 4.5:1", () => {
    expect(TEXT.filter((pair) => !(ratio(pair) >= 4.5)).map((p) => `${p.join(" on ")} ${ratio(p)}`)).toEqual([]);
  });

  test("marks and borders reach 3:1", () => {
    expect(MARKS.filter((pair) => !(ratio(pair) >= 3)).map((p) => `${p.join(" on ")} ${ratio(p)}`)).toEqual([]);
  });
});

test("the dark theme sets every colour the light one does", () => {
  expect(Object.keys(tokens("\\.dark")).sort()).toEqual(Object.keys(light).sort());
});

test("the contrast formula gives the known values", () => {
  expect(contrastRatio("#000", "#ffffff")).toBeCloseTo(21);
  expect(contrastRatio("#767676", "#ffffff")).toBeCloseTo(4.54, 2);
  expect(contrastRatio("rgb(0,0,0)", "#ffffff")).toBeNull();
});
