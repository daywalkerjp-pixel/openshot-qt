#!/usr/bin/env python3
"""Apply PixVerse Edition changes to an extracted official OpenShot build.

Used by .github/workflows/build-pixverse-edition.yml. The main_window.py
patch blocks below are copied verbatim from the drop-in installer
(tools/pixverse-addon/install.py); anchors must match exactly once or
nothing is changed. Also copies the Animated Title font-path files from
the animated-title-font-paths branch checkout.

License: GPLv3 or later (same as OpenShot). Powered by PixVerse.
"""
import argparse
import base64
import hashlib
import os
import pathlib
import shutil
import sys

MARKER = "actionPixVerseGenerate"

TRIGGER_ANCHOR = (
    "    def actionGenerate_trigger(self, checked=True):\n"
    "        self.generation_service.action_generate_trigger(checked=checked)\n")
TRIGGER_BLOCK = TRIGGER_ANCHOR + '''
    def actionPixVerseGenerate_trigger(self, checked=True):
        # Hosted-provider generation dialog (PixVerse add-on).
        # Imported lazily so startup does not pay for it.
        from windows.pixverse_generate import PixVerseGenerateDialog

        assets_dir = os.path.join(info.USER_PATH, "pixverse-output")
        os.makedirs(assets_dir, exist_ok=True)
        # Offer image files already in Project Files as references.
        reference_images = []
        try:
            for file_obj in File.filter():
                data = getattr(file_obj, "data", {}) or {}
                if str(data.get("media_type", "")).lower() != "image":
                    continue
                path = file_obj.absolute_path()
                if path and os.path.isfile(path):
                    reference_images.append(
                        (os.path.basename(path), path))
        except Exception:
            reference_images = []
        # Non-modal, single instance: reopening raises the same
        # dialog (queue/status/worker intact) instead of stacking
        # a second one. Closing it only hides it; a running
        # generation still imports into Project Files.
        dialog = getattr(self, "_pixverse_dialog", None)
        if dialog is None:
            dialog = PixVerseGenerateDialog(
                assets_dir, self,
                reference_images=reference_images)
            dialog.media_generated.connect(
                self.filesView.add_file)
            self._pixverse_dialog = dialog
        else:
            dialog.refresh_reference_images(reference_images)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
'''

ACTION_ANCHOR = (
    "        self.actionGenerate.triggered.connect("
    "self.actionGenerate_trigger)\n")
ACTION_BLOCK = ACTION_ANCHOR + '''
        self.actionPixVerseGenerate = QAction(_("Generate with PixVerse..."), self)
        self.actionPixVerseGenerate.setObjectName("actionPixVerseGenerate")
        self.actionPixVerseGenerate.setIcon(QIcon(sparkle_icon_path))
        self.actionPixVerseGenerate.setShortcut(QKeySequence("Ctrl+Shift+G"))
        self.actionPixVerseGenerate.setShortcutContext(Qt.ApplicationShortcut)
        self.actionPixVerseGenerate.triggered.connect(self.actionPixVerseGenerate_trigger)

        # Top-level Generate menu: local ComfyUI generation plus hosted
        # providers. Inserted before the View menu.
        self.menuGenerate = QMenu(_("Generate"), self)
        self.menuGenerate.setObjectName("menuGenerate")
        self.menuGenerate.addAction(self.actionGenerate)
        self.menuGenerate.addAction(self.actionPixVerseGenerate)
        self.menuBar().insertMenu(self.menuView.menuAction(), self.menuGenerate)

        # PixVerse Edition startup splash video (click/key skips;
        # OPENSHOT_PIXVERSE_SPLASH=0 disables). Never blocks startup.
        try:
            from windows.pixverse_splash import show_splash
            show_splash(self)
        except Exception:
            pass
'''


def patch_main_window(path):
    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print("main_window.py already patched")
        return
    for anchor in (TRIGGER_ANCHOR, ACTION_ANCHOR):
        if text.count(anchor) != 1:
            sys.exit("anchor found %d times (expected 1): %r"
                     % (text.count(anchor), anchor[:60]))
    text = text.replace(TRIGGER_ANCHOR, TRIGGER_BLOCK, 1)
    text = text.replace(ACTION_ANCHOR, ACTION_BLOCK, 1)
    compile(text, str(path), "exec")
    path.write_text(text, encoding="utf-8")
    print("patched", path)


EXPECTED_SPLASH_SHA256 = "5cfae6fbf77d23d6da298cbcabca822108a88db5ece1d0ffd3fcd704505ef1b1"
EXPECTED_SPLASH_SIZE = 6549289


def copy_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    print("copy", src, "->", dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True,
                    help="dir containing windows/main_window.py")
    ap.add_argument("--pixverse-src", required=True,
                    help="src/ of the pixverse-generate-prototype checkout")
    ap.add_argument("--font-src", required=True,
                    help="src/ of the animated-title-font-paths checkout")
    args = ap.parse_args()
    root = pathlib.Path(args.root)
    if not (root / "windows" / "main_window.py").exists():
        sys.exit("windows/main_window.py not found under %s" % root)
    pix = pathlib.Path(args.pixverse_src)
    font_src = pathlib.Path(args.font_src)
    font_rel = [
        "blender/scripts/base.py.in", "blender/scripts/blinds.py.in",
        "blender/scripts/colors.py.in", "blender/scripts/dissolve.py.in",
        "blender/scripts/earth.py.in", "blender/scripts/explode.py.in",
        "blender/scripts/fly_by_1.py.in",
        "blender/scripts/fly_by_two_titles.py.in",
        "blender/scripts/glare.py.in", "blender/scripts/glass_slider.py.in",
        "blender/scripts/neon_curves.py.in",
        "blender/scripts/rotate_360.py.in",
        "blender/scripts/slide_left_to_right.py.in",
        "blender/scripts/wireframe_text.py.in",
        "blender/scripts/zoom_clapboard.py.in",
        "windows/views/blender_listview.py",
    ]
    # ---- Pre-validation: everything is checked before any change ----
    for rel in ("windows/pixverse_generate.py",
                "windows/pixverse_splash.py",
                "classes/pixverse_client.py",
                "classes/pixverse_job_manager.py"):
        if not (pix / rel).exists():
            sys.exit("pixverse source missing: %s" % (pix / rel))
    # Splash video: raw mp4, or base64 parts under ../assets (the
    # push channel is text-only, so the repo stores base64 parts).
    splash_mp4 = pix / "windows" / "pixverse_splash.mp4"
    splash_parts = sorted((pix.parent / "assets").glob(
        "pixverse_splash.mp4.b64.*"))
    if not splash_mp4.exists() and not splash_parts:
        sys.exit("splash video missing: %s (and no base64 parts)"
                 % splash_mp4)
    main_window = root / "windows" / "main_window.py"
    mw_text = main_window.read_text(encoding="utf-8", errors="replace")
    if MARKER not in mw_text:
        for name, anchor in (("trigger", TRIGGER_ANCHOR),
                             ("action", ACTION_ANCHOR)):
            if mw_text.count(anchor) != 1:
                sys.exit("anchor %s count != 1; aborting before changes"
                         % name)
    # Upstream PR #6316 (develop/Daily) already ships a font picker
    # (blender XML type="font"); overwriting with the PR #6311-era
    # files would roll it back. Only apply the font fix to bases
    # that lack the picker (e.g. official 4.3.0).
    blender_xml = list((root / "blender").glob("*.xml"))
    has_picker = any('type="font"' in x.read_text(
        encoding="utf-8", errors="replace") for x in blender_xml)
    if has_picker:
        # Require the full upstream picker configuration; a partial
        # mix of old/new font code must stop the build.
        required = [root / "windows" / "blender_font.py",
                    root / "classes" / "blender_font_fallback.py",
                    root / "blender" / "scripts" / "base.py.in"]
        missing = [str(r) for r in required if not r.exists()]
        base_in = required[2]
        if base_in.exists() and "def load_font" not in base_in.read_text(
                encoding="utf-8", errors="replace"):
            missing.append(str(base_in) + " (load_font)")
        if missing:
            sys.exit("incomplete upstream font picker config: %s"
                     % ", ".join(missing))
    else:
        for rel in font_rel:
            if not (font_src / rel).exists():
                sys.exit("font-fix file missing: %s" % (font_src / rel))
    # ---- Apply: all validation passed ----
    # validate splash before any copy (no partial changes)
    if splash_mp4.exists():
        _splash_data = splash_mp4.read_bytes()
    else:
        _splash_data = base64.b64decode(
            b"".join(p.read_bytes() for p in splash_parts))
    if len(_splash_data) < 12 or _splash_data[4:8] != b"ftyp":
        sys.exit("splash video is not a valid MP4; nothing copied")
    if (len(_splash_data) != EXPECTED_SPLASH_SIZE
            or hashlib.sha256(_splash_data).hexdigest()
            != EXPECTED_SPLASH_SHA256):
        sys.exit("splash checksum mismatch; nothing copied")
    copy_file(pix / "windows" / "pixverse_generate.py",
              root / "windows" / "pixverse_generate.py")
    copy_file(pix / "classes" / "pixverse_client.py",
              root / "classes" / "pixverse_client.py")
    copy_file(pix / "classes" / "pixverse_job_manager.py",
              root / "classes" / "pixverse_job_manager.py")
    copy_file(pix / "windows" / "pixverse_splash.py",
              root / "windows" / "pixverse_splash.py")
    splash_dst = root / "windows" / "pixverse_splash.mp4"
    if splash_mp4.exists():
        copy_file(splash_mp4, splash_dst)
    else:
        splash_dst.parent.mkdir(parents=True, exist_ok=True)
        splash_dst.write_bytes(_splash_data)
        print("decoded splash video from", len(splash_parts),
              "base64 parts ->", splash_dst)
    if has_picker:
        print("upstream font picker detected; skipping font overwrite")
    else:
        for rel in font_rel:
            copy_file(font_src / rel, root / rel)
    patch_main_window(root / "windows" / "main_window.py")
    print("PixVerse Edition changes applied to", root)


if __name__ == "__main__":
    main()
