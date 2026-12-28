"""
 @file
 @brief "Generate with PixVerse" dialog (prototype, mock-first).

 Flow: prompt/settings -> credit estimate + confirmation -> background
 submit/poll with progress + cancel -> download into the project assets
 folder -> emit `media_generated(path)` so the main window can add the
 file to Project Files (same hand-off the Animated Title dialog uses).

 Backends: Mock (default; no network, no credits, imports a local
 sample MP4), PixVerse CLI (recommended: official `pixverse` CLI with
 the user's own account login, spends normal Web/CPP credits, and
 exposes third-party models such as Seedance/Kling/Veo/Wan), and the
 developer API key (platform.pixverse.ai; API credits are a separate
 pool and only PixVerse's own models are available). The API key is
 kept in memory only here; production should store it in the OS
 keyring, never in the project file.

 @section LICENSE
 Copyright (c) 2008-2026 OpenShot Studios, LLC
 This file is part of OpenShot Video Editor (http://www.openshot.org),
 licensed under the GNU General Public License v3 or later.
"""

import base64
import os
import shutil
import time
import uuid

try:  # OpenShot runtime
    from qt_api import (QApplication, QCheckBox, QComboBox, QDialog,
                        QEvent, QFileDialog,
                        QHBoxLayout, QIcon, QLabel, QLineEdit, QMessageBox,
                        QPixmap, QPlainTextEdit, QProgressBar, QPushButton,
                        QSettings, QSpinBox, Qt, QThread, QVBoxLayout, QWidget,
                        pyqtSignal)
    from classes.pixverse_job_manager import JobManager
    from classes.pixverse_client import (CliPixVerseClient,
                                         GenerationRequest,
                                         MockPixVerseClient, PixVerseClient,
                                         estimate_credits)
except ImportError:  # standalone prototype/demo
    try:
        from PySide6.QtCore import (QEvent, QSettings, Qt, QThread,
                                       Signal as pyqtSignal)
        from PySide6.QtGui import QIcon, QPixmap
        from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox,
                                       QDialog,
                                       QFileDialog, QHBoxLayout, QLabel,
                                       QLineEdit, QMessageBox, QPlainTextEdit,
                                       QProgressBar, QPushButton, QSpinBox,
                                       QVBoxLayout, QWidget)
    except ImportError:
        from PyQt5.QtCore import QEvent, QSettings, Qt, QThread, pyqtSignal
        from PyQt5.QtGui import QIcon, QPixmap
        from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox,
                                     QDialog,
                                     QFileDialog, QHBoxLayout, QLabel,
                                     QLineEdit, QMessageBox, QPlainTextEdit,
                                     QProgressBar, QPushButton, QSpinBox,
                                     QVBoxLayout, QWidget)
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from classes.pixverse_job_manager import JobManager
    from classes.pixverse_client import (CliPixVerseClient,
                                         GenerationRequest,
                                         MockPixVerseClient, PixVerseClient,
                                         estimate_credits)


try:
    from qt_api import (QAbstractItemView, QColor, QFont, QImage,
                        QListWidget, QListWidgetItem, QPainter,
                        QScrollArea, QSize, QSizePolicy)
except Exception:
    try:
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QColor, QFont, QImage, QPainter
        from PySide6.QtWidgets import (QAbstractItemView, QListWidget,
                                       QListWidgetItem, QScrollArea, QSizePolicy)
    except ImportError:
        from PyQt5.QtCore import QSize
        from PyQt5.QtGui import QColor, QFont, QImage, QPainter
        from PyQt5.QtWidgets import (QAbstractItemView, QListWidget,
                                     QListWidgetItem, QScrollArea, QSizePolicy)



def estimate_bpm(audio_path):
    """Measure tempo with whatever is installed; None if unverifiable.

    CHRISTMAS DIMENSION lesson: never guess BPM. If no estimator is
    available, return None so the caller can say so instead of
    writing an invented number into the prompt.
    """
    try:
        import librosa
        y, sr = librosa.load(audio_path, sr=None, mono=True)
        tempo = librosa.beat.beat_track(y=y, sr=sr)[0]
        bpm = float(tempo[0]) if hasattr(tempo, "__len__") else float(tempo)
        return bpm if bpm > 0 else None
    except Exception:
        pass
    aubio = shutil.which("aubio")
    if aubio:
        try:
            import subprocess
            out = subprocess.run(
                [aubio, "tempo", audio_path], capture_output=True,
                text=True, encoding="utf-8", errors="replace")
            values = [float(tok) for tok in out.stdout.split()
                      if tok.replace(".", "", 1).isdigit()]
            if values:
                return values[-1]
        except Exception:
            pass
    return None


def srt_to_mv_prompt(text, bpm=None):
    """Convert SRT cues into a timed lip-sync MV prompt.

    Keeps each cue's exact start/end so the reference audio and the
    prompt share the same 0-second origin (the CHRISTMAS DIMENSION
    lesson: register both together, aligned to the first lyric line).
    """
    import re
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0]*3600 + g[1]*60 + g[2] + g[3]/1000.0
        end = g[4]*3600 + g[5]*60 + g[6] + g[7]/1000.0
        lines = [ln.strip() for ln in block.splitlines()
                 if ln.strip() and "-->" not in ln and not ln.strip().isdigit()]
        if lines:
            cues.append((start, end, " ".join(lines)))
    if not cues:
        return ""
    out = ["Lip-sync music video. The singer performs to the reference audio; "
           "mouth movements match each timed lyric line exactly. "
           "Only the singer's mouth moves; keep the face large enough to read lip sync. "
           "Register the reference audio together with this prompt, both aligned to 0s at the first lyric line."]
    if bpm:
        out.append("Song tempo: %.1f BPM (measured). Keep lip sync and "
                   "movement on this tempo; do not drift." % bpm)
    for start, end, line in cues:
        out.append(f"[{start:.2f}s-{end:.2f}s] Sing: \"{line}\"")
    return "\n".join(out)


def parse_srt_cues(text):
    import re
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0]*3600 + g[1]*60 + g[2] + g[3]/1000.0
        end = g[4]*3600 + g[5]*60 + g[6] + g[7]/1000.0
        lines = [ln.strip() for ln in block.splitlines()
                 if ln.strip() and "-->" not in ln and not ln.strip().isdigit()]
        if lines:
            cues.append([start, end, " ".join(lines)])
    return cues


def _norm_lyric(text):
    import re
    return re.sub(r"[^0-9a-z\u3040-\u30ff\u4e00-\u9fff]", "", text.lower())


def align_lyrics_to_srt(srt_text, lyrics_text):
    """Replace misheard SRT text with the real lyrics, keeping timings.

    Suno etc. give exact lyrics but no timings; Whisper gives timings
    but mishears. Align lyric lines to cues in order, using fuzzy
    matching to skip instrumental cues and repeated sections.
    Returns (aligned_srt_text, matched, total_lyric_lines).
    """
    import difflib
    cues = parse_srt_cues(srt_text)
    lyrics = [ln.strip() for ln in lyrics_text.splitlines()
              if ln.strip() and not ln.strip().startswith(("[", "(", "#"))]
    if not cues or not lyrics:
        return srt_text, 0, len(lyrics)
    matched = 0
    li = 0
    for cue in cues:
        if li >= len(lyrics):
            break
        # Look ahead a few lyric lines for the best fuzzy match, so a
        # skipped or repeated line does not derail the whole song.
        best_j, best_score = li, -1.0
        for j in range(li, min(li + 4, len(lyrics))):
            score = difflib.SequenceMatcher(
                None, _norm_lyric(cue[2]), _norm_lyric(lyrics[j])).ratio()
            if score > best_score:
                best_j, best_score = j, score
        if best_score >= 0.35:
            cue[2] = lyrics[best_j]
            matched += 1
            li = best_j + 1
        # else: likely instrumental / ad-lib cue; keep Whisper text.
    def fmt(t):
        h = int(t // 3600); m = int(t % 3600 // 60); sec = t % 60
        return "%02d:%02d:%06.3f" % (h, m, sec)
    out = []
    for i, (start, end, line) in enumerate(cues, 1):
        out.append("%d\n%s --> %s\n%s" % (
            i, fmt(start).replace(".", ","), fmt(end).replace(".", ","), line))
    return "\n\n".join(out) + "\n", matched, len(lyrics)

def mv_motion_md(srt_text, bpm=None, motif=""):
    """Export the MV plan as Motion.md (shot order, timing, transitions).

    Format inspired by OpenMotion's Motion.md: a Markdown design sheet
    shared by video generation, typography overlay and jingle templates.
    Technique reference only; no third-party template content is copied.
    """
    plan_text, prompts = mv_director_plan(srt_text, bpm=bpm, motif=motif)
    lines = ["# Motion.md - MV plan", ""]
    lines.append("- BPM: %s" % (("%.1f (measured)" % bpm) if bpm else "unverified; cut on lyric line heads"))
    if motif:
        lines.append("- Motif: %s" % motif)
    lines += ["", "## Shots", ""]
    for i, pr in enumerate(prompts, 1):
        lines.append("### Shot %d" % i)
        lines.append(pr)
        lines.append("")
    lines += ["## Typography", "",
              "- Lyric lines enter on the beat grid (SRT cue heads).",
              "- Decisive lines use glyph-zoom: start on part of a glyph, pull back to the full line.",
              "- Keep faces and mouths unobstructed; pull back during instrumental gaps.",
              "", "## Transitions", "",
              "- Cut on bar heads; continue from the previous last frame.",
              "- Studio jingle opener before shot 1 when a logo template is selected.", ""]
    return "\n".join(lines)

def mv_director_plan(srt_text, bpm=None, motif=""):
    """Build an MV section plan from SRT cues (template-based, offline).

    Director: structure from cue density/gaps, motif repetition.
    Cameraman: shot size and camera move per section, wide-to-narrow
    convergence, lip-sync sections keep the face readable, gaps
    (instrumental) breathe with wide shots. BPM, when measured,
    sets the bar grid; never invented.
    Returns (plan_text, segment_prompts).
    """
    cues = parse_srt_cues(srt_text)
    if not cues:
        return "", []
    total = cues[-1][1]
    bar = (60.0 / bpm * 4) if bpm else None
    # Sections: split on gaps >= 4s (instrumental / structure change)
    sections = []
    current = [cues[0]]
    for prev, cue in zip(cues, cues[1:]):
        if cue[0] - prev[1] >= 4.0:
            sections.append(current)
            current = [cue]
        else:
            current.append(cue)
    sections.append(current)
    n = len(sections)
    moves = ["slow dolly in toward the subject, background parallax shifting",
             "arc left around the subject, keeping framing",
             "tracking shot following the subject alongside",
             "crane up rising above the scene",
             "handheld camera with natural micro-movement",
             "locked-off static camera"]
    plan = []
    prompts = []
    if bpm:
        plan.append("Tempo %.1f BPM measured; one bar = %.2fs. "
                    "Cuts on bar heads." % (bpm, bar))
    else:
        plan.append("BPM unverified; cut on lyric line heads.")
    if motif:
        plan.append("Motif: %s (repeat and vary; do not illustrate "
                    "lyrics literally)." % motif)
    for i, section in enumerate(sections):
        start, end = section[0][0], section[-1][1]
        frac = start / total if total else 0
        if i == 0:
            role, size = "Opening / presentation", "wide shot"
        elif frac > 0.85:
            role, size = "Finale / resolution", "close-up"
        elif frac > 0.6:
            role, size = "Climax", "medium close-up"
        elif frac > 0.35:
            role, size = "Build / turn", "medium shot"
        else:
            role, size = "Accumulation", "medium wide shot"
        move = moves[i % len(moves)]
        if size == "close-up":
            move = "slow dolly in toward the subject, background parallax shifting"
        lines = " / ".join(c[2] for c in section)
        plan.append("[%.2fs-%.2fs] %s | %s | %s | lyrics: %s"
                    % (start, end, role, size, move, lines))
        prompt = (
            "Lip-sync MV segment %.2fs-%.2fs (%s). %s, %s. "
            "Continue seamlessly from the previous segment's last frame. "
            "Only the singer's mouth moves, matching the reference audio "
            "exactly; others keep mouths closed. Face large enough to "
            "read lip sync. Motivated practical light, natural depth "
            "of field. Sing: \"%s\""
            % (start, end, role, size, move, lines))
        if motif:
            prompt += " Motif: %s." % motif
        if bpm:
            prompt += " Tempo %.1f BPM; stay on the beat." % bpm
        prompts.append(prompt)
    return "\n".join(plan), prompts


def srt_cue_prompts(text):
    """One prompt per SRT cue, for queued segment generation."""
    import re
    prompts = []
    for block in re.split(r"\n\s*\n", text.strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0]*3600 + g[1]*60 + g[2] + g[3]/1000.0
        end = g[4]*3600 + g[5]*60 + g[6] + g[7]/1000.0
        lines = [ln.strip() for ln in block.splitlines()
                 if ln.strip() and "-->" not in ln and not ln.strip().isdigit()]
        if lines:
            prompts.append(
                "Lip-sync segment %.2fs-%.2fs. Continue seamlessly from the "
                "previous segment's last frame. The singer sings: \"%s\" "
                "Mouth movements match the reference audio exactly."
                % (start, end, " ".join(lines)))
    return prompts


class _GenerateWorker(QThread):
    progress_changed = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)     # downloaded file path
    failed = pyqtSignal(str)

    def __init__(self, client, request, dest_path, parent=None):
        super().__init__(parent)
        self.client = client
        self.request = request
        self.dest_path = dest_path
        self._cancelled = False
        import threading as _t; self._lock = _t.Lock()

    def cancel(self):
        with self._lock:
            self._cancelled = True

    def run(self):
        try:
            self.progress_changed.emit(2, "Submitting...")
            with self._lock:
                cancelled = self._cancelled
            if cancelled:
                self.failed.emit("Cancelled before submit.")
                return
            result = self.client.submit(self.request)
            while True:
                if self._cancelled:
                    self.failed.emit("Cancelled.")
                    return
                result = self.client.poll(result.video_id)
                if result.status == "succeeded":
                    break
                if result.status == "failed":
                    self.failed.emit(result.error or "Generation failed.")
                    return
                self.progress_changed.emit(
                    max(5, result.progress),
                    "Generating... %d%%" % result.progress)
                # Interruptible wait: cancel must not wait out the
                # full poll interval (looked like a freeze).
                for _ in range(30):
                    if self._cancelled:
                        break
                    time.sleep(0.1)
            self.progress_changed.emit(96, "Downloading...")
            with self._lock:
                cancelled = self._cancelled
            if cancelled:
                self.failed.emit("Cancelled.")
                return
            os.makedirs(os.path.dirname(self.dest_path), exist_ok=True)
            self.client.download(result, self.dest_path)
            self.progress_changed.emit(100, "Done.")
            self.finished_ok.emit(self.dest_path)
        except Exception as exc:  # surfaced in the dialog, never swallowed
            self.failed.emit(str(exc))


# Per-model constraints from the PixVerse CLI capabilities registry
# (pixverse capabilities --json, CLI 1.5.1; pixverse-v7-flash and
# pixverse-v7-480draft follow pixverse-v7). Invalid combinations are
# rejected by the CLI before billing, but the dialog should not offer
# them in the first place.

class _CapabilitiesWorker(QThread):
    """Fetch the live model list from the CLI off the UI thread."""
    done = pyqtSignal(object, object, object, object, object)
    failed = pyqtSignal(str)

    def __init__(self, cli_path, parent=None, mode="video"):
        super().__init__(parent)
        self.cli_path = cli_path
        self.mode = mode

    def run(self):
        try:
            from classes.pixverse_client import CliPixVerseClient
        except ImportError:  # direct module use in tests
            from pixverse_client import CliPixVerseClient
        try:
            client = CliPixVerseClient(self.cli_path, timeout=30)
            (model_ids, constraints, version, defaults,
             rules) = client.fetch_video_capabilities(
                self.mode)
            self.done.emit(model_ids, constraints, version,
                           defaults, rules)
        except Exception as exc:  # fallback list stays in place
            self.failed.emit(str(exc))


# Built-in fallback, used only until/unless the CLI capability
# registry is fetched (see _CapabilitiesWorker). The live list from
# `pixverse capabilities --json` replaces this at dialog open.
EDITION_VERSION = "v4.3.0-pixverse.6"
_WINDOM_LOGO_B64 = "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"

MODEL_CONSTRAINTS = {'pixverse-v7': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60], 'quality': ['480p', '720p', '1080p', '1440p'], 'aspect': ['16:9', '21:9', '4:3', '1:1', '3:4', '9:16', '3:2', '2:3', 'auto']}, 'pixverse-v7-flash': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60], 'quality': ['480p', '720p', '1080p', '1440p'], 'aspect': ['16:9', '21:9', '4:3', '1:1', '3:4', '9:16', '3:2', '2:3', 'auto']}, 'pixverse-v7-480draft': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60], 'quality': ['480p', '720p', '1080p', '1440p'], 'aspect': ['16:9', '21:9', '4:3', '1:1', '3:4', '9:16', '3:2', '2:3', 'auto']}, 'v6': {'duration': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['360p', '540p', '720p', '1080p'], 'aspect': ['16:9', '21:9', '4:3', '1:1', '3:4', '9:16', '3:2', '2:3']}, 'pixverse-c1': {'duration': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['360p', '540p', '720p', '1080p'], 'aspect': ['16:9', '4:3', '1:1', '3:4', '9:16', '3:2', '2:3']}, 'seedance-2.5': {'duration': [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], 'quality': ['480p', '720p', '1080p', '2160p'], 'aspect': ['21:9', '16:9', '4:3', '1:1', '3:4', '9:16', 'auto']}, 'seedance-2.5-flash': {'duration': [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], 'quality': ['720p', '480p'], 'aspect': ['21:9', '16:9', '4:3', '1:1', '3:4', '9:16', 'auto']}, 'seedance-2.5-480draft': {'duration': [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], 'quality': ['480p'], 'aspect': ['21:9', '16:9', '4:3', '1:1', '3:4', '9:16', 'auto']}, 'seedance-2.0-standard': {'duration': [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['480p', '720p', '1080p', '2160p'], 'aspect': ['16:9', '4:3', '1:1', '3:4', '9:16', '21:9']}, 'seedance-2.0-fast': {'duration': [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['480p', '720p'], 'aspect': ['16:9', '4:3', '1:1', '3:4', '9:16', '21:9']}, 'seedance-2.0-mini': {'duration': [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['480p', '720p'], 'aspect': ['16:9', '4:3', '1:1', '3:4', '9:16', '21:9']}, 'minimax-h3': {'duration': [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['768p', '1440p'], 'aspect': ['21:9', '16:9', '4:3', '1:1', '3:4', '9:16', 'auto']}, 'minimax-h3-max': {'duration': [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['480p', '768p', '1080p'], 'aspect': ['21:9', '16:9', '4:3', '1:1', '3:4', '9:16', 'auto']}, 'flux-3.0': {'duration': [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20], 'quality': ['720p', '1080p'], 'aspect': ['auto', '21:9', '2:1', '16:9', '4:3', '1:1', '3:4', '9:16']}, 'wan-3.0': {'duration': [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], 'quality': ['480p', '720p', '1080p'], 'aspect': ['auto', '16:9', '4:3', '1:1', '3:4', '9:16']}, 'happywan': {'duration': [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45], 'quality': ['480p', '720p', '1080p'], 'aspect': ['auto', '21:9', '16:9', '4:3', '1:1', '3:4', '9:16']}, 'gemini-omni-flash': {'duration': [3, 4, 5, 6, 7, 8, 9, 10], 'quality': ['720p'], 'aspect': ['16:9', '9:16']}, 'kling-4.5-preview': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45], 'quality': ['480p', '1080p'], 'aspect': ['16:9', '21:9', '4:3', '1:1', '3:4', '9:16']}, 'kling-4.0': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], 'quality': ['720p', '1080p', '2160p'], 'aspect': ['16:9', '9:16', '3:4', '4:3', '1:1', '21:9']}, 'kling-o3-pro': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['1080p'], 'aspect': ['16:9', '9:16', '1:1']}, 'kling-o3-standard': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['720p'], 'aspect': ['16:9', '9:16', '1:1']}, 'kling-o3-4k': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['2160p'], 'aspect': ['16:9', '9:16', '1:1']}, 'kling-3.0-pro': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['1080p'], 'aspect': ['16:9', '9:16', '1:1']}, 'kling-3.0-standard': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['720p'], 'aspect': ['16:9', '9:16', '1:1']}, 'kling-3.0-4k': {'duration': [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['2160p'], 'aspect': ['16:9', '9:16', '1:1']}, 'grok-imagine-1.5': {'duration': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['480p', '720p', '1080p'], 'aspect': ['16:9', '9:16', '1:1']}, 'grok-imagine': {'duration': [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'quality': ['480p', '720p'], 'aspect': ['16:9', '4:3', '1:1', '9:16', '3:4', '3:2', '2:3']}, 'veo-3.1-lite': {'duration': [4, 6, 8], 'quality': ['720p', '1080p'], 'aspect': ['16:9', '9:16']}, 'veo-3.1-standard': {'duration': [4, 6, 8], 'quality': ['720p', '1080p', '2160p'], 'aspect': ['16:9', '9:16']}, 'veo-3.1-fast': {'duration': [4, 6, 8], 'quality': ['720p', '1080p', '2160p'], 'aspect': ['16:9', '9:16']}}

class _BalanceWorker(QThread):
    done = pyqtSignal(object, object, object)
    failed = pyqtSignal(str)

    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client

    def run(self):
        try:
            total, daily, bonus = self.client.fetch_balance()
            self.done.emit(total, daily, bonus)
        except Exception as exc:
            self.failed.emit(str(exc))


class _TranscribeWorker(QThread):
    """Run a local Whisper CLI to turn audio into an .srt file."""
    done = pyqtSignal(str, str, object)  # srt_path, audio_path, bpm|None
    failed = pyqtSignal(str)

    def __init__(self, tool, audio_path, parent=None):
        super().__init__(parent)
        self.tool_name, self.tool_path = tool
        self.audio_path = audio_path

    def run(self):
        import subprocess
        out_dir = os.path.dirname(os.path.abspath(self.audio_path))
        stem = os.path.splitext(os.path.basename(self.audio_path))[0]
        srt_path = os.path.join(out_dir, stem + ".srt")
        if self.tool_name == "whisper-ctranslate2":
            cmd = [self.tool_path, self.audio_path,
                   "--output_format", "srt",
                   "--output_dir", out_dir]
        else:  # openai-whisper
            cmd = [self.tool_path, self.audio_path,
                   "--output_format", "srt",
                   "--output_dir", out_dir,
                   "--fp16", "False"]
        try:
            kwargs = {}
            if os.name == "nt":
                kwargs["creationflags"] = getattr(
                    subprocess, "CREATE_NO_WINDOW", 0)
            result = subprocess.run(
                cmd, capture_output=True, text=True,
                encoding="utf-8", errors="replace", **kwargs)
            if result.returncode != 0 or not os.path.exists(srt_path):
                tail = (result.stderr or result.stdout or "")[-500:]
                self.failed.emit(
                    "Transcription failed (%s).\n%s" % (self.tool_name, tail))
                return
            self.done.emit(srt_path, self.audio_path,
                           estimate_bpm(self.audio_path))
        except Exception as exc:
            self.failed.emit(str(exc))


class _RefList(QListWidget):
    """Thumbnail list accepting image files dropped from Explorer/Finder."""
    files_dropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(96, 96))
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setFixedHeight(132)
        self.setToolTip("Drop image files here. Order matters: "
                        "first = @image1, second = @image2, ...")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls()
                 if u.toLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()


class PixVerseGenerateDialog(QDialog):
    media_generated = pyqtSignal(str)

    def __init__(self, assets_dir, parent=None, reference_images=None):
        super().__init__(parent)
        self.assets_dir = assets_dir
        # [(label, path)] image files already in Project Files, offered
        # as reference images so users need not hunt for the file again.
        self.reference_images = list(reference_images or [])
        self.worker = None
        self._constraints = dict(MODEL_CONSTRAINTS)
        self._all_models = list(MODEL_CONSTRAINTS)
        self._caps_worker = None
        self.setWindowTitle("Generate Video with PixVerse")
        self.setMinimumWidth(480)
        # Non-modal: the main window must stay usable (minimize,
        # timeline work) while this dialog is open or a generation
        # is running. The dialog instance is kept by the main
        # window and reused; closing only hides it, so a running
        # worker keeps its signal connections and the finished
        # file is still imported into Project Files. Reopening
        # shows the same dialog with queue/status intact.
        self.setModal(False)
        self.setWindowFlags(
            Qt.Window | Qt.WindowTitleHint
            | Qt.WindowSystemMenuHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowCloseButtonHint)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        if parent is not None:
            parent.installEventFilter(self)
        self._build_ui()
        self._restore_settings()
        self._on_mode_changed()
        self._on_backend_changed()
        self._update_estimate()
        self._refresh_capabilities()

    # -- UI ------------------------------------------------------------
    def _logo_pixmap(self):
        # Official PixVerse logo (pixverse.ai/en/brand, free to download
        # and use), embedded as base64 PNG rendered from the official
        # SVG so the dialog stays a single self-contained module:
        # white wordmark on dark themes, dark wordmark on light themes.
        dark_theme = self.palette().window().color().lightness() < 128
        encoded = _LOGO_LIGHT_B64 if dark_theme else _LOGO_BLACK_B64
        pixmap = QPixmap()
        pixmap.loadFromData(base64.b64decode(encoded), "PNG")
        return pixmap

    @staticmethod
    def _field_label(text):
        # Fixed-width label so it stays directly left of its field;
        # a Preferred label in a wide row stretches and the text
        # drifts away from the input it names.
        label = QLabel(text)
        label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        return label

    def _build_ui(self):
        # Scrollable content so small screens (e.g. 10-inch laptops)
        # can always reach the bottom controls.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self._scroll_area = scroll
        try:
            from qt_api import QApplication
        except Exception:
            try:
                from PySide6.QtWidgets import QApplication
            except ImportError:
                from PyQt5.QtWidgets import QApplication
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.resize(min(640, avail.width() - 20),
                        min(900, avail.height() - 40))

        # Brand header: this dialog is PixVerse-specific by design --
        # through the PixVerse CLI it also reaches the third-party
        # models PixVerse hosts (Seedance, Kling, Veo, Wan), so one
        # provider dialog covers the model range.
        header = QHBoxLayout()
        pixmap = self._logo_pixmap()
        if not pixmap.isNull():
            logo_label = QLabel()
            logo_label.setPixmap(pixmap.scaledToHeight(
                36, Qt.SmoothTransformation))
            logo_label.setToolTip("PixVerse")
            header.addWidget(logo_label)
            self.setWindowIcon(QIcon(pixmap))
        powered = QLabel(
            "<b>Powered by PixVerse</b><br>"
            "Generate videos and images with PixVerse models.")
        powered.setWordWrap(True)
        header.addWidget(powered, 1)
        layout.addLayout(header)

        _step = QLabel("<b>1  Choose method</b>")
        _step.setStyleSheet("margin-top:8px;")
        layout.addWidget(_step)
        row = QHBoxLayout()
        row.addWidget(self._field_label("Method"))
        self.mode_combo = QComboBox()
        for label, mode in (
                ("Video (text/image to video)", "video"),
                ("Transition (first + last frame)",
                 "transition"),
                ("Reference (multi-image/video/audio)",
                 "reference"),
                ("Edit source video", "edit"),
            ("Image (text/image to image)", "image"),
                ("Upscale to 2160p", "upscale")):
            self.mode_combo.addItem(label, mode)
        self.mode_combo.currentIndexChanged.connect(
            self._on_mode_changed)
        row.addWidget(self.mode_combo, 1)
        layout.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self._field_label("Source video"))
        self.source_video_edit = QLineEdit()
        self.source_video_edit.setPlaceholderText(
            "For Edit / Upscale")
        row.addWidget(self.source_video_edit, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_source_video)
        row.addWidget(browse)
        cont = QPushButton("Continue from last frame")
        cont.setToolTip("Extract the source video last frame as "
                        "reference for a continuation shot")
        cont.clicked.connect(self._continue_from_last_frame)
        row.addWidget(cont)
        self.source_video_widget = QWidget()
        self.source_video_widget.setLayout(row)
        layout.addWidget(self.source_video_widget)
        for label, attr, placeholder in (
                ("Ref videos", "ref_videos_edit",
                 "Reference only: paths separated by ;"),
                ("Ref audios", "ref_audios_edit",
                 "Reference only: paths separated by ;")):
            row = QHBoxLayout()
            row.addWidget(self._field_label(label))
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            setattr(self, attr, edit)
            row.addWidget(edit, 1)
            widget = QWidget()
            widget.setLayout(row)
            setattr(self, attr + "_widget", widget)
            layout.addWidget(widget)

        _step = QLabel("<b>2  Describe the shot</b>")
        _step.setStyleSheet("margin-top:8px;")
        layout.addWidget(_step)
        layout.addWidget(QLabel("Prompt"))
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setPlaceholderText(
            "Describe the shot: subject, action, camera, lighting...")
        self.prompt_edit.setFixedHeight(90)
        layout.addWidget(self.prompt_edit)
        row = QHBoxLayout()
        self.history_combo = QComboBox()
        self.history_combo.addItem("Prompt history...", "")
        self.history_combo.currentIndexChanged.connect(
            self._on_history_picked)
        row.addWidget(self.history_combo, 1)
        copy_btn = QPushButton("Copy prompt")
        copy_btn.clicked.connect(self._copy_prompt)
        row.addWidget(copy_btn)
        srt_btn = QPushButton("SRT to MV prompt")
        srt_btn.setToolTip("Convert an .srt lyric/dialogue file into a timed lip-sync prompt")
        srt_btn.clicked.connect(self._import_srt_prompt)
        row.addWidget(srt_btn)
        audio_srt_btn = QPushButton("Audio to SRT")
        audio_srt_btn.setToolTip(
            "Transcribe an audio file to SRT with a locally installed "
            "Whisper CLI, then load it as an MV prompt")
        audio_srt_btn.clicked.connect(self._audio_to_srt)
        row.addWidget(audio_srt_btn)
        lyrics_btn = QPushButton("Lyrics align")
        lyrics_btn.setToolTip(
            "Align exact lyrics (e.g. from Suno) onto the loaded SRT "
            "timings, replacing misheard lines")
        lyrics_btn.clicked.connect(self._align_lyrics)
        row.addWidget(lyrics_btn)
        director_btn = QPushButton("MV Director")
        director_btn.setToolTip(
            "Build an MV section plan (structure, shot size, camera) "
            "from the loaded SRT and measured BPM")
        director_btn.clicked.connect(self._mv_director)
        row.addWidget(director_btn)
        layout.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self._field_label("MV motif"))
        self.motif_edit = QLineEdit()
        self.motif_edit.setPlaceholderText(
            "One motif to repeat and vary, e.g. a paper plane in snow")
        row.addWidget(self.motif_edit, 1)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.camera_combo = QComboBox()
        for _label, _text in [('Camera move...', ''), ('Dolly In', 'slow dolly in toward the subject, background parallax shifting'), ('Dolly Out', 'slow dolly out revealing the surroundings'), ('Crash Zoom In', 'crash zoom in, punching into the subject'), ('360 Orbit', '360 orbit around the subject at constant distance'), ('Arc Left', 'arc left around the subject, keeping framing'), ('Bullet Time', 'bullet time: subject frozen, camera orbiting fast'), ('FPV Drone', 'FPV drone shot sweeping through the scene'), ('Whip Pan', 'whip pan to the next subject'), ('Dutch Angle', 'dutch angle, tilted horizon for tension'), ('Crane Up', 'crane up rising above the scene'), ('Handheld', 'handheld camera with natural micro-movement'), ('Static', 'locked-off static camera'), ('POV', 'first-person POV shot'), ('Tracking', 'tracking shot following the subject alongside'), ('Slow-mo Impact', 'slow motion impact moment, then ramp back to real time')]:
            self.camera_combo.addItem(_label, _text)
        self.camera_combo.currentIndexChanged.connect(
            self._on_camera_picked)
        row.addWidget(self._field_label("Camera"))
        row.addWidget(self.camera_combo, 1)
        layout.addLayout(row)

        _step = QLabel("<b>3  Model and settings</b>")
        _step.setStyleSheet("margin-top:8px;")
        layout.addWidget(_step)
        row = QHBoxLayout()
        self.model_filter = QLineEdit()
        self.model_filter.setPlaceholderText("Filter models...")
        self.model_filter.setMaximumWidth(130)
        self.model_filter.textChanged.connect(
            self._filter_models)
        row.addWidget(self.model_filter)
        row.addWidget(self._field_label("Model"))
        self.model_combo = QComboBox()
        self.model_combo.addItems([
            "pixverse-v7", "pixverse-v7-flash", "pixverse-v7-480draft",
            "v6", "pixverse-c1", "seedance-2.5",
            "seedance-2.5-flash", "seedance-2.5-480draft", "seedance-2.0-standard",
            "seedance-2.0-fast", "seedance-2.0-mini", "minimax-h3",
            "minimax-h3-max", "flux-3.0", "wan-3.0",
            "happywan", "gemini-omni-flash", "kling-4.5-preview",
            "kling-4.0", "kling-o3-pro", "kling-o3-standard",
            "kling-o3-4k", "kling-3.0-pro", "kling-3.0-standard",
            "kling-3.0-4k", "grok-imagine-1.5", "grok-imagine",
            "veo-3.1-lite", "veo-3.1-standard", "veo-3.1-fast"])
        row.addWidget(self.model_combo, 1)
        row.addWidget(self._field_label("Duration (s)"))
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(3, 60)
        self.duration_spin.setValue(5)
        self.duration_spin.setFixedWidth(70)
        row.addWidget(self.duration_spin)
        row.addWidget(self._field_label("Aspect"))
        self.aspect_combo = QComboBox()
        self.aspect_combo.addItems(["16:9", "9:16", "1:1", "4:3", "3:4"])
        row.addWidget(self.aspect_combo)
        row.addWidget(self._field_label("Quality"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["540p", "720p", "1080p"])
        self.quality_combo.setCurrentText("720p")
        row.addWidget(self.quality_combo)
        layout.addLayout(row)
        self.model_combo.currentTextChanged.connect(
            self._apply_model_constraints)
        self._apply_model_constraints(self.model_combo.currentText())

        layout.addWidget(QLabel(
            "Reference images (optional, multiple OK - thumbnails "
            "below; drag and drop files here)"))
        self.reference_list = _RefList()
        self.reference_list.files_dropped.connect(self._add_references)
        layout.addWidget(self.reference_list)
        self.reference_hint = QLabel(
            "No reference: text-to-video. One image: sent as-is. "
            "Two or more: combined into one labeled board "
            "(@image1, @image2, ... left to right) because the "
            "PixVerse CLI takes a single --image.")
        self.reference_hint.setWordWrap(True)
        layout.addWidget(self.reference_hint)
        row = QHBoxLayout()
        self.reference_combo = QComboBox()
        self.reference_combo.addItem("Add from Project Files...", "")
        for label, path in self.reference_images:
            self.reference_combo.addItem(label, path)
        self.reference_combo.currentIndexChanged.connect(
            self._on_reference_picked)
        self.reference_combo.setVisible(bool(self.reference_images))
        row.addWidget(self.reference_combo, 1)
        browse = QPushButton("Add images...")
        browse.clicked.connect(self._browse_reference)
        row.addWidget(browse)
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self._remove_references)
        row.addWidget(remove)
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.reference_list.clear())
        row.addWidget(clear)
        layout.addLayout(row)
        # Kept for compatibility with older code paths; the list above
        # is the source of truth.
        self.reference_edit = QLineEdit()
        self.reference_edit.setVisible(False)
        layout.addWidget(self.reference_edit)

        row = QHBoxLayout()
        self.audio_check = QCheckBox("Generate audio")
        row.addWidget(self.audio_check)
        row.addStretch(1)
        row.addWidget(self._field_label("Backend"))
        self.backend_combo = QComboBox()
        # CLI is the recommended real backend: it spends the account's
        # normal Web/CPP credits and exposes third-party models. The
        # developer API uses a separate credit pool and PixVerse's own
        # models only. Mock stays the default so opening the dialog can
        # never spend credits by accident.
        self.backend_combo.addItems([
            "Mock (no network / no credits)",
            "PixVerse CLI (account credits)",
            "Developer API key (separate API credits)"])
        self.backend_combo.currentTextChanged.connect(
            self._on_backend_changed)
        row.addWidget(self.backend_combo, 1)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.multi_shot_check = QCheckBox("Multi-shot")
        self.multi_shot_check.setChecked(True)
        row.addWidget(self.multi_shot_check)
        self.off_peak_check = QCheckBox("Off-peak pricing")
        row.addWidget(self.off_peak_check)
        self.transparent_check = QCheckBox("Transparent bg (image)")
        self.transparent_check.setToolTip("Image method only; supported models")
        self.relax_check = QCheckBox("Relax mode")
        self.relax_check.setToolTip(
            "Requires account entitlement")
        row.addWidget(self.relax_check)
        row.addStretch(1)
        row.addWidget(self._field_label("Count"))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 4)
        self.count_spin.setValue(1)
        self.count_spin.setFixedWidth(70)
        row.addWidget(self.count_spin)
        row.addWidget(self._field_label("Seed (0=random)"))
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(0, 2147483647)
        self.seed_spin.setFixedWidth(120)
        row.addWidget(self.seed_spin)
        layout.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(self._field_label("CLI path"))
        self.cli_path_edit = QLineEdit()
        self.cli_path_edit.setPlaceholderText(
            "pixverse  (npm i -g pixverse, then: pixverse auth login)")
        self.cli_path_edit.setEnabled(False)
        self.cli_path_edit.textChanged.connect(self._check_cli)
        row.addWidget(self.cli_path_edit, 1)
        layout.addLayout(row)

        self.cli_hint_label = QLabel()
        self.cli_hint_label.setWordWrap(True)
        self.cli_hint_label.setVisible(False)
        layout.addWidget(self.cli_hint_label)

        row = QHBoxLayout()
        row.addWidget(self._field_label("API key"))
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText(
            "platform.pixverse.ai (API credits are separate from Web/CPP)")
        self.api_key_edit.setEnabled(False)
        row.addWidget(self.api_key_edit, 1)
        layout.addLayout(row)

        _step = QLabel("<b>4  Check credits and generate</b>")
        _step.setStyleSheet("margin-top:8px;")
        layout.addWidget(_step)
        row = QHBoxLayout()
        self.balance_label = QLabel("Credits: -")
        row.addWidget(self.balance_label, 1)
        refresh = QPushButton("Refresh balance")
        refresh.clicked.connect(self._refresh_balance)
        row.addWidget(refresh)
        open_folder = QPushButton("Open output folder")
        open_folder.clicked.connect(self._open_output_folder)
        row.addWidget(open_folder)
        layout.addLayout(row)

        self.estimate_label = QLabel()
        layout.addWidget(self.estimate_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Ready.")
        layout.addWidget(self.status_label)

        footer = QHBoxLayout()
        logo_label = QLabel()
        logo_pixmap = QPixmap()
        logo_pixmap.loadFromData(
            base64.b64decode(_WINDOM_LOGO_B64), "PNG")
        logo_label.setPixmap(logo_pixmap.scaledToHeight(
            28, Qt.SmoothTransformation))
        footer.addWidget(logo_label)
        footer.addWidget(QLabel(
            "OpenShot PixVerse Edition %s\n"
            "by WINDOM ARCHITECTS / daywalkerjp"
            % EDITION_VERSION))
        footer.addStretch(1)
        layout.addLayout(footer)

        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._on_cancel)
        row.addWidget(self.cancel_button)
        self.queue_button = QPushButton("Add to queue")
        self.queue_button.setToolTip(
            "Queue this shot; queued shots run in order "
            "after Generate")
        self.queue_button.clicked.connect(self._add_to_queue)
        row.addWidget(self.queue_button)
        self.duplicate_button = QPushButton("Duplicate")
        self.duplicate_button.setToolTip(
            "Copy the held/queued job settings into the editor as a "
            "draft; edit model/Seed, then Generate creates a new job")
        self.duplicate_button.clicked.connect(
            lambda: self._duplicate_job())
        row.addWidget(self.duplicate_button)
        self.resume_button = QPushButton("Resume held")
        self.resume_button.setToolTip(
            "Resume the held job with its saved settings")
        self.resume_button.clicked.connect(self._resume_held)
        row.addWidget(self.resume_button)
        self.generate_button = QPushButton("Generate")
        self.generate_button.clicked.connect(self._on_generate)
        row.addWidget(self.generate_button)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.reject)
        row.addWidget(close_button)
        layout.addLayout(row)

        for widget in (self.model_combo, self.aspect_combo,
                       self.quality_combo):
            widget.currentTextChanged.connect(self._update_estimate)
        self.duration_spin.valueChanged.connect(self._update_estimate)

        # Wheel guard: scrolling the dialog must not change combo or
        # spin values under the cursor (a wheel over the Camera combo
        # silently inserted a camera preset into the prompt). Wheel
        # events on unfocused combos/spins go to the scroll area.
        for widget in (self.findChildren(QComboBox)
                       + self.findChildren(QSpinBox)):
            widget.setFocusPolicy(Qt.StrongFocus)
            widget.installEventFilter(self)

    def refresh_reference_images(self, reference_images):
        """Update the Project Files image list when reopened."""
        self.reference_images = list(reference_images or [])
        combo = getattr(self, "reference_combo", None)
        if combo is None:
            return
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Add from Project Files...", "")
        for label, path in self.reference_images:
            combo.addItem(label, path)
        combo.setCurrentIndex(0)
        combo.blockSignals(False)
        combo.setVisible(bool(self.reference_images))


    def _project_token(self):
        """Identity of the project generation belongs to.

        Combines the project object, its data container and file
        path so unsaved projects are distinguished as far as the
        host exposes; falls back to the main window title.
        """
        parent = self.parentWidget()
        proj = None
        for attr in ("project", "current_project"):
            proj = getattr(parent, attr, None)
            if proj is not None:
                break
        if proj is None:
            try:
                from classes.app import get_app
                proj = get_app().project
            except Exception:
                proj = None
        if proj is None:
            return ("title", parent.windowTitle() if parent else "")
        path = ""
        for attr in ("current_filepath", "filepath", "file_path"):
            path = getattr(proj, attr, "") or ""
            if path:
                break
        if path:
            # Saved project: identity is the file, so reopening
            # the same project can resume held jobs.
            return ("file", os.path.abspath(path))
        # Unsaved: never use id() as a lasting identity (Python
        # may reuse it after the object is freed). Keep references
        # to the current project/data and issue a fresh UUID
        # whenever either object is replaced.
        data = getattr(proj, "_data", None)
        if (getattr(self, "_unsaved_proj_ref", None) is not proj
                or getattr(self, "_unsaved_data_ref", None) is not data):
            self._unsaved_proj_ref = proj
            self._unsaved_data_ref = data
            self._unsaved_token = ("unsaved", uuid.uuid4().hex)
        return self._unsaved_token

    def _worker_thread_running(self):
        worker = getattr(self, "worker", None)
        try:
            return bool(worker is not None and worker.isRunning())
        except Exception:
            return False

    def closeEvent(self, event):
        # Hide only: never destroy while a worker may be running.
        # Generation continues in the background, the result is
        # imported on completion, and queued jobs keep advancing
        # (they were already confirmed). Cancel stops that.
        try:
            self._save_settings()
        except Exception:
            pass
        event.accept()
        self.hide()

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Close
                and obj is self.parentWidget()
                and self._worker_thread_running()):
            # App quit while generating: never kill the worker or
            # resend a submitted request. Block the close and let
            # the user wait or cancel explicitly first.
            try:
                QMessageBox.warning(
                    self, "Generation in progress",
                    "A PixVerse generation is still running.\n\n"
                    "Wait for it to finish, or cancel it in the "
                    "PixVerse dialog, before closing OpenShot. "
                    "The submitted request will not be resent.")
            except Exception:
                pass
            event.ignore()
            return True
        if (event.type() == QEvent.Wheel
                and isinstance(obj, (QComboBox, QSpinBox))
                and (obj is getattr(self, "camera_combo", None)
                     or not obj.hasFocus())):
            QApplication.sendEvent(
                self._scroll_area.viewport(), event)
            return True
        return super().eventFilter(obj, event)

    # -- helpers ---------------------------------------------------------
    def _request(self):
        return GenerationRequest(
            prompt=self.prompt_edit.toPlainText().strip(),
            model=self.model_combo.currentText(),
            duration=self.duration_spin.value(),
            aspect_ratio=self.aspect_combo.currentText(),
            quality=self.quality_combo.currentText(),
            reference_image=(self._reference_paths()[0]
                             if self._reference_paths() else ""),
            generate_audio=self.audio_check.isChecked(),
            seed=self.seed_spin.value(),
            count=self.count_spin.value(),
            multi_shot=self.multi_shot_check.isChecked(),
            off_peak=self.off_peak_check.isChecked(),
            relax_mode=self.relax_check.isChecked(),
            transparent_background=self.transparent_check.isChecked(),
            mode=self._mode(),
            reference_images=self._reference_paths(),
            source_video=self.source_video_edit.text().strip(),
            reference_videos=[s.strip() for s in
                              self.ref_videos_edit.text().split(";")
                              if s.strip()],
            reference_audios=[s.strip() for s in
                              self.ref_audios_edit.text().split(";")
                              if s.strip()])

    def _backend(self):
        text = self.backend_combo.currentText()
        if text.startswith("PixVerse CLI"):
            return "cli"
        if text.startswith("Developer API"):
            return "api"
        return "mock"

    def _update_estimate(self, *_args):
        backend = self._backend()
        if backend == "mock":
            self.estimate_label.setText("Mock mode: no credits are spent.")
        elif backend == "cli":
            # Exact per-model prices live in the PixVerse account; the
            # dialog cannot know them offline, so do not invent a number.
            self.estimate_label.setText(
                "Spends your PixVerse account (Web/CPP) credits. "
                "Exact cost depends on model/quality/duration; "
                "check with `pixverse account info`.")
        else:
            credits = estimate_credits(self._request())
            self.estimate_label.setText(
                "Estimated cost: %d API credits (estimate only; "
                "PixVerse decides actual billing)" % credits)

    def _on_backend_changed(self, *_args):
        backend = self._backend()
        self.cli_path_edit.setEnabled(backend == "cli")
        self.api_key_edit.setEnabled(backend == "api")
        self._check_cli()
        self._update_estimate()

    def _on_reference_picked(self, _index):
        path = self.reference_combo.currentData() or ""
        if path:
            self._add_references([path])
            self.reference_combo.setCurrentIndex(0)

    def _reference_paths(self):
        return [self.reference_list.item(i).data(Qt.UserRole)
                for i in range(self.reference_list.count())]

    def _add_references(self, paths):
        existing = set(self._reference_paths())
        for path in paths:
            if not path or path in existing:
                continue
            if os.path.splitext(path)[1].lower() not in (
                    ".png", ".jpg", ".jpeg", ".webp"):
                continue
            item = QListWidgetItem(QIcon(path), "@image%d\n%s" % (
                self.reference_list.count() + 1,
                os.path.basename(path)))
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)
            self.reference_list.addItem(item)
            existing.add(path)
        self._renumber_references()

    def _renumber_references(self):
        for i in range(self.reference_list.count()):
            item = self.reference_list.item(i)
            item.setText("@image%d\n%s" % (
                i + 1, os.path.basename(item.data(Qt.UserRole))))

    def _remove_references(self):
        for item in self.reference_list.selectedItems():
            self.reference_list.takeItem(self.reference_list.row(item))
        self._renumber_references()

    def _make_reference_board(self, paths):
        """Combine 2+ references into one labeled board image.

        The PixVerse CLI accepts a single --image, so multiple
        references are tiled left-to-right (wrapping to rows) with
        @imageN labels matching the prompt numbering.
        """
        import math
        cols = min(len(paths), 3)
        rows = int(math.ceil(len(paths) / cols))
        cell_w, cell_h, label_h = 640, 640, 56
        board = QImage(cols * cell_w, rows * (cell_h + label_h),
                       QImage.Format_RGB32)
        board.fill(QColor(24, 24, 24))
        painter = QPainter(board)
        painter.setPen(QColor(255, 255, 255))
        font = QFont()
        font.setPixelSize(36)
        font.setBold(True)
        painter.setFont(font)
        for i, path in enumerate(paths):
            img = QImage(path)
            x = (i % cols) * cell_w
            y = (i // cols) * (cell_h + label_h)
            if not img.isNull():
                scaled = img.scaled(cell_w, cell_h,
                                    Qt.KeepAspectRatio,
                                    Qt.SmoothTransformation)
                painter.drawImage(
                    x + (cell_w - scaled.width()) // 2,
                    y + (cell_h - scaled.height()) // 2, scaled)
            painter.drawText(x + 16, y + cell_h + 42,
                             "@image%d" % (i + 1))
        painter.end()
        os.makedirs(self.assets_dir, exist_ok=True)
        out = os.path.join(
            self.assets_dir,
            "reference-board-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
        board.save(out, "PNG")
        return out

    def _cli_program(self):
        return self.cli_path_edit.text().strip() or "pixverse"

    def _check_cli(self, *_args):
        # Existence check only (no process spawn): if the CLI is not
        # installed, say exactly how to get it and block Generate so
        # the failure is guidance, not a cryptic subprocess error.
        if self._backend() != "cli":
            self.cli_hint_label.setVisible(False)
            self.generate_button.setEnabled(True)
            return
        program = self._cli_program()
        found = shutil.which(program) or (
            program if os.path.isfile(program)
            and os.access(program, os.X_OK) else None)
        if found:
            self.cli_hint_label.setText(
                "PixVerse CLI found. If generation reports an auth "
                "error, run: pixverse auth login")
            self.generate_button.setEnabled(True)
        else:
            self.cli_hint_label.setText(
                "PixVerse CLI not found (%s). Install it with "
                "`npm install -g pixverse`, then sign in with "
                "`pixverse auth login`, or enter the full path above."
                % program)
            self.generate_button.setEnabled(False)
        self.cli_hint_label.setVisible(True)

    def _settings(self):
        return QSettings("OpenShot", "PixVerseGenerate")


    def _apply_model_constraints(self, model):
        spec = self._constraints.get(model)
        if not spec:
            return
        durations = spec["duration"]
        self.duration_spin.setRange(min(durations), max(durations))
        if self.duration_spin.value() not in durations:
            nearest = min(durations,
                          key=lambda d: abs(d - self.duration_spin.value()))
            self.duration_spin.setValue(nearest)
        for combo, values, preferred in (
                (self.aspect_combo, spec["aspect"], "16:9"),
                (self.quality_combo, spec["quality"], "720p")):
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(values)
            if current in values:
                combo.setCurrentText(current)
            elif preferred in values:
                combo.setCurrentText(preferred)
            combo.blockSignals(False)
        self._apply_rules(model)

    def _apply_rules(self, model):
        for rule in getattr(self, "_rules", []):
            if (rule.get("model") == model
                    and rule.get("quality")
                    == self.quality_combo.currentText()
                    and rule.get("durations")):
                durations = rule["durations"]
                self.duration_spin.setRange(
                    min(durations), max(durations))
                if self.duration_spin.value() not in durations:
                    self.duration_spin.setValue(durations[0])

    # -- live model list -------------------------------------------------
    def _refresh_capabilities(self):
        """Replace the built-in model list with the CLI registry's.

        Runs in the background; on any failure the built-in fallback
        list stays. This keeps third-party model additions/removals
        and constraint changes from breaking generation.
        """
        cli_path = self.cli_path_edit.text().strip() or "pixverse"
        self._caps_worker = _CapabilitiesWorker(
            cli_path, self, mode=self._mode())
        self._caps_worker.done.connect(self._on_capabilities)
        self._caps_worker.start()

    def _on_capabilities(self, model_ids, constraints,
                         cli_version="", defaults=None, rules=None):
        self._all_models = list(model_ids)
        self._defaults = defaults or {}
        self._rules = rules or []
        current = self.model_combo.currentText()
        self._constraints = constraints
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(model_ids)
        if current in model_ids:
            self.model_combo.setCurrentText(current)
        elif self._defaults.get("model") in model_ids:
            self.model_combo.setCurrentText(
                self._defaults["model"])
        self.model_combo.blockSignals(False)
        if self._defaults.get("multi_shot") is not None:
            self.multi_shot_check.setChecked(
                self._defaults["multi_shot"])
        self._apply_model_constraints(self.model_combo.currentText())
        self._update_estimate()
        self.status_label.setText(
            "Ready. Model list updated from PixVerse CLI%s "
            "(%d models)." % (
                (" " + cli_version) if cli_version else "",
                len(model_ids)))

    def _restore_settings(self):
        settings = self._settings()
        backend = settings.value("backend", "", type=str)
        for index in range(self.backend_combo.count()):
            if self.backend_combo.itemText(index).startswith(backend) \
                    and backend:
                self.backend_combo.setCurrentIndex(index)
                break
        for combo, key in ((self.model_combo, "model"),
                           (self.aspect_combo, "aspect_ratio"),
                           (self.quality_combo, "quality")):
            value = settings.value(key, "", type=str)
            if value and combo.findText(value) >= 0:
                combo.setCurrentText(value)
        self.duration_spin.setValue(
            settings.value("duration", 5, type=int))
        self.audio_check.setChecked(
            settings.value("generate_audio", False, type=bool))
        self.cli_path_edit.setText(
            settings.value("cli_path", "", type=str))
        self._apply_model_constraints(self.model_combo.currentText())
        history = settings.value("prompt_history", [], type=list) or []
        for text in history[:20]:
            label = " ".join(str(text).split())[:80]
            self.history_combo.addItem(label, str(text))

    def _save_settings(self):
        settings = self._settings()
        settings.setValue("backend", self.backend_combo.currentText())
        settings.setValue("model", self.model_combo.currentText())
        settings.setValue("aspect_ratio", self.aspect_combo.currentText())
        settings.setValue("quality", self.quality_combo.currentText())
        settings.setValue("duration", self.duration_spin.value())
        settings.setValue("generate_audio", self.audio_check.isChecked())
        settings.setValue("cli_path", self.cli_path_edit.text().strip())
        prompt = self.prompt_edit.toPlainText().strip()
        if prompt:
            history = settings.value(
                "prompt_history", [], type=list) or []
            history = [prompt] + [h for h in history if h != prompt]
            settings.setValue("prompt_history", history[:20])
        settings.sync()

    def _mode(self):
        return self.mode_combo.currentData() or "video"

    def _on_mode_changed(self, _index=0):
        mode = self._mode()
        hints = {
            "video": "No reference: text-to-video. One image: "
                     "sent as-is. Two or more: combined into "
                     "one labeled board (@image1, @image2, ... "
                     "left to right) because the PixVerse CLI "
                     "takes a single --image.",
            "transition": "Add exactly two images: first "
                          "frame, then last frame.",
            "reference": "Reference images are sent natively "
                         "as multiple inputs; refer to them "
                         "as @image1, @image2, ... in the "
                         "prompt.",
            "edit": "Choose a source video above; reference "
                    "images are optional.",
            "upscale": "Choose a source video above. Output "
                       "is 2160p; prompt/model are unused.",
        }
        hints["image"] = ("Text to image, or add reference "
                          "images for image-to-image. Output "
                          "is imported as a still image.")
        self.reference_hint.setText(hints.get(mode, ""))
        # Show only what the chosen method uses.
        self.source_video_widget.setVisible(
            mode in ("edit", "upscale", "video"))
        self.ref_videos_edit_widget.setVisible(
            mode in ("reference", "edit"))
        self.ref_audios_edit_widget.setVisible(
            mode in ("reference", "edit"))
        self.transparent_check.setVisible(mode == "image")
        self.multi_shot_check.setVisible(mode == "video")
        self.off_peak_check.setVisible(
            mode in ("video", "transition", "reference"))
        self.relax_check.setVisible(
            mode in ("video", "transition", "image"))
        self._refresh_capabilities()

    def _continue_from_last_frame(self):
        import shutil
        import subprocess
        src = self.source_video_edit.text().strip()
        if not src or not os.path.isfile(src):
            self.status_label.setText(
                "Set Source video first, then Continue.")
            return
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.status_label.setText("ffmpeg not found on PATH.")
            return
        os.makedirs(self.output_dir, exist_ok=True)
        out = os.path.join(
            self.output_dir,
            "last-frame-{}.png".format(
                datetime.now().strftime("%Y%m%d-%H%M%S")))
        # -sseof seeks near the end; grab one frame.
        cmd = [ffmpeg, "-y", "-sseof", "-0.5", "-i", src,
               "-frames:v", "1", out]
        try:
            subprocess.run(cmd, check=True, capture_output=True,
                           timeout=60)
        except Exception as exc:
            self.status_label.setText(
                "Last frame extract failed: {}".format(exc))
            return
        if not os.path.isfile(out):
            self.status_label.setText("Last frame extract failed.")
            return
        self._add_references([out])
        # Switch to Video method for the continuation shot.
        for i in range(self.mode_combo.count()):
            if self.mode_combo.itemData(i) == "video":
                self.mode_combo.setCurrentIndex(i)
                break
        self.status_label.setText(
            "Last frame added as reference. Describe the "
            "continuation and Generate.")

    def _browse_source_video(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, "Source video", "",
            "Videos (*.mp4 *.mov *.webm *.mkv)",
            options=QFileDialog.DontUseNativeDialog)
        if path:
            self.source_video_edit.setText(path)

    def _filter_models(self, text):
        text = text.strip().lower()
        current = self.model_combo.currentText()
        models = [m for m in self._all_models
                  if text in m.lower()] or list(self._all_models)
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(models)
        if current in models:
            self.model_combo.setCurrentText(current)
        self.model_combo.blockSignals(False)
        self._apply_model_constraints(
            self.model_combo.currentText())


    def _load_srt_text(self, text, source_label="SRT", bpm=None):
        prompt = srt_to_mv_prompt(text, bpm=bpm)
        if not prompt:
            return False
        self._cancel_requested = False
        self._queue_generation = getattr(self, '_queue_generation', 0) + 1
        self._pending_queue_item = None
        self._duplicate_draft = False
        self._duplicate_model_unavailable = None
        if hasattr(self, '_job_manager'):
            self._job_manager.new_batch()
        self._last_srt_text = text
        self._last_bpm = bpm
        if source_label == "SRT" and hasattr(self, "ref_audios_edit"):
            # Manual SRT replaces lyrics; stale reference audio from a
            # previous transcription must not carry over.
            self.ref_audios_edit.setText("")
        if prompt:
            self._mv_plan_text = prompt
            segs = srt_cue_prompts(text)
            self.prompt_edit.setPlainText(segs[0] if segs else prompt)
            _items = [self._queue_item(x) for x in segs]
            self._pending_queue_item = _items[0] if _items else None
            self.status_label.setText(
                "%s loaded: %d segment(s) queued. Generate runs them in order; "
                "use Continue from last frame between segments."
                % (source_label, self._job_manager.pending_count() if hasattr(self, '_job_manager') else 0))
            return True
        return False

    def _audio_to_srt(self):
        # Detect a locally installed transcriber at runtime; never
        # assume one exists or hardcode a version.
        tool = None
        for candidate in ("whisper-ctranslate2", "whisper"):
            found = shutil.which(candidate)
            if found:
                tool = (candidate, found)
                break
        if not tool:
            QMessageBox.information(
                self, "Audio to SRT",
                "No local Whisper CLI was found on PATH.\n\n"
                "Install one first, for example:\n"
                "  pip install faster-whisper\n"
                "  pip install openai-whisper\n\n"
                "Then try again. Transcription runs locally; "
                "no audio is uploaded.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose audio file", "",
            "Audio (*.mp3 *.wav *.m4a *.flac *.ogg);;All files (*)")
        if not path:
            return
        self.status_label.setText(
            "Transcribing audio with %s (local)..." % tool[0])
        worker = _TranscribeWorker(tool, path)
        worker.done.connect(self._on_transcribed)
        worker.failed.connect(
            lambda msg: QMessageBox.warning(self, "Audio to SRT", msg))
        self._transcribe_worker = worker
        worker.start()

    def _on_transcribed(self, srt_path, audio_path, bpm):
        try:
            text = open(srt_path, encoding="utf-8-sig").read()
        except Exception as exc:
            QMessageBox.warning(self, "Audio to SRT", str(exc))
            return
        # Register the same audio as reference so prompt and audio
        # are always submitted together, sharing the 0s origin.
        if hasattr(self, "ref_audios_edit"):
            self.ref_audios_edit.setText(audio_path)
        label = "Audio SRT (%s)" % srt_path
        if bpm:
            label += ", %.1f BPM measured" % bpm
        else:
            label += ", BPM unverified (install librosa to measure)"
        if not self._load_srt_text(text, label, bpm=bpm):
            QMessageBox.warning(
                self, "Audio to SRT",
                "Transcription produced no usable cues: %s" % srt_path)

    def _align_lyrics(self):
        srt_text = getattr(self, "_last_srt_text", "")
        if not srt_text:
            QMessageBox.information(
                self, "Lyrics align",
                "Load an SRT first (SRT to MV prompt or Audio to SRT), "
                "then align the exact lyrics onto its timings.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose lyrics text file", "",
            "Text (*.txt *.md);;All files (*)")
        if not path:
            return
        try:
            lyrics = open(path, encoding="utf-8-sig").read()
        except Exception as exc:
            QMessageBox.warning(self, "Lyrics align", str(exc))
            return
        aligned, matched, total = align_lyrics_to_srt(srt_text, lyrics)
        if not matched:
            QMessageBox.warning(
                self, "Lyrics align",
                "No lyric lines matched the SRT cues. "
                "Check that the lyrics belong to this song.")
            return
        # Queue is rebuilt from the aligned text, not appended.
        self._load_srt_text(
            aligned,
            "Lyrics aligned %d/%d lines" % (matched, total),
            bpm=getattr(self, "_last_bpm", None))

    def _mv_director(self):
        srt_text = getattr(self, "_last_srt_text", "")
        if not srt_text:
            QMessageBox.information(
                self, "MV Director",
                "Load an SRT first (Audio to SRT or SRT to MV prompt), "
                "then build the section plan.")
            return
        motif = ""
        if hasattr(self, "motif_edit"):
            motif = self.motif_edit.text().strip()
        plan, prompts = mv_director_plan(
            srt_text, bpm=getattr(self, "_last_bpm", None), motif=motif)
        if not prompts:
            QMessageBox.warning(self, "MV Director", "No cues to plan.")
            return
        # Plan is design text, not a generation prompt: keep it separate
        # so Generate never submits the whole plan as the first shot.
        self._mv_plan_text = plan
        self._queue_generation = getattr(self, '_queue_generation', 0) + 1
        self._pending_queue_item = None
        self._duplicate_draft = False
        self._duplicate_model_unavailable = None
        if hasattr(self, '_job_manager'):
            self._job_manager.new_batch()
        self.prompt_edit.setPlainText(prompts[0])
        _items = [self._queue_item(x) for x in prompts]
        self._pending_queue_item = _items[0] if _items else None
        self.status_label.setText(
            "MV Director plan: %d section(s) planned, %d queued. "
            "Review the plan, then Generate runs them in order."
            % (len(prompts),
               self._job_manager.pending_count()
               if hasattr(self, '_job_manager') else 0))

    def _import_srt_prompt(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose SRT file", "", "Subtitles (*.srt);;All files (*)")
        if not path:
            return
        try:
            text = open(path, encoding="utf-8-sig").read()
        except Exception as exc:
            QMessageBox.warning(self, "SRT", str(exc))
            return
        self._load_srt_text(text, "SRT")

    def _on_history_picked(self, _index):
        text = self.history_combo.currentData() or ""
        if text:
            self.prompt_edit.setPlainText(text)
            self.history_combo.setCurrentIndex(0)

    def _on_camera_picked(self, index):
        text = self.camera_combo.itemData(index)
        if not text:
            return
        current = self.prompt_edit.toPlainText().strip()
        self.prompt_edit.setPlainText(
            (text + ". " + current) if current else text + ".")
        self.camera_combo.setCurrentIndex(0)

    def _copy_prompt(self):
        try:
            from qt_api import QApplication
        except Exception:
            try:
                from PySide6.QtWidgets import QApplication
            except ImportError:
                from PyQt5.QtWidgets import QApplication
        QApplication.clipboard().setText(
            self.prompt_edit.toPlainText())

    def _refresh_balance(self):
        if self._backend() != "cli":
            self.balance_label.setText(
                "Credits: switch backend to PixVerse CLI")
            return
        self.balance_label.setText("Credits: checking...")
        worker = _BalanceWorker(
            CliPixVerseClient(self._cli_program()), self)
        worker.done.connect(self._on_balance)
        worker.failed.connect(
            lambda msg: self.balance_label.setText(
                "Credits: unavailable (%s)" % msg[:80]))
        self._balance_worker = worker
        worker.start()

    def _on_balance(self, total, daily, bonus):
        if total is None:
            self.balance_label.setText("Credits: unknown")
            return
        text = "Credits: {:,}".format(int(total))
        if daily is not None or bonus is not None:
            text += " (daily {:,} + bonus {:,})".format(
                int(daily or 0), int(bonus or 0))
        self.balance_label.setText(text)

    def _open_output_folder(self):
        os.makedirs(self.assets_dir, exist_ok=True)
        try:
            from qt_api import QDesktopServices, QUrl
        except Exception:
            try:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
            except ImportError:
                from PyQt5.QtCore import QUrl
                from PyQt5.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.assets_dir))

    def _browse_reference(self):
        paths, _filter = QFileDialog.getOpenFileNames(
            self, "Reference images", "",
            "Images (*.png *.jpg *.jpeg *.webp)",
            options=QFileDialog.DontUseNativeDialog)
        if paths:
            self._add_references(paths)

    # -- generation ------------------------------------------------------
    def _ensure_job_manager(self):
        if not hasattr(self, "_job_manager"):
            self._job_manager = JobManager()
        return self._job_manager

    def _pending_item_for(self, job):
        _req = job.request if isinstance(job.request, dict) else {}
        return {"prompt": _req.get("prompt", ""),
                "original_prompt": _req.get("prompt", ""),
                "job_id": job.job_id, "batch_id": job.batch_id,
                "model": _req.get("model"), "mode": _req.get("mode")}

    def _on_generate(self, job_id=None):
        """Generate button: explicit intent only, never prompt text.

        A queued head job set by SRT/MV load runs as-is. Otherwise
        this is Generate New from current UI settings, even when a
        held job with the same prompt exists (comparison generation);
        the held job keeps its settings and queue position.
        """
        if job_id:
            return self._resume_job(job_id)
        if getattr(self, "_duplicate_draft", False):
            # Confirming a duplicate draft is always Generate New,
            # regardless of any queued head job. Keep the draft
            # state until registration succeeds so a validation
            # failure can be fixed and retried as Generate New.
            if getattr(self, "_duplicate_model_unavailable", None):
                _cur = (self.model_combo.currentText()
                        if hasattr(self, "model_combo") else None)
                if _cur == getattr(self, "_duplicate_ui_model", None):
                    self.status_label.setText(
                        "Saved model %s is not available. Choose an "
                        "alternative model, then Generate."
                        % self._duplicate_model_unavailable)
                    return
                self._duplicate_model_unavailable = None
            if self._generate_new():
                self._duplicate_draft = False
            return
        if hasattr(self, "_job_manager"):
            _head = self._job_manager.next_pending()
            if _head is not None and _head.state == "queued":
                # Run Queue: start from the registered head job
                # (manual queue and SRT alike), never re-register
                # the prompt currently in the editor.
                self._pending_queue_item = self._pending_item_for(_head)
                return self._resume_job(_head.job_id)
        return self._generate_new()

    def _generate_new(self):
        """Register a new job from current UI settings and run it."""
        if self._worker_running():
            self.status_label.setText(
                "A generation is already running; wait for it to "
                "finish before starting another.")
            return False
        self._save_settings()
        snapshot = self._request()
        if snapshot.mode != "upscale" and not snapshot.prompt:
            QMessageBox.warning(self, "Prompt required",
                                "Enter a prompt first.")
            return False
        if snapshot.mode in ("edit", "upscale") \
                and not snapshot.source_video:
            QMessageBox.warning(
                self, "Source video required",
                "Choose a source video first.")
            return False
        if snapshot.mode == "transition" and len(
                snapshot.reference_images or []) != 2:
            QMessageBox.warning(
                self, "Two frames required",
                "Transition needs exactly two images: "
                "first frame, then last frame.")
            return False
        manager = self._ensure_job_manager()
        job = manager.enqueue(snapshot)
        job.project_token = self._project_token()
        self._run_job(job.job_id, allow_out_of_order=True)
        return True

    def _resume_job(self, job_id):
        """Run exactly this job from its saved request."""
        return self._run_job(job_id)

    def _resume_held(self):
        manager = getattr(self, "_job_manager", None)
        job = manager.next_pending() if manager else None
        if job is None or job.state != "held":
            self.status_label.setText("No held job to resume.")
            return
        self._pending_queue_item = self._pending_item_for(job)
        return self._resume_job(job.job_id)

    def _duplicate_job(self, job_id=None):
        """Copy a job's settings into the editor as an editable draft.

        Nothing is registered until Generate creates the new job, so
        the source job, its settings and the queue order are intact.
        """
        manager = getattr(self, "_job_manager", None)
        if manager is None:
            self.status_label.setText("No job to duplicate.")
            return None
        if not job_id:
            pending = getattr(self, "_pending_queue_item", None)
            job_id = (pending.get("job_id")
                      if isinstance(pending, dict) else None)
        if not job_id:
            _next = manager.next_pending()
            job_id = _next.job_id if _next else None
        job = manager.jobs.get(job_id) if job_id else None
        if job is None:
            self.status_label.setText("No job to duplicate.")
            return None
        import copy as _copy
        draft = _copy.deepcopy(job.request)
        self._duplicate_source_job_id = job.job_id
        self._duplicate_draft = True
        if isinstance(draft, dict):
            self.prompt_edit.setPlainText(draft.get("prompt", ""))
            def _set_combo(name, value, by_data=False):
                w = getattr(self, name, None)
                if w is None or value is None:
                    return
                idx = (w.findData(value) if by_data
                       else w.findText(str(value)))
                if idx >= 0:
                    w.setCurrentIndex(idx)
            def _set_spin(name, value):
                w = getattr(self, name, None)
                if w is not None and value is not None:
                    w.setValue(int(value))
            def _set_check(name, value):
                w = getattr(self, name, None)
                if w is not None and value is not None:
                    w.setChecked(bool(value))
            def _set_text(name, value):
                w = getattr(self, name, None)
                if w is not None:
                    w.setText(value or "")
            _model_ok = True
            if draft.get("model") and hasattr(self, "model_combo"):
                _model_ok = self.model_combo.findText(
                    str(draft["model"])) >= 0
            _set_combo("model_combo", draft.get("model"))
            if not _model_ok:
                self._duplicate_model_unavailable = draft.get("model")
                self._duplicate_ui_model = (
                    self.model_combo.currentText()
                    if hasattr(self, "model_combo") else None)
            else:
                self._duplicate_model_unavailable = None
            _set_combo("mode_combo", draft.get("mode"), by_data=True)
            _set_combo("aspect_combo", draft.get("aspect_ratio"))
            _set_combo("quality_combo", draft.get("quality"))
            _set_spin("duration_spin", draft.get("duration"))
            _set_spin("seed_spin", draft.get("seed"))
            _set_spin("count_spin", draft.get("count"))
            _set_check("audio_check", draft.get("generate_audio"))
            _set_check("multi_shot_check", draft.get("multi_shot"))
            _set_check("off_peak_check", draft.get("off_peak"))
            _set_check("relax_check", draft.get("relax_mode"))
            _set_check("transparent_check",
                       draft.get("transparent_background"))
            _set_text("source_video_edit", draft.get("source_video"))
            _set_text("ref_videos_edit",
                      "; ".join(draft.get("reference_videos") or []))
            _set_text("ref_audios_edit",
                      "; ".join(draft.get("reference_audios") or []))
            _refs = list(draft.get("reference_images") or [])
            if not _refs and draft.get("reference_image"):
                _refs = [draft["reference_image"]]
            if hasattr(self, "reference_list"):
                self.reference_list.clear()
                self._add_references(_refs)
        if getattr(self, "_duplicate_model_unavailable", None):
            self.status_label.setText(
                "Duplicated as draft, but saved model %s is not "
                "available. Choose an alternative model, then "
                "Generate; the original is unchanged."
                % self._duplicate_model_unavailable)
        else:
            self.status_label.setText(
                "Duplicated as draft. Edit model/Seed, then Generate "
                "creates a new job; the original is unchanged.")
        return draft

    def _worker_running(self):
        # Own lifecycle flag only: finished_ok is emitted inside
        # QThread.run(), so isRunning() may still be True while the
        # completion handler auto-advances to the next job.
        return bool(getattr(self, "_generation_running", False))

    def _set_running_ui(self, running):
        self._generation_running = running
        for _name in ("generate_button", "resume_button",
                      "duplicate_button", "queue_button"):
            _btn = getattr(self, _name, None)
            if _btn is not None:
                _btn.setEnabled(not running)
        _cancel = getattr(self, "cancel_button", None)
        if _cancel is not None:
            _cancel.setEnabled(running)

    def _run_job(self, job_id, allow_out_of_order=False):
        if self._worker_running():
            self.status_label.setText(
                "A generation is already running; wait for it to "
                "finish before starting another.")
            return
        manager = self._ensure_job_manager()
        job = manager.jobs.get(job_id)
        if job is None or job.batch_id != manager.current_batch:
            self.status_label.setText(
                "Queued job is missing or belongs to an old batch; "
                "generation held.")
            return
        _token = getattr(job, "project_token", None)
        if _token is not None and _token != self._project_token():
            manager.hold(job_id, "project changed")
            self._pending_queue_item = self._pending_item_for(job)
            self.status_label.setText(
                "This queued job belongs to another project; "
                "generation held. Reopen that project to run it.")
            return
        self._active_job_id = job_id
        self._run_allow_out_of_order = allow_out_of_order
        _saved_req = job.request if isinstance(job.request, dict) else {}
        # Restore saved model/mode in the UI; unavailable = hold.
        if _saved_req.get("model") and hasattr(self, "model_combo"):
            if self.model_combo.findText(
                    str(_saved_req["model"])) < 0:
                self.status_label.setText(
                    "Queued model %s is not available; generation held."
                    % _saved_req["model"])
                manager.hold(job_id, "model unavailable")
                self._pending_queue_item = self._pending_item_for(job)
                self._active_job_id = None
                return
            self.model_combo.setCurrentText(str(_saved_req["model"]))
        if _saved_req.get("mode") and hasattr(self, "mode_combo"):
            idx = self.mode_combo.findData(_saved_req["mode"])
            if idx < 0:
                self.status_label.setText(
                    "Queued mode %s is not available; generation held."
                    % _saved_req["mode"])
                manager.hold(job_id, "mode unavailable")
                self._pending_queue_item = self._pending_item_for(job)
                self._active_job_id = None
                return
            self.mode_combo.setCurrentIndex(idx)
        self._save_settings()
        import copy as _copy
        _saved = _copy.deepcopy(job.request)
        request = (_saved if isinstance(_saved, GenerationRequest)
                   else GenerationRequest(**_saved))
        _invalid = None
        if request.mode in ("upscale", "edit") \
                and not request.source_video:
            _invalid = ("Source video required",
                        "Choose a source video first.")
        elif request.mode != "upscale" and not request.prompt:
            _invalid = ("Prompt required", "Enter a prompt first.")
        elif request.mode == "transition" and len(
                request.reference_images or []) != 2:
            _invalid = ("Two frames required",
                        "Transition needs exactly two images: "
                        "first frame, then last frame.")
        if _invalid:
            QMessageBox.warning(self, _invalid[0], _invalid[1])
            manager.hold(job_id, "invalid request: " + _invalid[0])
            self._pending_queue_item = self._pending_item_for(job)
            self._active_job_id = None
            return
        image_required = [r.get("image_required") for r in
                          getattr(self, "_rules", [])]
        if (request.model in image_required
                and not request.reference_image):
            QMessageBox.warning(
                self, "Reference image required",
                "%s is image-to-video only; "
                "choose a reference image." % request.model)
            manager.hold(job_id, "reference image required")
            self._pending_queue_item = self._pending_item_for(job)
            self._active_job_id = None
            return
        # Snap duration to the model's allowed values (e.g. Veo
        # only allows 4/6/8s) before spending anything.
        durations = self._constraints.get(
            request.model, {}).get("duration") or []
        if durations and request.duration not in durations:
            request.duration = min(
                durations, key=lambda d: abs(d - request.duration))
            self.duration_spin.setValue(request.duration)
        if request.reference_image and not os.path.isfile(
                request.reference_image):
            QMessageBox.warning(self, "Reference image",
                                "Reference image file not found.")
            manager.hold(job_id, "reference image not found")
            self._pending_queue_item = self._pending_item_for(job)
            self._active_job_id = None
            return
        paths = list(getattr(request, 'reference_images', None) or [])
        if len(paths) >= 2 and request.mode == "video":
            request.reference_image = self._make_reference_board(paths)
            request.prompt = (
                "The reference image is a labeled board: panels "
                + ", ".join("@image%d" % (i + 1)
                            for i in range(len(paths)))
                + " left to right, top to bottom. Use each panel "
                "only for the role the prompt assigns to its "
                "@image number. Do not render the board, labels, "
                "or panel borders in the output.\n\n"
                + request.prompt)
        backend = self._backend()
        if backend == "cli":
            answer = QMessageBox.question(
                self, "Confirm generation",
                "Generate %ds at %s with %s via the PixVerse CLI?\n"
                "This spends your PixVerse account (Web/CPP) credits."
                % (request.duration, request.quality, request.model))
            if answer != QMessageBox.Yes:
                if getattr(self, "_active_job_id", None) and hasattr(self, "_job_manager"):
                    self._job_manager.hold(self._active_job_id, "confirmation declined")
                    _held = self._job_manager.jobs.get(self._active_job_id)
                    if _held is not None:
                        self._pending_queue_item = self._pending_item_for(_held)
                self._active_job_id = None
                return
            client = CliPixVerseClient(
                self.cli_path_edit.text().strip() or "pixverse")
        elif backend == "api":
            if not self.api_key_edit.text().strip():
                QMessageBox.warning(self, "API key required",
                                    "Enter a PixVerse API key, or use "
                                    "mock mode.")
                manager.hold(job_id, "API key not set")
                self._pending_queue_item = self._pending_item_for(job)
                self._active_job_id = None
                return
            answer = QMessageBox.question(
                self, "Confirm generation",
                "Generate %ds at %s for an estimated %d API credits?\n"
                "API credits are separate from Web/CPP credits."
                % (request.duration, request.quality,
                   estimate_credits(request)))
            if answer != QMessageBox.Yes:
                if getattr(self, "_active_job_id", None) and hasattr(self, "_job_manager"):
                    self._job_manager.hold(self._active_job_id, "confirmation declined")
                    _held = self._job_manager.jobs.get(self._active_job_id)
                    if _held is not None:
                        self._pending_queue_item = self._pending_item_for(_held)
                self._active_job_id = None
                return
            client = PixVerseClient(self.api_key_edit.text().strip())
        else:
            client = MockPixVerseClient(
                os.path.join(self.assets_dir, ".pixverse-mock"))

        # Confirmation passed: record the final prompt actually sent.
        if getattr(self, "_active_job_id", None) and hasattr(self, "_job_manager"):
            self._job_manager.record_effective(
                self._active_job_id, request.prompt,
                effective_request=request.__dict__)
        # Now consume the pending queue item.
        _active = self._job_manager.jobs.get(
            getattr(self, "_active_job_id", None)) \
            if hasattr(self, "_job_manager") else None
        if _active is not None:
            restore_item = self._pending_item_for(_active)
        self._cancel_requested = False
        stamp = time.strftime("%Y%m%d-%H%M%S")
        ext = "png" if request.mode == "image" else "mp4"
        dest_path = os.path.join(
            self.assets_dir,
            "pixverse-%s-%s.%s" % (request.model, stamp, ext))
        if getattr(self, '_active_job_id', None) and hasattr(self, '_job_manager'):
            if not self._job_manager.start(
                    self._active_job_id,
                    allow_out_of_order=getattr(
                        self, "_run_allow_out_of_order", False)):
                self.status_label.setText(
                    "JobManager refused execution; job held.")
                return
            _pending = getattr(self, "_pending_queue_item", None)
            if isinstance(_pending, dict) and _pending.get("job_id") \
                    == self._active_job_id:
                self._pending_queue_item = None
        try:
            self.worker = _GenerateWorker(client, request, dest_path, self)
            self.worker._generation = getattr(self, '_queue_generation', 0)
            _job = self._job_manager.jobs.get(self._active_job_id) \
                if hasattr(self, "_job_manager") else None
            self.worker.job_id = self._active_job_id
            self.worker.batch_id = _job.batch_id if _job else None
            self.worker.attempt_id = _job.attempt_id if _job else None
            self.worker.project_token = getattr(_job, 'project_token', None) or self._project_token()
            _w = self.worker
            self.worker.progress_changed.connect(
                lambda pct, msg, _w=_w: self._on_progress(pct, msg, _w))
            self.worker.finished_ok.connect(
                lambda path, _w=_w: self._on_finished(path, _w))
            self.worker.failed.connect(
                lambda msg, _w=_w: self._on_failed(msg, _w))
            self.worker.finished.connect(
                lambda _w=_w: self._on_worker_thread_finished(_w))
            # Every job (including each queued segment) starts
            # its progress display from zero.
            self.progress_bar.setValue(0)
            self._set_running_ui(True)
            self.worker.start()
        except Exception as exc:
            if getattr(self, '_active_job_id', None) and hasattr(self, '_job_manager'):
                self._job_manager.fail_start(self._active_job_id, str(exc))
            if 'restore_item' in locals() and restore_item is not None:
                self._pending_queue_item = restore_item
            self._set_running_ui(False)
            self.status_label.setText("Worker start failed; job held: %s" % exc)
            return
        if getattr(self, '_active_job_id', None) and hasattr(self, '_job_manager'):
            self._job_manager.mark_running(self._active_job_id)

    def _queue_item(self, prompt):
        """Snapshot prompt + current settings so later UI changes do
        not leak into already-queued shots (ChatGPT review 2026-12-27)."""
        if not hasattr(self, "_job_manager"):
            self._job_manager = JobManager()
            self._job_manager.new_batch()
        item = {"prompt": prompt, "original_prompt": prompt}
        for attr, key in (("model_combo", "model"), ("mode_combo", "mode")):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    item[key] = w.currentData() or w.currentText()
                except Exception:
                    pass
        # STEP 2: store the full request snapshot in JobManager so later
        # UI changes cannot leak into queued jobs.
        snapshot = self._request()
        snapshot.prompt = prompt
        job = self._job_manager.enqueue(snapshot)
        job.project_token = self._project_token()
        item["job_id"] = job.job_id
        item["batch_id"] = job.batch_id
        return item

    def _add_to_queue(self):
        self._queue_item(self.prompt_edit.toPlainText().strip())
        self.status_label.setText(
            "Queued %d shot(s). Generate runs them in order."
            % (self._job_manager.pending_count() if hasattr(self, '_job_manager') else 0))

    def _on_worker_thread_finished(self, worker):
        # Only the current worker may clear the running state; a
        # stale thread finishing after auto-advance must not.
        if getattr(self, "worker", None) is worker:
            self._set_running_ui(False)

    def _is_current_worker(self, worker):
        if worker is None:
            return True
        if getattr(self, "worker", None) is not worker:
            return False
        manager = getattr(self, "_job_manager", None)
        if manager is None:
            return True
        # Physical identity is not enough: the worker must belong
        # to the current batch and the job's current attempt.
        if getattr(worker, "batch_id", None) is not None and \
                worker.batch_id != manager.current_batch:
            return False
        job = manager.jobs.get(getattr(worker, "job_id", None))
        if job is not None and getattr(worker, "attempt_id", None) \
                is not None and worker.attempt_id != job.attempt_id:
            return False
        return True

    def _on_progress(self, percent, message, worker=None):
        if not self._is_current_worker(worker):
            return
        self.progress_bar.setValue(percent)
        if getattr(self, "_cancel_requested", False):
            self.status_label.setText("Cancelling...")
        else:
            self.status_label.setText(message)

    def _on_finished(self, path, worker=None):
        if not self._is_current_worker(worker):
            # Stale/old-batch worker: keep its artifact on its own
            # job, clear physical running state if it is the
            # physical worker, but never touch current batch UI
            # or auto-advance. Duplicate notices are dropped.
            _accepted = False
            if hasattr(self, "_job_manager") and worker is not None:
                _accepted = self._job_manager.complete(
                    getattr(worker, "job_id", None),
                    attempt_id=getattr(worker, "attempt_id", None),
                    output_paths=[path])
            if getattr(self, "worker", None) is worker:
                self._set_running_ui(False)
                self.progress_bar.setValue(0)
            # Import is a separate responsibility from recording:
            # only import when the artifact belongs to the
            # project currently open.
            _wtoken = getattr(worker, "project_token", None)
            if _accepted and (_wtoken is None
                              or _wtoken == self._project_token()):
                self.media_generated.emit(path)
            return
        _token = getattr(worker, "project_token", None)
        if _token is not None and _token != self._project_token():
            # Project changed during generation: keep the file on
            # disk, do not import into the other project, and stop
            # auto-advance so queued jobs cannot leak across.
            if hasattr(self, "_job_manager") and worker is not None:
                self._job_manager.complete(
                    getattr(worker, "job_id", None),
                    attempt_id=getattr(worker, "attempt_id", None),
                    output_paths=[path])
            self._cancel_requested = True
            if hasattr(self, "_job_manager"):
                _nxt = self._job_manager.next_pending()
                if _nxt is not None:
                    self._job_manager.hold(
                        _nxt.job_id, "project changed")
            if getattr(self, "worker", None) is worker:
                self._set_running_ui(False)
                self.progress_bar.setValue(0)
            self.status_label.setText(
                "Project changed during generation; file saved but "
                "not imported: %s. Queued jobs held."
                % os.path.basename(path))
            return
        if hasattr(self, "_job_manager"):
            _jid = (getattr(worker, "job_id", None)
                    or getattr(self, "_active_job_id", None))
            if not self._job_manager.complete(
                    _jid,
                    attempt_id=getattr(worker, "attempt_id", None),
                    output_paths=[path]):
                # Duplicate/stale notice: never leave the bar at
                # 100% (or the UI running) because of it. Only the
                # physical worker may reset the display, so a late
                # duplicate cannot disturb a next job already
                # auto-advanced.
                if getattr(self, "worker", None) is worker:
                    self._set_running_ui(False)
                    self.progress_bar.setValue(0)
                return
            if getattr(self, "_active_job_id", None) == _jid:
                self._active_job_id = None
        self._set_running_ui(False)
        # Completion stays in the status text; the bar returns to
        # zero so it never sits at 100% until the dialog closes.
        # A queued next segment then reports its own progress
        # from zero (see _run_job).
        self.progress_bar.setValue(0)
        self.status_label.setText("Imported: %s" % os.path.basename(path))
        self.media_generated.emit(path)
        # JobManager is the single source of truth for the next job.
        _next_job = (self._job_manager.next_pending()
                     if hasattr(self, "_job_manager") else None)
        if (_next_job is not None and _next_job.state == "queued"
                and not getattr(self, "_cancel_requested", False)):
            _req = _next_job.request
            if isinstance(_req, dict):
                _prompt = _req.get("prompt", "")
                _model = _req.get("model")
                _mode = _req.get("mode")
            else:
                _prompt = getattr(_req, "prompt", "")
                _model = getattr(_req, "model", None)
                _mode = getattr(_req, "mode", None)
            nxt = {"prompt": _prompt,
                   "original_prompt": _prompt,
                   "job_id": _next_job.job_id,
                   "batch_id": _next_job.batch_id,
                   "model": _model,
                   "mode": _mode}
            self._pending_queue_item = nxt
            self._active_job_id = nxt.get('job_id') if isinstance(nxt, dict) else None
            if isinstance(nxt, dict):
                self.prompt_edit.setPlainText(nxt.get("prompt", ""))
                # Restore snapshotted settings, not current UI values.
                if nxt.get("model") and hasattr(self, "model_combo"):
                    if self.model_combo.findText(str(nxt["model"])) < 0:
                        self.status_label.setText(
                            "Queued model %s is not available; generation "
                            "held. Clear the model filter and retry."
                            % nxt["model"])
                        if hasattr(self, "_job_manager"):
                            self._job_manager.hold(
                                nxt.get("job_id"),
                                "queued model not available")
                        return
                    self.model_combo.setCurrentText(str(nxt["model"]))
                if nxt.get("mode") and hasattr(self, "mode_combo"):
                    idx = self.mode_combo.findData(nxt["mode"])
                    if idx >= 0:
                        self.mode_combo.setCurrentIndex(idx)
            else:
                self.prompt_edit.setPlainText(nxt)
            self.status_label.setText(
                "Imported. Running next queued shot (%d left)."
                % (self._job_manager.pending_count()
                   if hasattr(self, '_job_manager') else 0))
            self._resume_job(nxt.get('job_id'))

    def _on_failed(self, message, worker=None):
        if not self._is_current_worker(worker):
            if hasattr(self, "_job_manager") and worker is not None:
                self._job_manager.fail(
                    getattr(worker, "job_id", None),
                    attempt_id=getattr(worker, "attempt_id", None),
                    error=message)
            if getattr(self, "worker", None) is worker:
                self._set_running_ui(False)
                self.progress_bar.setValue(0)
            return
        if hasattr(self, "_job_manager"):
            _jid = (getattr(worker, "job_id", None)
                    or getattr(self, "_active_job_id", None))
            if not self._job_manager.fail(
                    _jid,
                    attempt_id=getattr(worker, "attempt_id", None),
                    error=message):
                # Duplicate/stale notice: never leave the UI in the
                # running state because of it.
                if getattr(self, "worker", None) is worker:
                    self._set_running_ui(False)
                    self.progress_bar.setValue(0)
                return
            _job = self._job_manager.jobs.get(_jid)
            if _job is not None:
                self._pending_queue_item = self._pending_item_for(_job)
            if getattr(self, "_active_job_id", None) == _jid:
                self._active_job_id = None
        self._set_running_ui(False)
        self.progress_bar.setValue(0)
        self.status_label.setText("Failed: %s" % message)

    def _on_cancel(self):
        # Stop auto-advance; keep unexecuted queue and finished assets.
        self._cancel_requested = True
        if self.worker:
            self.worker.cancel()
        # Immediate feedback so the dialog never looks frozen while
        # the worker winds down.
        self.status_label.setText("Cancelling...")
        _cancel = getattr(self, "cancel_button", None)
        if _cancel is not None:
            _cancel.setEnabled(False)


# Official PixVerse horizontal logo, rendered from the brand-page SVG
# (pixverse.ai/en/brand): light = white wordmark for dark themes,
# black = dark wordmark for light themes. Unmodified artwork.
_LOGO_LIGHT_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAZAAAABTCAYAAACxtFFiAAAACXBIWXMAAA7EAAAOxAGVKw4bAAAg"
    "AElEQVR4nO2de3wjZbn4v5Oku8vu9pK2Sdu0iavo8YJHUeT684YCoojo4tHDRVwQEFCRAyJ6FBEE"
    "74gcLqKgLIgIqMtF4QAiiyIichVR0Z+w0G3TbZMmbbPsrck85493kuYyaWcmk253eb+fTz5pJ/O+"
    "82SSzDPP+9xAo9FoNBqNRqPRaOYLo9kHyF95XMww8odgFPYxjHyvYRTyGOZzwK+Bu41Va7Y1WwaN"
    "RqPR+E/TFMj0FZ+MYBTOM4zCMRj5FsPIG4ZRMCg9mwYwCpwN/NBYtcZsliwajUaj8Z+mKJCtl5/x"
    "RsMo3GgY+QGMgmEYeaP4bKNEAG4BjjRWrdncDHk0Go1G4z++K5Atl/73voZRuNkw8q3VyqNGiQTy"
    "AZDi0N8CBxur1mzxWyaNRqPR+E/Az8k2X3zuvpihX4gEl4kEBQmKSMh6Dpae1d8hETNklumwtwE/"
    "ldUrg37KpNFoNJrm4JsC2XTR1/dGQj8TCS4rKo5KJRKyVyISkjIl8n7gCr9k0mg0Gk3z8EWBvHDh"
    "RXuJBC3lEaqwOmqVSJ3XZpTI8bJ65fl+yKXRaDSa5tGwApn86k+PE2m5FWvZSiQomKEKq6Pc8qhR"
    "ImbItFEiX5DVK09tVDaNRqPRNI+GFMjE+TcdawQ3XylmqH12q6NcedT6RupYIt+V1SuPaPwtajQa"
    "jaYZeFYg2a+s+agR3HYVYgSQ0OL6y1NBG0skVPGMvRIxgGtk9cqDfHu3Go1Go/ENTwoke95tHzUC"
    "+R8hgYBICJFQQCQUrFAOZqjK6rBbzrKc7aVlrLLXlBJpAX4hq1fu6eu71mg0Gk3DuFYgmXNvPxLD"
    "LCkPJIhIEDFDi6otjBqlYFkptkqkItw3VK5ElgN3yOqVr/T93Ws0Go3GM64SCce/fNdrDaPwmGEU"
    "WjAKGEaBmed8PhDYOo6RD6hEwYJhBPJWAmExebBgGKWkwnxZcmHBMIx8gIB94qF1+EFgP2PVmmH/"
    "T4NGo9Fo3OLOApHgL5Fgi0iwZHnMPIdCIqFAhWVRFY1lmwNS2hYyMWv9I8oSASAB3CWrV4Z9Pwsa"
    "jUajcY1jCyT9pfuONpAfz1gcZqUFQgEjsG3KCGzbXG5ZqJIlBRtLJG9nbSjrpWZ/61nxAHCgrpu1"
    "sMnlcrsAbwX2A3qBZcAkypJ8EPhDa2trfvtJqNFoGiXkeE8JniYIBiAYGBRmqliV9mlZbIj5gkBA"
    "7QcGgphAoDgW61mNrtyGCQQMEyRQ8xqWEvl/wE2yeuUHjFVr9AVogZHL5VqAM4H/Arpn2XV9Lpe7"
    "ALiytbVVV2LWaHZAHC9hiYR2Q0VczTjOJQhmqLiEhZgti0WChl2o7txRWaEyh3pQZpazqsYp3gtc"
    "JatXNr2ficY5uVyuDVgLXMDsygMgjipbsyaXyy1qtmwajcZ/HCmQ1Nn3L0FCS8p9HiKhGeVRUiJB"
    "xFy0eO58j5DYR2XZKZFapWOJ9VHgG807NRo35HI5A7gRZSG64TDgcv8l0mg0zcaZBSLBqJihSuVR"
    "86ysE5GWJSIh014p2ITq1jjZZ0qb1Ib71iiRM2X1yjOad3o0LjgcONjj2I/lcrk9/BRGo9E0H0cK"
    "RCQYqFUewSolUrRAWpagFEqtZWFWK5HqqCzbJEObsvCWRaP4lqxeeUwTz5HGGcc2OP4/fZFCo9HM"
    "G04tEBvlUeb7qLBAQoblC7FVCrb+keolqlmTDEthv0UlYgA/lNUrD2nqmdLMxV4Njn+VL1JoNJp5"
    "w1EUVtFhbmBYUVEGIgUMw0AolKKkwIqYkpYliLml9H/ZM1IbjWUTlWUaECjug0hlNFbpeGJVzSqE"
    "UJFZBxir1jzYyAlZKORyuTc1YdqtwAvARiDtV/ST5f/obHCaXfyQpRnkcrkelNPfK/9obW3N+SiP"
    "AXhd8numtbU165csmhc3zsJ4JaAsDExLiRRK4bwKA6VW1IVdzJZdgkY+WxuqWwzptQnRLamQ0jYp"
    "KQoTjED1/uVKR8AwlwK/ktUr32KsWvO3Bs7JQuHhJs+/JZfLPQs8DdwP/A54wotSaW1tlVwuN4bK"
    "9/DKSANjm02Uxj6PLwFf8UkWUN0713oYt43GFKFGU4FTH0h11jlCqGIpSyRQ2k/MUFDMlpbaUu4e"
    "Gk3VbKsXChwQ1F3wXbJ6ZaK5p22nYAnwGmAlcBHwKPBMLpf7ci6XG/Aw3+8alMfLBXFeaG1t/Qvw"
    "2wamODGXyznPuZqbT3ocd1Nra+uYj3JoXuQ49oFU+z5UVFaoRrkUlYlptuxSv3yJg0ZTZdFYsyuR"
    "ch9KQIABlBLpauqZazIisj0eK0TkHBH519TU1EVTU1MRF/J+r4HjpkTkF808n40iIpc08P4GROQ9"
    "fsgxNTUVF5H3e5TjEj9k0GiKOLNAqFUSNX+bIcQMIqb635TQLnUtC7OeEpml0ZRZ3L86FLiYY1Kh"
    "RF6FquC7rLmnb6dlMXAa8NTU1JSjC19bW9t9wA88Hu/Utra2SY9j54tbgaEGxp/skxwfB4Iexj3c"
    "1tb2J59k0GgApxaIGaqjPAJQvnRV/jBDi8QMBZ01mqqNysLGyqjdvzoZsUKJ7IXqJdLS1DO4cxMF"
    "bp+amvqCw/0/AVzjYv48cEpbW9sNriWbZ9ra2vLA9xqY4l1TU1Mva0SGqampxcAJHodr60PjOw4t"
    "kEApVFeVLCkuXZX7PwI1lknlMlZ1yG49JVKxLGXWhvba5YXYhQIHBHgXsHpHLHmyHZavZnucPzk5"
    "OacTuK2tLd/W1rZKRA4XkcfmmPOXIrJ3W1tbIxfleUVErhKRbR7PoSEiJzZ4/A+KSNTDsVMicpNf"
    "50GjKeIwCstSDFa0lbXRipyqb02bpiwNBApTQmXoLoDYRFaBXajuTDRWschi7X62ocAYhhggRwJ/"
    "Ai529F419fji5OTkX9vb2+e0Ftrb29dMTk7eDKwA9kZFZy0HJlDVeP/Q3t6ebqawzaC9vX1scnLy"
    "BsBr4upxk5OT57S3t2/1ON6r8/wHDRxTo6mLozvz4dOTKyTfuo5i+XbUc+lBRWOp0nbDKNAS2vqc"
    "YeSltpR7wSBQ01SqrLx7qZR7wKgoDZ+vnKN2f6O0fyAfUA2pZCvwOmPVmn8293T6x8TERE2x4wXA"
    "C8BrOzo6ntvegmwvJiYm9kTdkHjlyI6Ojp96OO4ewCMejlcAVnR0dDTiv9FobHGVSEiZJVGBISDF"
    "rZVWQKEQ2iUY5AUby4Lqsu2UWRJl+5tiLbUZlFsutuXgK/NJTEwJEDCM/GKQU/F+B6dRLAO+Chy5"
    "vQXZXnR0dDw8MTHxEMqy8sLJgGsFgvIveeHmRpTHxMREFBWU0gW0AYuAHDAFPAs809HRMe11/mYy"
    "MTGxCCX7CpTsj3R0dDztYR4D5Q9cAfQDS1Fh8IJKyt2IOidDwGBHR8e8tJmYmJhYhnp/MaAV9fvc"
    "gvpshoF/dHR0+JbAaocjC2TotPQKM79snWGYZRaHWWltVFkl6v88gUB+Y0toerSmOVTRUgjUtrCt"
    "aUhl5AMzVkq55VJmbVTMW2bVBIpj81MgYWPVmoV4Z19DNptdyHK+NhwO/7V6Yzab/SzwIQ/zfSkc"
    "Dt9hzXEUqpeIV04Kh8Oz3qlns9kPo3qWuMVELV+9Cfixh/FFbM9fPbLZbBfqgrDYw7HeHg6HHeew"
    "ZLPZXuBQ4N3AW5i7LP808Bjwa+A24JFwOOzpu5vNZlfjvqTN5eFw+NqyOaLA0cAHgH2ovEk+IRwO"
    "X+VQlmKO1JtRNwsdDuUpAM+jEnR/B9wLPB4OhxtWKtlsdglwIPAe4ABgV+a+hj8D/Aa4E7g9HA5v"
    "a1SOchxZIAXLGWcQqJLW8n9YaeM178QQCiZLQ2JiWDZKjaUgzhpNFUubqGllTt9JWemUog+lzTDy"
    "uwL/cvKeNbPyEeBzNtsTeCuxUV4G5SaUpbiPh3kAVmez2T3C4bDtmn82m12BCjdu8zD3eeFw+Ols"
    "NrsOuBB1V+qFk4BPudj/Y3hTHn/BYYJnNpvdE6W4/wM3jeagBXWB3Rv4IvBENpu9FLjGw0Xztbj/"
    "/twCkM1m24FzgRPxWBYnm80aqF5D5wG7e5kDdVF8mfUohsBPZrPZG1DK7kkPcvWiLNCPA45zsyx2"
    "tR4nAqlsNns18O1wOJxyK4cdDjPRwUQwRTDFQGxCdyvDea2oLDOISDBQMENL6iYNmvVCdWdJMjSr"
    "w3hnyScxK0rLv8SPk7bAuTAcDhvlDxEJoC52+6AuXusbPIYXK8MR4XB4GrVENuVxit2Ac+xeyGaz"
    "IeA6vCmPe0XkPEvGrcD3PcoHcEw2m3WUo5TJZIJ4zyG5ZC5rIJvN9mWz2R+j/DpH4E552LE7cBXw"
    "l2w2+64G53JENpvdC/gz8Gm8K4/9UMr2Nrwrj3q0oy7+f85ms99yIVNLNps9HfgnSjm7VR7VRIDP"
    "As9ks9nPZ7PZhlMcHH1ZTBEKIgQoVr0qWiJCbTSWqHDfMnOkUJBlAUM2QbW1MVexxAqLRaosi7rF"
    "FWuivqQ0dofpoy4y6+/eFZ2dnQKkrMdDmUzmWtSP3Ksv46WZTCbS2dlZcRfjl8zhcHhdJpM5EfCa"
    "H3JWJpO5ubOzs6J+lYh8DvcNrwBGgaM6OzsLZXN9H/g83i64baiLtZPllPeIyAoPx5gArp9th0wm"
    "c4iIXIfz5Rk3vAq4M5PJXAh8vrOzc04/icfvz77AF1BRfp7IZDL/JSLf8TreJfc72SmTySRE5OfA"
    "nk2QoRXly3xvJpM5orOzc9DrRI4sELWEVbRC1AW6ZIWYNkmEVdZIwQwur+0+OHu59tkaTVEzR72E"
    "wpr5k15P1M5EZ2fnZpQl8mwD07zRJ3Fs6ezsvBG42uPwAHBNJpNZUtyQyWT2Ar7sYS4TOKKzs3ND"
    "lXzDwBqP8oE6/07wGvjxw87OzhfqvZjJZM4CfkVzlEc5ZwC3ln8WPvM+PCqPTCZjZDKZLwHzpTye"
    "B26fa6dMJrMPyq/UDOVRzn7AnzKZzKu9TuDMAgHLB1I0LFRNXsPSP2JZITbxWcVtoYIpi4MBtha3"
    "VFgPNRV6pcqiKPlHbCr02uSYlM1hzW8SYDB0/OrnHJ6X7Y6fFogdnZ2dufHx8WvxdlEF6Kne4LfM"
    "InIqymL4Nw/DX41aEz9rfHx8uYhcj7cSIOd0dXXZFnoUkUvxvpy3x/j4+J5dXV11q/yOj4//m4gc"
    "5GFuYZY2wePj458Vka97mNcr7wZuHh8fP7Srq6uuX6TZ33mb452C+o7MF1d0dXUVZtthfHx8DxG5"
    "C2/LrF7oAdaOj4+/uaury7V/2JEFUlzCMq1H+d9gVBZSNItZ6YEKS6RQCC2XKr9FvSZR7hpNhWzm"
    "qLVqkOCCL5exHfhLA2PDvklRh66uro2oToVeI0c+Mz4+vg8qiXRXD+PvRpn69fg9au3dK3NZIad4"
    "nPf2rq4uW+tyfHz8w8A3PM7bCAcD52+H49oyPj7eivebJy9sA3442w7j4+Mx4H+ZP+VRpAf4+fj4"
    "uGv/kWMfiIlaxgoYVtoHSvuo5+JfNghgCHlY3iKSsvFtWFnmUpVlPnejKbEyROr7QkrbNmLKd52f"
    "lu3PfNyNiUgjoYU1Nx/NkLmrq+vxdDp9FqrkvFsCKKeoF+djEji6u7u7bn+Urq4uSafTlwJXepgf"
    "4Ih0Ov2Z7u7umgZP6XR6uYh4bRN8qd3GdDq9q4h4ldUPzkqn03d3d3ffa/fifFogInIac4co+8lN"
    "3d3ddSOf0ul0yLKSG3WUe+X1wNdRgQiOcWiBWEqk9CwIRUuk6COptj6K/hH1t2kGFptmMGRf3r1Y"
    "cbfaigiKVTLeNhoLCYmY1fvXVPI1kdDxLSddnvFyVndy/r2BsfPZ1e5i4A6PY738IAvAf872gy/j"
    "eryfi11QIdF2HI23O9F/onIy7PgflAN1e3JhOp12VsS1SaTTaQMVFTWfXDbH68eiGoVtTz6RTqdd"
    "5eE4XsKqWL6ylIeUbTeLSqS0bDWjSExrGStfCLbWht7OqUTMSiViU0jRrNtoKo8ET190yndu83Y+"
    "d17S6fQS1PKQV+atMVF3d7egfmAb5trXJ77Q3d3tKFqmu7t7E3MsTczBSalUqiKFyvrfa+b5ZXZW"
    "UzqdfjMzeQlueQI4DngdqqPhPqjlKC+Kc3fggx7l8Is4KqPcLTeiEhRfbY2PAq9A+elOQFU8tlvS"
    "fExEHqo3qfVbtA09d8A4qtvlvqg8rH9HfVZelqeDqBwYxzhfwhIwDCEgBgVEBfIagiGo3ugi1vJW"
    "WThvBULeZHmLGONzJgGWiiaWlqKkbOWschmLuqHAzwmcuORTF+yQPRCaac6nUqmgiHwLlbjllSeq"
    "NzRT5u7u7rFUKvURlF+imdWV7wAcx+oDiMjlqGgjL3K9GngrlR0P3yoiXj6bjcBquxdExNXSRBmX"
    "Av8ViUTKlzuHgIdSqdRVqKii3VzOuQqVMFoto0cR3SEiXlov3x+JROxuuFKo5OQ/lDakUjHg/ajE"
    "zJcDl0UikbpvTkQOx5tCewJ4byQSGS7bth54KpVKXYeyetyW/z8slUqFI5GIo5sDh2G8VFggIrXO"
    "9Jn/QSRgWR2VS1p5M7DMNIMB+5a0wRpLxCZUt44lEipPLtyMhL4mEtxnl1PP3SGVRzNIpVKhVCq1"
    "IpVKvR8VIthIXbDhSCQy7yHRkUjkHuCbTTzEeuCYSCTiqi98JBJZhwqJ9Up1oqDXz+baSCRSk4CZ"
    "SqXaUBnWbvk98Okq5VEiEok8j7Im3Fb6PSiVSjV7rf/vwF2oRmC/RlkGxbBmL4r+DalU6qhUKjVn"
    "8EgkEklGIpHLUbkwhzN3PtMRHuTZBBxepTzKZZhGBWHUjfKrwyKUzI5wGMarfB7K2lCZ6SqpULnA"
    "ZxIMFQbKsV6ucovWwXTBXL7IYNJJEuBMqG6F1WFQUxalmFzInQZ8cenpZzzv9AQsVBq4GztlbGzs"
    "6Kpthoh00niWcRHb9rPz5Pg/G9gf1TDMT/LAh6LR6LiXwaLaxR7q8dgrx8bGeqLR6OjY2Fi/iHzA"
    "4zy2znMReSeq+J9bzo1Go7Mq00gk8vTY2Ng1qFIZTgmilsF+Wb7Rh+9PHlWm5oJoNFr3BkdEvCyF"
    "LkdVMWBsbOxZlEJ6BlhnPf4BrItGo6U3EYlECsyRKzQ2NrbEY6j21dFodNY8rkgkkh8bGzsH9/7D"
    "t+AsydX5EpbKAynmf5QvXxUViqVOrCu9yhIpRmdZDxHyBq2LxJioydWwjlWzTWxyQKhWHvKcAV9c"
    "/pmT7nHyfnZydsFjOQcXXDv3Ls0hGo1Oj42NHQk8jr8O4bOi0egfGxh/D+oi8koPY1tQ69Zfw3vL"
    "2nui0ejf67zmJSHNBHYfGxtzspTm5cbkDVQpkAZ5Djg4Go3+w8G+o1SmjrmlWOuqmszY2NjDqLv+"
    "+4F7o9HoXJGOr0N9/m7ZZWxs7DQH+4VQQSFuvlNvcLqjQwWilEi5pVEM4y0qFUunEEB989Q+BgGC"
    "MzsD+QKtEgQjoLwW9kmAtkmGlaVM1NgtApcacFnr547ztcrk9ma+k6pccHtPT8+jdi/Ml8zRaPSZ"
    "0dHRk4Cf+DTlrXgLEy4RjUZldHT0Ury3jv342NjYd0XEa3SQrfUBICJeajsFcOkLcklNtE8D3x8B"
    "Du3p6XGiPIhGo1tGR0fvQVW29ZNOVBfUYg2w1Ojo6DWGYXwjGo3aNlDz+NmAuuFoFq8aHR01enp6"
    "5vxAHEdhzURczTjVSz4QpGpbeeQWCMUQ3yCmBAPTZmBZ/dBb2yTAYjhu+f53igTf3v7fR13U9vlj"
    "dirlsYDZhirGtt3p6em5Hnf91+vxHHCskx+LA65B9YXwwkusHA0vFX6fZ3YfjNeqwc3EzxIqt/b0"
    "9Dzlcowf3525iACfEZFnR0dH6zmzF+Jn04LDVQwXmehQYCaMt6g4ahWGfda6Uh7Kob6tEGirrr5b"
    "m3kektqcjqAgoXUiwWPCZ3/g+I4vfrDRqrIad5za09Pzt+0tRBmfAv5/g3N8uqenx5eclp6enhyN"
    "XZiO8jju8p6entlKZDS73pUX/My2vtPDmBtxWNjQB1qBH4yOjl64YcOG6mWzhfjZgMPPx9USlnKO"
    "zyxRlf8vzGSpl/wi1v9qoUtV8RVgulBok1BgyK5y7kzmuVQvY20xkO8JXNn15YN2eotjAS5hXYJy"
    "UNZlvmXu6enJbdiw4UFULL5XztywYcMdvb29vnSRE5HLmN/Ol1uYIw9FlPtwoVFz7Wng++P6pqan"
    "pye/YcOGI4EHUPkT88HpKN/ddcUNC/B3XsSRbnBcjbdYidessELsLI/arPWZh+olYpqBlulCYBe7"
    "5D+bTHJBgneLBN/Vdd7bL+s69507vfJYgHwb+HRvb++C+rZv2LDhaFSHwEZ4M3C2D+IA0Nvb+zT1"
    "M8GbwfW9vb1zRY7NZ9UAp9StFOwBT++vt7d3CBXN93sfZZmLyzZs2NBe9v9CrZDh6PNxHsZb1n8j"
    "gIGJVDrTDQNDZpzpygoxCBiVNbQClt2yrWC0hwLBTVAbeVUWbfW8AedHvvaG+fyAFwQL5M5kEji5"
    "r6/PUQ/v+ZR5ZGRkN1E9Ofzg7JGRkfv6+vrW+jGZFdLrt4O2HnWd50VEZN6qBrig5sLZwPdni9eB"
    "vb29oyMjI29DVWX4Mo1Zs05oQ3V9vApAREabfDwvmIZhOGro5ikKayYCqywL3e41a3x5CfjiX9sK"
    "tC8NhZJ1stG3GGq55OroN3absxGNxncE1fP7i319fQvOzzQyMtKKykVZ6tOUBnDdyMjI7n19fX60"
    "+rwD5Zxf4cNcs/FAX1/f4w72ewxVUt0t30Yl4zWDkSbN65q+vj4TuH5kZOSnqH73K1F5KnvQnNph"
    "JQWCWtLywh/x0XKuotDb2ztr2fkirvJAzKJ1Qa2iKP9fLG9HueIovq58JQZisiRfCCwKBUPbqpTI"
    "PQbyrd5vr1gwX7AXEZPAT4HL+/r6Gin13jSSyaSBurnwkm8xGzHg6mQyeWgsFmvIlOrr6yuMjIxc"
    "RnPDYMF5yHDdOkxzcKiInBeLxRxHlo2MjLSLyJZYLOY2O32709fXJ6gcjocBRkZGAqjv2R6om4E4"
    "yl/yMpSl4tW39NKyv59CWVBuEz3fBLzQ19f3oNMB1vvp8ukmCXClQCglERqGYEhZFnpp+Uo9lysU"
    "sepmGVCWZKi2bSmY7csCwTHrU3he4Bv9F0Udn5CdmXlaDhoHnkZFo/wOWBuLxTwvB8yTzCeLSCNF"
    "IGfjEFQ564ZL/4vIj1CF6ZqV1DmCw46IIvIbVJ0st537Xglcl0wmPxKLxWZd0kgmk0HgYyJyAfBQ"
    "Mpk83K0S2R7Ltslk8uWoisoXALeV3zxYlsnfrUf1uFZUCfT/AE51edhYMpk0YrGY9PX1bUsmk7/C"
    "fYHJEPCzZDJ5cCwWmzOEOZlM7i0iFwMrksnk22Ox2NMuj1dXiDmpjsIqWh2GpSlqrBADDClmq5dl"
    "rZfsE6V8thYKHUtDoecg+EOQnwxc3K6XqxrnFupH5WxBOcc2AutjsdjEvEnlA8lkci98uLjPwTeT"
    "yeT9sVjMNlnSKbFYLJNMJn8CHO+TXNVcEYvFHP1eYrHYpmQyuQZvAQfvA55MJpNfBW6NxWIVa/bJ"
    "ZLIT5e/5POqCCkoR/zyZTH5wB7BETkZl6t8CPGV9Zmtisdg/ZxtkWWW/Hx4efsAwjKNRSYROWVyl"
    "LK/FW4XifuDRZDL5HeAGEXmyv7+/NHEymVyEWoo7AdUeoMhaS4k4SrycDUcm2K1H/WuFaS5epxSI"
    "oSwOo+gQV0tSRX+Iet3KUDco/V8aV7b/6JZNEjSM3Q75SX+9EgwvWoaHh73ejl3Y39//GV+Fccjw"
    "8PCleCtD/pH+/v7rZttheHi4E7WW/xIvsrnkGeCN/f39jhyJ9RgeHn49NlWLfWAaSPT39zuu6TQ8"
    "PPw6S5ZGQ3pTqFIgAF1A7yxz/hL4YH9/v6PIyeHh4UdQy0VueUV/f7/rdqzDw8NLgWHsczH+hlr6"
    "ewJV9yqJivaaQN0nt6IqKR8PfNTloQf7+/tL3+Ph4eGgdQy3VY2ryaE+m42ojqE91F8aGwHe1t/f"
    "31Aelct+IGXJhKXeINRtdyt1stZz09v4U3oDD6c3GA+mkns38gY0Oz/Dw8MB1F3afCgPUO1vLx8e"
    "Hm7oYtvf3/9nmpOs9jM3ysOS5UlUYESjRFBtAF4L9DG7QjoU+Nnw8PAiH47bDI6gfiLfa1A9aC4G"
    "7kM16kqhlPdWII36bN0qDygr/Q7Q399fQFlwjdKKKh+/O+q3MptfpQ9YOzw8/PJGDuiunDtScqjP"
    "KArTPvscoSBmRdb6tGnyr6ksD6aSjG3ZZHU15LBG3sDOiljn2ctjZ5NZRM4SkUM8zp3zOO4oEWk0"
    "xwQRuaSR81Ln4aneloh8VkQ2NEGe2R7vE5GbhoaG5lQi8/mdHxoaMkTkE/N8LoqPmkq3IvIrEblp"
    "nuXoF5G1Q0NDu7o+gRaOFIgglVaICFKdMEhl7/TydremCKktm3g4PcJzG6fIi1lUHpgiB535zoea"
    "XT1Ws4MyNDS0P6r7nRcup7Gic5cPDQ01Gu11C2qZxC8exWNU1cDAwChwJKp4xHxyGHDD0NCQl6qz"
    "zWIfXFSd9ZG1AwMDv6neODAwIChfheuluAYZANYODQ3ZVReeE+eZ6OWZ5dg/1xZXFDbl8/x9Ms3T"
    "kxk2F/IVhRetfZaawgFehNfs3AwNDfWhwoq99ND+G6qQ3S+Amz2KsBS4cWhoyEsvDQAGBgamgSu8"
    "jrfhEuti41Wetag+7POtRD7AwlIip2yHY5rAF+q9ODAwMIWq5Ds0bxIp4igl8tI596zCcRSWFBtK"
    "UR5xpf4q9gIJGIZa4kLVwkpt3cjY5o3kq5bAKnwi6u/D8Lc3wA6PF7N8e+OnzOvXrw+JyA0oR6Bb"
    "tgJHxOPxzdZcnwDeAbTPOsqe16O6ILoN1Swhqsru2ahub42QRhUBbIiBgYHr1wM9qMEAAAWoSURB"
    "VK9fb6La3y5udD4XLEWty9tGj83Xd379+vVREfnQvBxshgJwVDwenzVNYWBg4Nn169fvD/wvyp8x"
    "XwTxUODSRTVeqyKvzFgX5e1tZ/YRJrZt4Z+5NKPOlAemyKGffNsfvDTR0ey8nI/qFe6FM+Px+JPF"
    "f+Lx+AiqkJ1XPrV+/XrPvrp4PD6KTQ9wD1wZj8c95+mUE4/Hb0At48zXksklwKHxeNxruXs/+RiN"
    "K3M3TAMfisfjjpR/PB7/Fyoa7WdNlWqGR4G94vH4n90OdBWFJSKWP4SZZauy5aqthTxDm6YY3jTF"
    "tkKhxvlerTxK80LUFHQ0Vhnz6VBcaDIPDg6+T5Tj3Mtcd4hITX0oEblaRO5pQMarBwcH4w2cm0sb"
    "dHiaIuLnUhjxePwJEdldRM4TkS1NctSOiMix8Xj81Hg8PmvF4/n6zovIgyLy6ya93+rHvSKybzwe"
    "d5T0WfbZTInIh0VkpYg81yTZpkUFebwtHo/XbQE8G66isKod4zNKwSS7bTNDmyZ5Ib+t1D9EKK/a"
    "WxkOXHK4AwVTMBEdjaVhcHDwpXjvqTEKHJtIJGquKNa2E4FNHucOA9cPDg566iufSCQewiqR4ZFb"
    "EonEYAPjbUkkEi8kEolzUFnn30RVJ/CDNHAGsGsikVjt05y+kEgk7kskEgeh2sleQuM9Zex4ElV/"
    "7IBEIuEpKTWRSEgikbgZFVJ8MuBXeaEC8CPgFYlE4tREIuG5MrK7nuhlfT5MUX6PbeY0U9NbmDbN"
    "Mid7eeTWjOIoVCkPU0rKA1OF857l9Y3shDzvcdz2LN2dwZvcLwAMDg4GUfWjJq2HWz6eSCTqVp5N"
    "JBLrBgcHz8R7V8U4avnDaxXg7wBf9zj2fzyOc4SlnM4aHBw8BzgYlV1+IO6q0z4F3Gs9fpNIJDa6"
    "FGMEb98fT71cEonEX7B8W4ODg7uiHNj7oS7Yr8ZdfarNqKWg36EKfT5udyPjUc7NwBWDg4PfR2XN"
    "vxs4yPrbaVDCKDOfzd1+3Yw4SpS68vC/rhBz0TrlQDcsRSJsKmxlm5mfWaqSsnBekYrtcyiP4j6v"
    "uvqBtzScXq/RaPxhcHBwGcqZ+wpUEMJylDN8EnXDUHwMzqa8dzSsm5kVqKTSNlSSXiuwDOXT2IxV"
    "Esh6rEskEr40JXMhYwiVMPhKVILnckvGLVR+NmPAM34ptHKcR2GJlCKwps1ptprTNUrCjfKo/tva"
    "5300v4KpRqNxiLW88Wfr8aIhkUgUUCVtntnestTDUljbVUZXTvSCFNhsbnGlPCr8H7UKo2I/Ee0H"
    "0Wg0mh0F52G8TLNNplV5krKLv0CF8qhWCgWRKmd6rVO9YFk4BZH9jtjnt9HmvmWNRqPR+IFTBfK8"
    "KebBpsh9pYt/MYKqJiKrVnlU90qvzCUpKQ9MMEyR9zb5PWs0Go3GB1xXG/3mIU/sYyJnmcL7fVYe"
    "xaWt237+p/31UpZGo9EscDyXq/7Kux97jSnyWVPkKFMIuVUeFb4QKhzum02h65ZH3rHZx/ep0Wg0"
    "Gp9ptLkMZx/0SKIgcropcoIpLJ0t67wmC51ah7u1z+63PfrOF1XUh0aj0exoeKlyWsFX7n7T4Fd/"
    "vedpAi8xkXNNkWw95SFVEVl1lAemeCqgp9FoNJp5pGELpJrT9v/j8oLICabIGabQX648ysu9z6I8"
    "MEVeccfjB8x3XXyNRqPRuMB3BVLk5Lc+sMgUjjJFzjKFV86lPKSYP4I8XBD2vuvxA3a8euYajUbz"
    "IqJpCqTIx958f7BgcpiJfM4U2bNeRV5LeWwzRd5x5+MHPtBsuTQajUbTGE1XIEWO3ve3hinsXxD5"
    "nClyYGWHQyiIjJsix935+IG3zZdMGo1Go/HOvCmQcg7fc+3rTZGVpsjuJmwtiNxvitxw5+MHpraH"
    "PBqNRqPRaDQajUaj0Wg0moXM/wFq05zyq9npMwAAAABJRU5ErkJggg=="
)
_LOGO_BLACK_B64 = (
    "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"
    "Ho/H45nK/H8x7t+eW/uwkwAAAABJRU5ErkJggg=="
)
