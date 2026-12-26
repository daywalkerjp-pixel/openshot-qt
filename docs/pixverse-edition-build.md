# PixVerse Edition all-in-one packages (unofficial derivative)

Beginner-friendly builds of OpenShot with two community changes baked in,
so users do not need to patch anything by hand:

1. **PixVerse Generate add-on** (this branch) — Generate > Generate with
   PixVerse... (Ctrl+Shift+G), Powered by PixVerse. One-time setup:
   Node.js 22.12+, `npm install -g pixverse`, `pixverse auth login`.
   Generation spends the user's PixVerse account credits.
2. **Animated Title system-font paths** (`animated-title-font-paths`
   branch, upstream PR #6311) — Japanese/CJK system fonts selectable for
   Blender 3D titles (Blender 5.0+ required).

## How the packages are built

openshot-qt is Python, so the packages are the **official release
binaries** with the changed Python files applied — no recompilation.
`.github/workflows/build-pixverse-edition.yml` does this on GitHub
Actions for all three platforms:

| Platform | Official base | Package |
|---|---|---|
| Linux x86_64 | `OpenShot-v<ver>-x86_64.AppImage` | `OpenShot-<ver>-PixVerse-Edition-x86_64.AppImage` |
| Windows x64 | `OpenShot-v<ver>-x86_64.exe` (portable install) | `OpenShot-<ver>-PixVerse-Edition-windows-x64-portable.zip` |
| macOS x64 (Rosetta on Apple Silicon) | `OpenShot-v<ver>-x86_64.dmg` | `OpenShot-<ver>-PixVerse-Edition-macos-x64.zip` |

`.github/scripts/apply_pixverse_edition.py` copies the two PixVerse
modules and the 16 font-fix files, then patches `windows/main_window.py`
at two exact anchors. If an anchor does not match exactly once, the
build fails instead of shipping a broken package — that is the signal
that a new OpenShot version changed the surrounding code and the patch
needs updating.

## Running a build

Actions tab > "Build PixVerse Edition (unofficial derivative)" > Run workflow.
Set `openshot_version` (default 4.3.0). Leave `release_tag` empty to get
the three packages as workflow artifacts only, or set it (for example
`v4.3.0-pixverse.1`) to publish them as a GitHub Release on this fork.

## Honest limitations

- **Unsigned packages.** Windows SmartScreen ("More info > Run anyway")
  and macOS Gatekeeper (right-click > Open the first time) will warn.
  Code-signing certificates and Apple notarization are out of scope.
- The macOS package is the official Intel build; Apple Silicon runs it
  through Rosetta, same as official OpenShot.
- The Windows package is a portable zip: unzip anywhere and run
  `openshot-qt.exe`. No installer, no admin rights.
- This is an unofficial derivative, not affiliated with or endorsed by
  OpenShot Studios or PixVerse. The in-dialog PixVerse logo is the
  official file from https://pixverse.ai/en/brand, unmodified.
- License: GPLv3 or later, same as OpenShot. Corresponding source is
  this repository's `pixverse-generate-prototype` and
  `animated-title-font-paths` branches.

## 日本語メモ

初心者向け全部入りパッケージのビルド手順です。公式バイナリーに
PixVerse add-onと日本語フォント修正のPythonファイルだけを適用して
再パッケージします（再コンパイルなし）。GitHub Actionsの
「Build PixVerse Edition」ワークフローを手動実行し、release_tagを
入れるとforkのReleasesに3OS分が公開されます。未署名のため
Windows SmartScreen／macOS Gatekeeperの警告が出ることは
リリースノートに明記済みです。
