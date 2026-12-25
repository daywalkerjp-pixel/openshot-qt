# PixVerse video generation dialog — prototype (mock-first)

Status: prototype on the `pixverse-generate-prototype` branch of the fork,
wired into the main window (Generate menu -> "Generate with PixVerse...",
Ctrl+Shift+G). Verified end to end in mock mode inside OpenShot 4.3.0
(menu -> dialog -> mock generation -> file appears in Project Files).
No network calls and no credits are used in mock mode. The real API
client is still a skeleton and has not been exercised.

## Why

OpenShot 4.3 already ships a Generate dialog backed by a local ComfyUI
server (`windows/generate.py`, `classes/generation_service.py`,
`classes/generation_queue.py`, templates in `comfyui/`). This prototype
explores the same user flow against a hosted provider instead:
prompt in a dialog -> generate -> download -> add to Project Files,
the way CapCut integrates its own generator.

## Files

- `src/classes/pixverse_client.py`
  - `MockPixVerseClient`: offline submit/poll simulation; writes a local
    sample MP4 (ffmpeg testsrc2) so the full dialog/import flow works.
  - `PixVerseClient`: real PixVerse OpenAPI skeleton
    (`https://app-api.pixverse.ai`, `API-KEY` + `Ai-trace-id` headers,
    text/image generate, result polling, image upload, download).
    **Not yet exercised against the real API.**
  - `estimate_credits()`: rough per-second estimate for the confirmation
    step only; PixVerse decides actual billing.
- `src/windows/pixverse_generate.py`
  - `PixVerseGenerateDialog`: prompt, model, duration, aspect, quality,
    optional reference image, audio toggle, mock toggle (default ON),
    API key field (disabled in mock mode), credit estimate, progress
    bar with cancel, `media_generated(path)` signal on success.

## Important constraint

PixVerse **API credits are separate from PixVerse Web / CPP credits**.
An API key comes from https://platform.pixverse.ai and needs its own
balance. The dialog states this next to the key field and in the
confirmation prompt.

## Main window wiring (done)

`windows/main_window.py` gains a top-level **Generate** menu (inserted
before View) holding the existing ComfyUI `actionGenerate` (Ctrl+G) and
the new `actionPixVerseGenerate` (Ctrl+Shift+G).
`actionPixVerseGenerate_trigger` lazily imports the dialog, points it at
`<USER_PATH>/pixverse-output`, and connects `media_generated` to
`filesView.add_file` — the existing import entry point also used for
command-line file arguments in `classes/app.py`.

Note from testing: the mock sample is an embedded MP4, not an ffmpeg
call. The packaged app runs with a modified library path that breaks
the system ffmpeg, and Windows users may not have ffmpeg on PATH.

## Before this could become a PR

1. Decide integration shape with maintainers: a second provider behind
   the existing Generate dialog / `GenerationService` queue is likely
   cleaner than a separate dialog. This prototype keeps the dialog
   separate only to prove the flow quickly.
2. Store the API key in the OS keyring (never in the project file or
   plain settings). Prototype keeps it in memory only.
3. Verify the real API end to end (models offered, duration/quality
   limits, status codes, error shapes, actual credit rates) and fix
   `estimate_credits` to match published pricing.
4. Reference image from Project Files / current frame export, not only
   a file picker.
5. Optional: place the imported clip at the playhead.
6. i18n strings, tests for the client request/response handling with a
   fake transport.

## Backend decision: official CLI first (2026-12-25)

Researched after the first prototype push:

- The developer API (platform.pixverse.ai) bills a **separate API
  credit pool** (official pricing doc: 225 credits = USD 1; V7 720p =
  16 credits/s). Web/CPP credits cannot be spent through it, and only
  PixVerse's own models (V7/V6/C1/V5.x) are offered -- no Seedance,
  Kling, Veo or Wan.
- The official PixVerse CLI (`npm i -g pixverse`, OAuth device login)
  spends the account's **normal Web/CPP credits** and exposes
  third-party models hosted by PixVerse (Seedance 2.0/2.5, Kling,
  Veo 3.1, Wan 3.0, ...; verified against CLI v1.5.1
  `capabilities --json` and `create video --help`).

Decision: for a fork release aimed at individual creators, the CLI is
the primary backend. The dialog now offers three backends -- Mock
(default, spends nothing), PixVerse CLI (recommended), and developer
API key (kept for completeness). `CliPixVerseClient` drives
`create video --no-wait --json`, polls `task status --json`
(done=1, failed=7/8/17 per the CLI contract), and downloads via
`asset download --dest`. JSON fields are parsed defensively because
the exact schema is not a documented contract; verified end to end
against a fake CLI, not yet against a real credit-spending run.

Real-run verification (2026-12-25): Seedance 2.0 Fast, 5s, 720p,
16:9, no audio via `CliPixVerseClient` against the authenticated
CLI. Submit returned `cost_credits: 135`; account balance went
44,460 -> 44,325 (daily 60 + bonus 75), confirming CLI generation
spends normal account credits. One defect found and fixed: the
media CDN URL from `task status` returns HTTP 403 to a plain fetch,
so download now prefers `asset download` and only falls back to
the URL. Downloaded file verified: 1280x720, H.264, yuv420p, 5.04s.

## PixVerse-specific dialog + official logo (2026-12-25)

Director decision: because the PixVerse CLI also reaches the
third-party models PixVerse hosts (Seedance, Kling, Veo, Wan), a
PixVerse-specific dialog is sufficient -- no generic multi-provider
abstraction needed for the fork release.

The dialog header now shows the official PixVerse logo, downloaded
from the official brand page (https://pixverse.ai/en/brand, "free to
download and use"): horizontal color logo, white wordmark for dark
themes and dark wordmark for light themes, selected by palette
lightness at runtime, next to a "Powered by PixVerse" header line.
The logo PNGs are rendered from the official SVGs and embedded as
base64 in the dialog module so it stays self-contained; artwork is
unmodified per the brand guidelines. PixVerse is a trademark of its owner; this
fork is not affiliated with or endorsed by PixVerse.

GUI end-to-end verification (2026-12-25): OpenShot 4.3.0 AppImage,
Generate > Generate with PixVerse..., Seedance 2.0 Fast, 5s, 720p,
CLI backend. First attempt failed with exit 127: the packaged app
exports its own LD_LIBRARY_PATH/PYTHON* variables and the CLI's node
runtime inherited them. `CliPixVerseClient` now strips
LD_LIBRARY_PATH, LD_PRELOAD, PYTHONHOME and PYTHONPATH from the
child environment. After the fix: generation completed in the
dialog (100%, "Imported: pixverse-seedance-2.0-fast-....mp4"), the
clip appeared in Project Files with thumbnail, balance moved
44,325 -> 44,190 (135 credits), file verified 1280x720 H.264
yuv420p 5.04s. The full path menu -> dialog -> CLI generation ->
asset import is verified.

Polish (2026-12-25): (1) Settings persist via QSettings
(backend/model/duration/aspect/quality/audio/CLI path; never the
API key or prompt). (2) CLI backend checks the program exists
(shutil.which / executable file) and, when missing, shows install
+ login guidance and disables Generate instead of failing in a
subprocess. (3) Image files already in Project Files are offered
in a "Project image" picker that fills the reference path; the
main window collects them via File.filter() media_type=image.
Verified standalone: picker fills path, missing-CLI guidance +
disabled Generate, found-CLI re-enables, settings round-trip.

Reference-image verification (2026-12-25): local-file upload via
CLI --image failed in this VM with a TLS EPROTO error on the upload
endpoint (egress proxy; same failure seen in earlier Canvas asset
uploads) and spent no credits (balance unchanged 44,190). Using an
image already in the PixVerse account by ID (442225617250947, the
snowy-street reference) succeeded: Seedance 2.0 Fast 5s 720p,
135 credits, balance 44,190 -> 44,055, reference composition
preserved with a forward dolly. So the reference path works; local
upload remains unverified only in this proxied environment and is
documented as a troubleshooting item in the guide. Also fixed:
Windows npm .cmd shim launch via cmd.exe in CliPixVerseClient
(unverified on real Windows). Full user guide added:
docs/pixverse-generate-guide.md (EN/JA how-to, tips, FAQ).
