# PixVerse video generation dialog — prototype (mock-first)

Status: prototype on the `pixverse-generate-prototype` branch of the fork.
Not wired into the main window yet; mock mode only has been exercised.
No network calls and no credits are used in mock mode.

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

## Wiring into the main window (next step, not done yet)

Next to the existing `actionGenerate` (Ctrl+G, ComfyUI) in
`windows/main_window.py`, add e.g. "Generate with PixVerse..." that opens
the dialog with the project assets folder and imports the result:

```python
from windows.pixverse_generate import PixVerseGenerateDialog

def actionPixVerseGenerate_trigger(self, checked=True):
    dialog = PixVerseGenerateDialog(self._project_assets_dir(), self)
    dialog.media_generated.connect(self.filesView.add_file)
    dialog.exec_()
```

`filesView.add_file(path)` is the existing import entry point
(also used for command-line file arguments in `classes/app.py`).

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
