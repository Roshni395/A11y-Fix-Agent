import { count, parseMax } from "./plural";

test("uses the singular for exactly one", () => {
  expect(count(1, "element")).toBe("1 element");
  expect(count(0, "element")).toBe("0 elements");
  expect(count(2, "rule")).toBe("2 rules");
  expect(count(1, "token")).toBe("1 token");
});

test("an empty or invalid limit means all", () => {
  expect(parseMax("5")).toBe(5);
  expect(parseMax("")).toBeNull();
  expect(parseMax("0")).toBeNull();
  expect(parseMax("-3")).toBeNull();
  expect(parseMax("2.9")).toBe(2);
});
