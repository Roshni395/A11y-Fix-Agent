"""Finds elements on the live page, applies fixes, and re-checks them with axe."""

from collections.abc import Callable
from html.parser import HTMLParser

from playwright.sync_api import ElementHandle, Page

from app.scanner.axe import FRAME_TIMEOUT_MS, INJECT_AXE

# Attributes that say which element this is, as opposed to how it looks.
IDENTITY_ATTRIBUTES = ("src", "href", "name", "type", "role", "id")

# Rules a fix must also satisfy: html-has-lang alone accepts any made-up code.
ALSO_CHECK = {"html-has-lang": ["html-lang-valid"]}

CHECK_RULES = """async ([element, rules]) => {
  const context = element === document.documentElement ? document : element;
  const result = await window.axe.run(context, {
    runOnly: { type: "rule", values: rules },
    elementRef: true,
  });
  const failures = [];
  for (const rule of [...result.violations, ...result.incomplete]) {
    for (const node of rule.nodes) {
      if (node.element === element) failures.push(node.failureSummary || rule.help);
    }
  }
  return { summary: failures.join(" ") };
}"""

CONTRAST_DATA = """async (element) => {
  element.scrollIntoView({ block: "center" });
  const result = await window.axe.run(element, {
    runOnly: { type: "rule", values: ["color-contrast"] },
    elementRef: true,
  });
  for (const [kind, rules] of [["violation", result.violations], ["incomplete", result.incomplete]]) {
    for (const rule of rules) {
      for (const node of rule.nodes) {
        if (node.element !== element) continue;
        const check = node.any[0] || {};
        return { kind, data: check.data || {}, message: check.message || rule.help };
      }
    }
  }
  return { kind: "passes", data: {}, message: "" };
}"""

APPLY = """(element, attributes) => {
  const previous = {};
  for (const [name, value] of Object.entries(attributes)) {
    if (name === "style") {
      // Added after what the element already sets, so that other styles stay.
      previous[name] = element.getAttribute("style");
      const kept = (previous[name] || "").trim().replace(/;?$/, ";");
      element.setAttribute("style", previous[name] ? `${kept} ${value}` : value);
    } else if (name === "text") {
      previous[name] = document.querySelector("title") ? document.title : null;
      document.title = value;
    } else {
      previous[name] = element.getAttribute(name);
      element.setAttribute(name, value);
    }
  }
  return previous;
}"""

REVERT = """(element, previous) => {
  for (const [name, value] of Object.entries(previous)) {
    if (name === "text") {
      if (value === null) document.querySelector("title")?.remove();
      else document.title = value;
    } else if (value === null) {
      element.removeAttribute(name);
    } else {
      element.setAttribute(name, value);
    }
  }
}"""


# Which group of buttons an element belongs to, and its place in it. The group id is
# a script property, so the page's HTML is unchanged.
PLACE = """(element) => {
  let box = element.parentElement || element;
  while (box.children.length === 1 && box.parentElement) box = box.parentElement;
  box.__a11yGroup ||= String(Math.random());
  const buttons = [...box.querySelectorAll("button, [role=button], input[type=button]")];
  return { group: box.__a11yGroup, position: buttons.indexOf(element) + 1 };
}"""


def find_element(page: Page, selector: str) -> ElementHandle | None:
    """Resolve a stored selector, where " >>> " steps into a frame or shadow root."""
    scope = page.main_frame
    element = None
    for part in selector.split(" >>> "):
        if element is not None:
            scope = element.content_frame() or element
        element = scope.query_selector(part)
        if element is None:
            return None
    return element


class _FirstTag(HTMLParser):
    tag = ""
    attributes: dict = {}

    def handle_starttag(self, tag, attrs):
        if not self.tag:
            self.tag, self.attributes = tag, dict(attrs)


def identity(html: str) -> tuple:
    parser = _FirstTag()
    parser.feed(html)
    kept = tuple(
        (name, parser.attributes[name])
        for name in IDENTITY_ATTRIBUTES
        if name in parser.attributes
    )
    return (parser.tag, *kept)


def apply_fix(element: ElementHandle, attributes: dict[str, str]) -> Callable[[], None]:
    previous = element.evaluate(APPLY, attributes)
    return lambda: element.evaluate(REVERT, previous)


def check_element(element: ElementHandle, rule_id: str) -> str:
    """Return why the element still fails the rule, or "" if it passes."""
    failure = _check(element, [rule_id, *ALSO_CHECK.get(rule_id, [])])
    if failure or rule_id not in ("image-alt", "role-img-alt"):
        return failure
    # An image's text may be the only name of the link or button around it.
    parent = element.evaluate_handle("e => e.closest('a[href], button')").as_element()
    if parent and (failure := _check(parent, ["link-name", "button-name"])):
        return f"The link or button containing this image has no name: {failure}"
    return ""


def contrast_data(element: ElementHandle) -> dict:
    """What axe knows about the element's colours: kind, data and message."""
    return _in_frame(element, CONTRAST_DATA, element)


def _check(element: ElementHandle, rules: list[str]) -> str:
    return _in_frame(element, CHECK_RULES, [element, rules])["summary"]


def _in_frame(element: ElementHandle, script: str, arg) -> dict:
    frame = element.owner_frame()
    if not frame.evaluate("() => Boolean(window.axe)"):
        frame.wait_for_function(INJECT_AXE, timeout=FRAME_TIMEOUT_MS)
    handle = frame.wait_for_function(script, arg=arg, timeout=FRAME_TIMEOUT_MS * 2)
    return handle.json_value()
