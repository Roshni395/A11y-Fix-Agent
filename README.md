# A11y Fix Agent

Audits websites for WCAG accessibility violations and proposes fixes with an AI agent.

The scanner loads a page in headless Chromium and scrolls it to the bottom, so that
lazy-loaded images and sections are there. It stops after 40 screens on a page that
keeps growing, and adds a warning. Then it runs
[axe-core](https://github.com/dequelabs/axe-core) with the WCAG 2.0, 2.1 and 2.2 A/AA
rules, and stores the results in SQLite with a snapshot of the page. The fix agent
reopens a scanned page, writes fixes with Gemini or Groq, and checks each one with axe.

## Fix agent

Choose a provider in `.env` and set its key. Both have free tiers.

| `FRONTEND_ORIGINS` | `["http://localhost:5173", "http://127.0.0.1:5173"]` | JSON list of origins allowed by CORS |
| `LLM_PROVIDER` | Key | Default model |
|----------------|-----|---------------|
| `gemini` (default) | `GEMINI_API_KEY` | `gemini-3.5-flash-lite` |
| `groq` | `GROQ_API_KEY` | `qwen/qwen3.8-27b` (a preview model) |

On a per-minute limit or a busy server the agent waits and retries. When the daily quota
is used up, or retries run out, it stops calling the model: cached answers still apply,
other elements are `not_attempted`, and the summary gives `elements_done`,
`elements_total` and `stopped_reason`. Run the job again later to continue.

Then:

```powershell
$job = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/scan/1/fix
Invoke-RestMethod "http://127.0.0.1:8000/jobs/$($job.job_id)" | ConvertTo-Json -Depth 5
Invoke-RestMethod http://127.0.0.1:8000/scan/1/fixes | ConvertTo-Json -Depth 5
```

`POST /scan/{id}/fix` returns `202` with a `job_id` straight away. `GET /jobs/{job_id}`
gives `status` (`queued`, `running`, `done` or `failed`), `progress` (`done` and `total`
elements), the `summary` once done, and an `error` if the job failed.

`POST /scan/{id}/fix` takes an optional body `{"max_elements": 5}`. Only the first 5 fixable
elements are processed, images first. The other fixable ones are `not_attempted` with the
reason "Beyond the limit", and elements of unsupported rules are still recorded. `progress`
and `elements_total` count only what the limit lets through. Leave it out to process all.

`POST /jobs/{job_id}/cancel` stops a job. A queued job is cancelled at once. A running one
stops before its next element and finishes as `cancelled`: what was done is kept, and the
rest is `not_attempted` with the reason "Cancelled.". A finished job returns `409`.

Jobs run one at a time, with one model call at a time. Posting again for a scan that is
already queued or running returns the same job. Stopping the server ends the current job,
which is then reported as `failed` with the code `interrupted`. Run a single server
process, since the queue is held in memory.

| Rules fixed | What is set |
|-------------|-------------|
| `image-alt` | `alt` (empty for decorative images) |
| `role-img-alt` | `aria-label`, or `aria-hidden` for decorative ones |
| `button-name`, `link-name`, `label`, `select-name` | `aria-label` |
| `frame-title` | `title` |
| `html-has-lang`, `document-title` | `lang`, the `<title>` text |
| `color-contrast` | an inline `style` with `color` only, calculated, with no model |

Other rules are recorded as `not_supported`.

### Colour contrast

Text colour is fixed by calculation, using the colours and required ratio that axe reports
for the element. The module [`contrast.py`](backend/app/fixer/contrast.py) holds the WCAG
luminance and ratio, the closest passing colour, and CIEDE2000. The colour keeps its hue and
saturation and changes only in lightness: darker on a light background, lighter on a dark
one, by the smallest amount that reaches the required ratio plus 0.05. The colour is added
to the element's own `style` and axe checks it again. If the page's CSS still wins, it is
tried once more with `!important`. Each fix stores the old and new colour, both ratios, the
required ratio and the colour difference (`delta_e`, CIEDE2000) in `contrast`.

Elements whose background axe cannot determine (an image or gradient) are `not_supported`
with axe's reason. Colour fixes can be approved or rejected but not edited.


| Status | Meaning |
|--------|---------|
| `verified` | Passes axe and the guardrails. **Not** a check that the text is accurate |
| `third_party` | Inserted by an ad network (a host in `backend/app/ad_domains.txt`, or inside its iframe). Not sent to the model |
| `needs_review` | Not applied: confidence below 0.7, or an image or link text uses a name or phrase found only in nearby text (the page title, main heading, image caption and the image's own link do not count as nearby) |
| `failed` | See `reason`: rejected three times, or the element changed |
| `not_supported` | Rule outside this version |
| `not_attempted` | The model stopped being available before this element |

### How one element is processed

The loop in [`backend/app/fixer/graph.py`](backend/app/fixer/graph.py):

```mermaid
flowchart TD
    start([element]) --> gather[gather context]
    gather --> lookup{lookup both caches: cached draft?}
    lookup -- yes --> review
    lookup -- "no, image rule, role unknown" --> classify[classify image role]
    lookup -- "no, other rule or role cached" --> draft
    classify -- role --> draft[draft fix]
    classify -- unreadable answer --> classify
    draft -- answer --> review[review: guardrails and confidence]
    draft -- unreadable answer --> draft
    review -- accepted --> apply[apply to page and re-run axe]
    review -- "guardrail rejects, with reason" --> draft
    review -- "confidence below 0.7" --> needs([needs_review])
    apply -- passes --> verified([verified])
    apply -- "still fails: revert, with reason" --> draft
    classify -. "model error or 3rd attempt" .-> failed([failed])
    draft -. "model error or 3rd attempt" .-> failed
    review -. "3rd attempt rejected" .-> failed
    apply -. "3rd attempt rejected" .-> failed
```

If a rejected answer came from the cache and the image has no role yet, the retry goes
through `classify` first.

- Elements are handled in this order: the site's own images, then other elements, then
  ad network content last. A tracking pixel (an `img` of 2px or less) gets `alt=""` without
  the model. Elements no longer found on the reopened page are skipped; they do not count
  as done or use up `max_elements`.
- Each element gets one attempt and up to two retries, with the rejection reason passed back.
- Buttons in one group that are given the same name are numbered by position.
- Only the attributes above can be written, because page content is untrusted input to
  the model.
- Two caches. An image's **role** and visible text are keyed by the image bytes only, so
  the same image is classified once. A **drafted fix** is keyed by element or image, rule
  and surrounding context. The summary reports `classification_cache_hits` and
  `draft_cache_hits`.
- A role depends partly on where an image is used. A reused role is therefore given to the
  model as a hint that it may override.
- Delete the `fixcache` and `classificationcache` tables after changing prompts or models.
- `violations_before` and `violations_after` are measured on the reopened page, which may
  differ from the stored scan.
- The fixed HTML is saved beside the screenshot as `*.fixed.html`. It does not include
  iframe contents, and it contains the site's own scripts, so open it with care.
- Page text and element screenshots are sent to the chosen provider. On Gemini's free tier
  Google may use them to improve its products, so only fix public pages.
- Token counts for every model call are written to the server console.

## Review

The agent's `status` is never changed by a person. Their decision is kept apart, in
`review_decision` (`pending`, `approved`, `edited` or `rejected`), with `edited_text` and
`reviewed_at`, so agreement with the agent can be measured later.

| Endpoint | |
|----------|--|
| `POST /fixes/{id}/approve` | Accepts the proposal. A fix that is not `verified` is first re-checked with axe on the live page |
| `POST /fixes/{id}/edit` with `{"text": "..."}` | Uses the person's text instead, after re-checking it with axe. Empty text marks an image decorative |
| `POST /fixes/{id}/reject` | Records the rejection. A fix already applied during the run is only marked |
| `GET /fixes/{id}/screenshot` | The element's screenshot, when there is one |
| `GET /scan/{id}/job` | The latest fix job for a scan |

A failed re-check returns `422` with `verification_failed` and changes nothing. While a
job is running for the scan these endpoints return `409` with `job_running`. Running the
fix job again replaces the fixes, and their decisions with them. `FRONTEND_ORIGINS` lists
the only origins allowed by CORS (default: the Vite dev server on port 5173).

## Setup (Windows PowerShell, Python 3.11+)

Run all commands from the project root. `requirements.txt` holds what the server needs;
`requirements-dev.txt` adds the test tools. To only run the server, install the former.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv\Scripts\python.exe -m playwright install chromium
Copy-Item .env.example .env
```

To scan pages on your own machine or network, set `ALLOW_PRIVATE_URLS=true` in `.env`.

## Run

```powershell
.\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Interactive API docs: http://127.0.0.1:8000/docs

```powershell
$scan = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/scan -ContentType "application/json" -Body '{"url":"https://example.com"}'
$scan | ConvertTo-Json -Depth 6
Invoke-RestMethod "http://127.0.0.1:8000/scan/$($scan.scan_id)" | ConvertTo-Json -Depth 6
```

## Dashboard

React, Vite and Tailwind, in `frontend/`. Start the backend first, then:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Scan a URL, start a fix job, then review each fix. Set
`VITE_API_URL` if the backend is not on `http://127.0.0.1:8000`.

| Page | What it shows |
|------|---------------|
| Scan `/` | URL input and recent scans; then the results and the fix job's progress |
| History `/history` | Every scan, with failing elements before and after |
| Review `/review` | Scans that have fixes; approve, edit or reject each one |
| Evaluation `/evaluation` | Test-split role accuracy, unanswered images, tokens and blind ratings, read from `data/eval` |
| Label `/label`, Rate `/rate` | The gold dataset and blind rating (below) |

The pages read `GET /scans` and `GET /eval/summary`, and a job's live `statuses` counts.

**Accessibility score.** The scan page's ring is this project's own measure, not a WCAG
level: passed rules ÷ (passed rules + failed rules weighted critical 4, serious 3,
moderate 2, minor 1), rounded down. 90 and up is "Good", 70 and up "Needs work".

**Review keys.** With a fix card focused: `A` approve, `E` edit, `R` reject.

**Themes.** Light and dark, following the system until the header button is used. All
colours are tokens in `frontend/src/index.css`; animations stop when the system asks for
reduced motion.

**Accessibility.** The dashboard aims at WCAG 2.2 AA. `npm test` in `frontend/` runs axe on
every page in jsdom, and checks the contrast of every colour token pair in both themes.
`backend/tests/test_dashboard_a11y.py` (part of `pytest`) builds the app and runs axe with
contrast and target size, and checks reflow at 320px, in a real browser, in both themes; it
is skipped without npm and `node_modules`. Automated checks do not cover everything, such
as how a screen reader reads each page.

Type check: `npx tsc -b` in `frontend/`.

## Gold dataset

A set of real images labelled by people, used to measure how well the agent classifies
images. Everything lives in `data/gold/`, which is not committed.

**Collect.** List public content pages in `data/gold/urls.txt`, one per line (lines
starting with `#` are comments), then:

```powershell
$env:PYTHONPATH = "backend"
.\venv\Scripts\python.exe -m app.gold.collect            # --target 360 --per-page 15 --per-site 15 --seed 42
.\venv\Scripts\python.exe -m app.gold.collect --report   # the report only
.\venv\Scripts\python.exe -m app.gold.collect --trim     # first cut each site's groups to --per-site
.\venv\Scripts\python.exe -m app.gold.collect --revisit  # visit pages again, even ones already visited
```

Pages are opened one at a time, with the scanner's URL checks and proxy, and a pause of
3 to 5 seconds between them. Each page is scrolled to the bottom first, like a scan.
Only one collector can run on the folder at a time. Images fall into three alt groups: no `alt` attribute,
human-written alt, and `alt=""`. The site's alt is reference only, never a label.

On each page, up to 15 eligible images are picked at random. The seed is fixed, so the
same seed picks the same images. The groups take turns, so a page gives each group an
equal share where it has images of that group. A group the page lacks leaves its turns
to the others. Each group is capped at a third of the target, and at 15 per site, so
one site cannot fill a group. Collection stops at the target.

`--trim` applies the per-site cap to images already collected. It keeps a random 15 of
each site's group, with the seed, and deletes the rest with their files. It refuses if
any of the images it would remove are labelled. `--revisit` looks at every page again,
which picks up images a page did not show before. Images already kept count as
duplicates.

For each image it keeps, it saves:

- the image file, to `images/`
- a screenshot of the element, to `screenshots/`
- a line in `index.jsonl` with the page URL, the site's alt and the same context the fixer gathers

These images are skipped:

- images smaller than 20px
- hidden images, tracking pixels and blank placeholders
- invisible placeholders: a `data:` SVG that draws nothing (a lazy-load stand-in), a
  declared width or height of 10000 or more (a sheet laid over the page), or
  `pointer-events: none` (clicks pass straight through it)
- images from ad networks
- images already collected (the same file on another page)
- alt text that is generic ("image", "photo") or a file name

Each page and its skip counts go to `pages.jsonl`. Running it again continues where it
stopped. The report shows:

- candidates per site and per alt group
- skips by reason
- each labeller's count per role, and their skips
- once you have labelled, how the site's alt compares with your labels: `alt=""` labelled
  non-decorative, human alt labelled decorative, and what no-alt images were labelled as

**Label.** Open http://localhost:5173/label and enter your name. The page shows one image
at a time, with its screenshot, the site's alt and the context. Keys: `1` decorative,
`2` informative, `3` functional, `4` text-image, `5` complex, `S` skip, `Z` undo. Each
label is saved with the name and a timestamp in `labels.jsonl`. No AI suggestion is
shown, and nobody sees another person's labels. A second labeller enters a different
name and gets their own queue.

**Repeat pass.** To measure how consistent one labeller is, make a second pass over 50
of their images in a new random order:

```powershell
.\venv\Scripts\python.exe -m app.gold.passes --from Roshni --name roshni-pass2   # --count 50 --seed 7
```

Then label at `/label` under the name `roshni-pass2`. Only those 50 images appear, and
the first-pass labels are never shown.

**Agreement.** Cohen's kappa on the images both labelled (skips left out), between two
people or between two passes:

```powershell
.\venv\Scripts\python.exe -m app.gold.kappa                              # if there are exactly two labellers
.\venv\Scripts\python.exe -m app.gold.kappa --a Roshni --b roshni-pass2
```

It also prints the confusion matrix and the label counts per class.

**A friend's labels.** A friend can label without running the app. Export 50 of your
labelled images (skips left out, random with seed 42):

```powershell
.\venv\Scripts\python.exe -m app.gold.friend export     # --from Roshni --count 50 --seed 42
```

This writes `data/gold/exports/friend-labelling-<id>.zip`. It holds `index.html`, a
single page with the images inside it, plus `RULES.txt` and `README.txt`. The page needs
no network and sends nothing. It uses the same keys as `/label`, shows the rules, and
gives no hints. Your labels are not in it. Progress is kept in the friend's browser.
**Download labels** saves `labels.json`. When they send it back:

```powershell
.\venv\Scripts\python.exe -m app.gold.friend import path\to\labels.json   # --name if theirs is taken
.\venv\Scripts\python.exe -m app.gold.friend kappa                         # --friend NAME --with Roshni
```

The import checks the file against its export. It refuses images not in the export, an
image labelled twice, unknown roles and a name that already has labels.

## Link rule

Whether an image sits in a link decides a lot, so one rule is applied everywhere: the
fixer, evaluation variants B and C, the label audit and the labelling cards. It is worked
out from the saved HTML (`app/fixer/links.py`):

- `in_link`: the image is inside a link or button
- `link_has_own_text`: that link or button has text, an `aria-label` or an
  `aria-labelledby` besides the image (a `title` alone does not count)
- `link_to_self`: the link only leads to an image file, a `File:` page or a gallery anchor
  (`#...`, or the page's own URL with a fragment)

Then: `link_to_self` means the link is ignored and the role comes from the content; in a
link with its own text, **decorative**; in a link with nothing else, **functional**. An
image the link does not settle is judged by its content and is never functional.

In the fixer, a decorative one is settled without a model call, and a functional one skips
the classification and is drafted as functional. A draft or classification that breaks the
rule is rejected and asked again with the reason.

**Label audit.** List the labels that contradict the link facts:

```powershell
.\venv\Scripts\python.exe -m app.gold.audit                                # --labeller Roshni
```

**Auto-label.** The images the rule settles (decorative or functional) do not need a human
label. This gives each one the rule's answer, recorded as `auto: link rule`; a skip and a
label that already agrees are left alone, and the old labels stay in `labels.jsonl`:

```powershell
.\venv\Scripts\python.exe -m app.gold.audit --auto-label
```

**Re-check.** What is left are the images the rule leaves to their content that you labelled
functional. Make a pass of only those, offering decorative, informative, text-image and
complex (keys 1-4):

```powershell
.\venv\Scripts\python.exe -m app.gold.audit --make-pass Roshni-recheck --content-only --replace-pass
```

Label it at `/label` under the name `Roshni-recheck` (the card shows the link facts). When it
is finished, one command copies the new labels over yours, makes the rating set again from
them (not if anyone has rated), and runs the whole evaluation, stopping cleanly at the daily
quota:

```powershell
.\venv\Scripts\python.exe -m app.evaluation after-recheck
```

To copy the labels over without the rest, use `python -m app.gold.audit --apply Roshni-recheck`.

**Content-only export.** For a friend to judge only what the images show:

```powershell
.\venv\Scripts\python.exe -m app.gold.friend export --content-only --exclude-labelled-by Ayush
.\venv\Scripts\python.exe -m app.gold.friend kappa --by-link     # also split by what the rule settles
```

It holds only images the link rule does not settle, offers decorative, informative,
text-image and complex (keys 1-4), and shows the link facts on each card.

## Evaluation

Offline, from `data/gold`: no live sites are visited. For every image you labelled
(skips left out), the same model, at temperature 0, writes a role and an alt text in
three ways:

- **A** the image only
- **B** the image and its saved context
- **C** the full agent pipeline (context, role classification, guardrails), without
  applying anything to a page

The provider and model come from `.env`. The site's own alt is never given to any
variant: every `alt` attribute is removed from the saved HTML, and so is any other
attribute that repeats it (a link's `title`, an `aria-label`). Captions, file names and
surrounding text stay, as the real tool sees them. The report says in how many images the
alt's words still appear in that kept text.

SVG, AVIF and GIF files cannot be sent as they are. SVG is drawn in the browser, AVIF and
GIF use their first frame, and all are sent as PNG on a grey background (saved in
`data/eval/images/`). If conversion fails the element screenshot is used. The source of
each image is recorded, and the report gives the metrics with and without these images.

```powershell
$env:PYTHONPATH = "backend"
.\venv\Scripts\python.exe -m app.evaluation run                  # --labeller Roshni --limit N --variants ABC --retry-failed
.\venv\Scripts\python.exe -m app.evaluation report               # prints the tables, saves data/eval/report.md
.\venv\Scripts\python.exe -m app.evaluation run --variants C2    # the fixed pipeline
.\venv\Scripts\python.exe -m app.evaluation compare              # A, B, C, C2 on test and dev
```

`run` makes one call at a time and keeps every call and result under `data/eval/`. When
the daily quota is used up it stops cleanly; run it again later and it continues, even in
the middle of an image. A changed model in `.env` starts a new run folder. The 60 images
to rate are done first. A failed answer is kept and not retried unless `--retry-failed`.

**C2, dev and test.** C2 is the pipeline after the fixes in
[docs/diagnosis.md](docs/diagnosis.md), stored beside C's earlier results. C's saved results
were made before the fixes (commit 61aff4f), so do not pass `--retry-failed` with C: it would
overwrite them with the new pipeline. `compare` splits the labelled images in half, stratified
by label (seed 42), and saves the split to `data/eval/split.json`. Debug on dev only.

**Metrics** (against your labels, per variant): role accuracy, macro-F1 (over the roles
given or expected at least once), the confusion matrix, decorative precision and recall,
guardrail rejections, tokens and average latency. An image the pipeline fails or holds
back for review counts as wrong; accuracy over answered images is shown beside it. The
pipeline also follows the [link rule](#link-rule) hard: a decorative image in a link with
text is settled without a model call, and a lone image in a link is drafted as functional.
Variant B is told the link facts and what they settle; A never sees them. The report counts
the shortcuts and how often each variant and your labels match the rule.

**The report.** Headline numbers are role accuracy and the other metrics on the images judged
by content, and the blind ratings. The images the link rule settles are shown in their own
tables and are not part of the headline.

**Blind rating.** `python -m app.evaluation rating-set` fixes 60 non-decorative images
(random, seed 42, from your labels only); `run` does it too. Open
http://localhost:5173/rate and enter your name. Each image comes with its context and the
three alt texts in a random order, with no variant names. Rate accuracy and usefulness from
1 to 5 and tick "contains made-up info". The order is kept on the server, and ratings go to
`data/eval/ratings.jsonl` with the variant behind each one. Only `report` unblinds them and
averages per variant, using only the images actually rated (not all 60) and saying how many
there were in the table title. An image appears once all three variants have run.

## Test

```powershell
.\venv\Scripts\python.exe -m pytest -v
```

## API

`POST /scan` with `{"url": "..."}` returns `201`:

```json
{
  "scan_id": 1,
  "url": "https://example.com",
  "final_url": "https://example.com/",
  "created_at": "2026-12-01T12:00:00Z",
  "warnings": [],
  "violations": [
    {
      "rule_id": "image-alt",
      "impact": "critical",
      "wcag_tags": ["wcag2a", "wcag111"],
      "help": "Images must have alternative text",
      "help_url": "https://dequeuniversity.com/rules/axe/...",
      "nodes": [
        { "selector": "img", "html": "<img src=\"a.png\">", "failure_summary": "..." }
      ]
    }
  ],
  "incomplete": [],
  "passes_count": 24,
  "axe_version": "4.14.1",
  "screenshot_path": "data/snapshots/3f2a....png"
}
```

- `incomplete` lists checks axe could not decide, which need manual review. It has the same
  shape as `violations`.
- `passes_count` is the number of rules that passed, not the number of elements.
- `screenshot_path` is a full-page PNG, relative to the project root. It is `null` if the
  capture failed, with the reason in `warnings`.
- The page HTML is stored in the `page_html` database column and is not returned by the API.
  It does not include the contents of iframes.

A database created before these fields existed has no columns for them (this also
applies to the review fields and `screenshot_path` on fixes). Delete `a11y.db`
and it is recreated on the next request.

In `selector`, ` >>> ` marks a step into an iframe or shadow root.

`GET /scan/{scan_id}` returns a stored scan. Failed scans are not stored.

Errors have the form `{"error": {"code": "...", "message": "..."}}`:

| Status | Code | Meaning |
|--------|------|---------|
| 422 | `invalid_request` | The request body or path is wrong |
| 422 | `invalid_url` | Not a usable `http` or `https` URL |
| 422 | `blocked_address` | The URL leads to a local or private address |
| 404 | `not_found` | No such scan |
| 502 | `page_blocked` | The site refused the browser or returned a bot-check page |
| 502 | `tls_error` | The site's certificate could not be verified. It is never ignored |
| 502 | `http_error` | The page returned another 4xx or 5xx status |
| 502 | `unreachable` | DNS or connection failure |
| 504 | `timeout` | `DOMContentLoaded` or the audit took too long |
| 503 | `llm_not_configured` | The chosen provider's API key is not set |
| 500 | `scan_failed` | The browser failed |

## Settings

| Variable | Default | |
|----------|---------|--|
| `DATABASE_URL` | `sqlite:///./a11y.db` | |
| `DATA_DIR` | `data` | Screenshots are saved in its `snapshots` folder |
| `SCAN_TIMEOUT_SECONDS` | `30` | Applies to page load and, separately, to the audit. A page that reaches `DOMContentLoaded` but not `load` is scanned with a warning |
| `NETWORK_IDLE_TIMEOUT_SECONDS` | `10` | After this the page is scanned anyway, with a warning |
| `ALLOW_PRIVATE_URLS` | `false` | Turns off the private address block. Local development only |
| `LLM_PROVIDER` | `gemini` | `gemini` or `groq` |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | | The chosen provider's key |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Must accept image input |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | Must accept image input |

## Browser

Pages are loaded in headless Chromium with a desktop Chrome user agent, a 1366x768
viewport and the `en-IN` locale. The scanner does not hide that it is automated, solve
CAPTCHAs or try to get past bot protection. Sites that refuse it are reported as blocked.

## Security

All browser traffic goes through a local filtering proxy. It resolves each host, rejects
addresses that are not publicly routable, and connects to the address it checked, so
redirects, subresources and DNS rebinding are covered. The API has no authentication or
rate limiting, so do not expose it publicly.

## Limitations

- Block detection is a best guess based on status codes, connection errors, page titles and
  known bot-check markers. Check the screenshot when a result looks unexpectedly clean.
- Automated checks find only some accessibility problems. A clean result does not mean a
  page conforms to WCAG.

## Third-party code

`backend/app/vendor/axe.min.js` is axe-core 4.14.1, licensed under MPL-2.0
(see `axe-core.LICENSE` next to it).
