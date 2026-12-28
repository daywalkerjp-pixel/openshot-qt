#!/usr/bin/env python3
"""Install / uninstall the PixVerse Generate add-on into OpenShot.

Powered by PixVerse. This drop-in installer copies two Python modules
into an existing OpenShot installation and applies a small, anchored
text patch to windows/main_window.py (Generate menu entry). It never
overwrites blindly:

- every anchor must match exactly once, otherwise nothing is changed;
- main_window.py is backed up to main_window.py.pixverse-backup;
- re-running is idempotent (already-installed is detected);
- --uninstall restores the backup and removes the two modules.

Usage:
    python install.py                 # auto-detect OpenShot, install
    python install.py --path <dir>    # OpenShot install/src directory
    python install.py --uninstall [--path <dir>]
    python install.py --dry-run       # report only, change nothing

Tested against OpenShot 4.3.x (develop 48a66d7 anchors). Other
versions work only if the same anchors exist; the installer refuses
otherwise instead of corrupting the installation.

License: GPLv3 or later (same as OpenShot).
"""

import argparse
import base64
import glob
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = [
    (os.path.join("src", "windows", "pixverse_generate.py"),
     os.path.join("windows", "pixverse_generate.py")),
    (os.path.join("src", "classes", "pixverse_client.py"),
     os.path.join("classes", "pixverse_client.py")),
    (os.path.join("src", "classes", "pixverse_job_manager.py"),
     os.path.join("classes", "pixverse_job_manager.py")),
    (os.path.join("src", "windows", "pixverse_splash.py"),
     os.path.join("windows", "pixverse_splash.py")),
]
BACKUP_SUFFIX = ".pixverse-backup"
EXPECTED_SPLASH_SHA256 = "5cfae6fbf77d23d6da298cbcabca822108a88db5ece1d0ffd3fcd704505ef1b1"
EXPECTED_SPLASH_SIZE = 6549289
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



def splash_bytes():
    """Return splash MP4 bytes from the raw file or b64 parts.

    Raises ValueError on corrupt/missing material so callers can
    validate before changing anything.
    """
    raw = os.path.join(HERE, "src", "windows", "pixverse_splash.mp4")
    if os.path.isfile(raw):
        with open(raw, "rb") as handle:
            data = handle.read()
    else:
        parts = sorted(glob.glob(os.path.join(
            HERE, "assets", "pixverse_splash.mp4.b64.*")))
        if not parts:
            raise ValueError("splash video missing (no MP4, no parts)")
        encoded = b""
        for part in parts:
            with open(part, "rb") as handle:
                encoded += handle.read()
        try:
            data = base64.b64decode(encoded, validate=False)
        except Exception as exc:
            raise ValueError("splash base64 corrupt: %s" % exc)
    if len(data) < 12 or data[4:8] != b"ftyp":
        raise ValueError("splash video is not a valid MP4")
    if (len(data) != EXPECTED_SPLASH_SIZE
            or hashlib.sha256(data).hexdigest()
            != EXPECTED_SPLASH_SHA256):
        raise ValueError("splash video checksum mismatch")
    return data

def candidate_roots():
    """Common OpenShot locations; each may be the app dir or its src."""
    home = os.path.expanduser("~")
    roots = []
    if sys.platform.startswith("win"):
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)",
                                    r"C:\Program Files (x86)"),
                     os.path.join(home, "AppData", "Local", "Programs")):
            roots.append(os.path.join(base, "OpenShot Video Editor"))
    elif sys.platform == "darwin":
        roots += ["/Applications/OpenShot Video Editor.app/Contents/Resources",
                  os.path.join(home, "Applications",
                               "OpenShot Video Editor.app/Contents/Resources")]
    else:
        roots += ["/usr/lib/openshot-qt", "/usr/share/openshot-qt",
                  "/opt/openshot-qt",
                  os.path.join(home, ".local", "share", "openshot-qt")]
    return roots


def find_src_root(path=None):
    """Return the directory containing windows/main_window.py."""
    candidates = [path] if path else candidate_roots()
    for candidate in candidates:
        if not candidate:
            continue
        for root in (candidate, os.path.join(candidate, "src"),
                     os.path.join(candidate, "usr", "bin"),
                     os.path.join(candidate, "lib", "openshot-qt")):
            if os.path.isfile(os.path.join(root, "windows",
                                           "main_window.py")) and \
                    os.path.isdir(os.path.join(root, "classes")):
                return root
    return None


def patch_text(text):
    """Apply both anchored patches; raise ValueError if unsafe."""
    if MARKER in text:
        return None  # already installed
    for anchor in (TRIGGER_ANCHOR, ACTION_ANCHOR):
        count = text.count(anchor)
        if count != 1:
            raise ValueError(
                "anchor found %d times (expected 1): %r..."
                % (count, anchor[:60]))
    text = text.replace(TRIGGER_ANCHOR, TRIGGER_BLOCK, 1)
    text = text.replace(ACTION_ANCHOR, ACTION_BLOCK, 1)
    compile(text, "main_window.py", "exec")  # syntax check before write
    return text


def install(root, dry_run=False):
    main_window = os.path.join(root, "windows", "main_window.py")
    with open(main_window, encoding="utf-8") as handle:
        original = handle.read()
    try:
        patched = patch_text(original)
    except ValueError as exc:
        print("REFUSED: %s" % exc)
        print("This OpenShot version does not match the supported "
              "anchors (tested: 4.3.x). Nothing was changed.")
        return 2
    if patched is None:
        print("Already installed in %s (marker found)." % root)
        # Still refresh the two modules so upgrades apply.
    # Validate every source and the splash material BEFORE any
    # copy, so a corrupt asset cannot leave a partial install.
    try:
        splash = splash_bytes()
        for source_rel, _dest_rel in MODULES:
            source = os.path.join(HERE, source_rel)
            if not os.path.isfile(source):
                raise ValueError("missing module: %s" % source)
            with open(source, encoding="utf-8") as handle:
                compile(handle.read(), source, "exec")
    except (ValueError, SyntaxError) as exc:
        print("REFUSED: %s. Nothing was changed." % exc)
        return 2
    actions = []
    for source_rel, dest_rel in MODULES:
        actions.append(("copy", os.path.join(HERE, source_rel),
                        os.path.join(root, dest_rel)))
    actions.append(("splash", "pixverse_splash.mp4",
                    os.path.join(root, "windows",
                                 "pixverse_splash.mp4")))
    if patched is not None:
        actions.append(("backup", main_window, main_window + BACKUP_SUFFIX))
        actions.append(("patch", main_window, None))
    for kind, source, dest in actions:
        print("%s %s%s" % (kind, source, (" -> " + dest) if dest else ""))
        if dry_run:
            continue
        if kind == "splash":
            with open(dest, "wb") as handle:
                handle.write(splash)
        elif kind == "copy":
            shutil.copyfile(source, dest)
        elif kind == "backup":
            if not os.path.exists(dest):
                shutil.copyfile(source, dest)
        elif kind == "patch":
            tmp = source + ".pixverse-tmp"
            with open(tmp, "w", encoding="utf-8", newline="") as handle:
                handle.write(patched)
            os.replace(tmp, source)
    print("Dry run only; nothing changed." if dry_run else
          "Installed. Restart OpenShot, then Generate > "
          "Generate with PixVerse... (Ctrl+Shift+G).")
    print("One-time CLI setup: npm install -g pixverse && "
          "pixverse auth login")
    return 0


def uninstall(root, dry_run=False):
    main_window = os.path.join(root, "windows", "main_window.py")
    backup = main_window + BACKUP_SUFFIX
    if os.path.isfile(backup):
        print("restore %s -> %s" % (backup, main_window))
        if not dry_run:
            shutil.copyfile(backup, main_window)
            os.remove(backup)
    else:
        print("No backup found; main_window.py left as-is. "
              "Remove the PixVerse blocks manually if present.")
    for dest_rel in [d for _s, d in MODULES] + [
            os.path.join("windows", "pixverse_splash.mp4")]:
        dest = os.path.join(root, dest_rel)
        if os.path.isfile(dest):
            print("remove %s" % dest)
            if not dry_run:
                os.remove(dest)
    print("Dry run only; nothing changed." if dry_run else
          "Uninstalled. Restart OpenShot.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--path", help="OpenShot install or src directory")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = find_src_root(args.path)
    if not root:
        print("OpenShot installation not found. Pass --path pointing to "
              "the folder that contains windows/main_window.py "
              "(for example the 'src' folder of an OpenShot install, "
              "or an extracted AppImage's usr/bin).")
        return 2
    print("OpenShot source root: %s" % root)
    if args.uninstall:
        return uninstall(root, args.dry_run)
    return install(root, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
