import "@testing-library/jest-dom/vitest";

// jsdom has no layout; the charts only need this to exist.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
