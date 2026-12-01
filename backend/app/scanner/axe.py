from pathlib import Path

AXE_SOURCE = (Path(__file__).parents[1] / "vendor" / "axe.min.js").read_text(
    encoding="utf-8"
)
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
FRAME_TIMEOUT_MS = 5000

# These run through wait_for_function because, unlike evaluate, it accepts a timeout.
INJECT_AXE = f"""() => {{
{AXE_SOURCE}
;return true;
}}"""
RUN_AXE = f"""async (tags) => {{
{AXE_SOURCE}
;const result = await window.axe.run(document, {{ runOnly: {{ type: "tag", values: tags }} }});
return {{
  violations: result.violations,
  incomplete: result.incomplete,
  passes_count: result.passes.length,
  axe_version: result.testEngine.version,
}};
}}"""
