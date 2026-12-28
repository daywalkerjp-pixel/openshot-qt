"""Startup splash video for the PixVerse Edition (unofficial derivative).

Plays pixverse_splash.mp4 (next to this module) in a frameless window
over the center of the main window after it is shown,
at one ninth of the screen area (one third width x one third height). Click or any key skips immediately;
playback end closes automatically. Audio is never played (muted by
design: frames only, decoded with libopenshot, which OpenShot already
bundles -- QtMultimedia is not part of the official packages).

Disable with environment variable OPENSHOT_PIXVERSE_SPLASH=0.
OPENSHOT_PIXVERSE_SPLASH=<path> overrides the video file.
Any failure (missing file, decode error) is swallowed so normal
startup is never blocked.

License: GPLv3 or later (same as OpenShot). Powered by PixVerse.
"""
import os

try:  # OpenShot runtime
    from qt_api import (QApplication, QDialog, QImage, QLabel, QPixmap,
                        Qt, QTimer, QVBoxLayout)
except ImportError:
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QImage, QPixmap
        from PySide6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout
    except ImportError:
        from PyQt5.QtCore import Qt, QTimer
        from PyQt5.QtGui import QImage, QPixmap
        from PyQt5.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout

ENV_VAR = "OPENSHOT_PIXVERSE_SPLASH"
DEFAULT_VIDEO = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "pixverse_splash.mp4")
MAX_SECONDS = 15  # hard cap so a bad file can never hang startup


def splash_video_path():
    """Return the video path to play, or None when disabled/missing."""
    value = os.environ.get(ENV_VAR, "").strip()
    if value.lower() in ("0", "off", "no", "false"):
        return None
    path = value or DEFAULT_VIDEO
    return path if os.path.isfile(path) else None


class _SplashDialog(QDialog):
    def __init__(self, reader, fps, total_frames, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog
                            | Qt.WindowStaysOnTopHint)
        self.setModal(False)
        self._reader = reader
        self._finished = False
        self._frame = 0
        self._total = max(1, min(total_frames, int(fps * MAX_SECONDS)))
        self._label = QLabel(self)
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet("background: black;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._next_frame)
        self._interval = max(10, int(1000 / fps)) if fps else 42

    def start(self):
        self._next_frame()
        if self._finished:
            return False
        self._timer.start(self._interval)
        self.show()
        self.raise_()
        return True

    def _next_frame(self):
        if self._finished:
            return
        self._frame += 1
        if self._frame > self._total:
            self._finish()
            return
        try:
            frame = self._reader.GetFrame(self._frame)
            image = QImage(frame.GetPixelsBytes(), frame.GetWidth(),
                           frame.GetHeight(), frame.GetWidth() * 4,
                           QImage.Format_RGBA8888_Premultiplied).copy()
        except Exception:
            self._finish()
            return
        if self._frame == 1:
            screen = QApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                width = min(image.width(), int(avail.width() / 3))
                height = int(width * image.height() / image.width())
                if height > avail.height() / 3:
                    height = int(avail.height() / 3)
                    width = int(height * image.width() / image.height())
                self.resize(width, height)
                parent = self.parentWidget()
                if parent is not None and parent.isVisible():
                    center = parent.frameGeometry().center()
                else:
                    center = avail.center()
                self.move(center.x() - width // 2,
                          center.y() - height // 2)
        self._label.setPixmap(QPixmap.fromImage(image).scaled(
            self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _finish(self):
        if self._finished:
            return
        self._finished = True
        self._timer.stop()
        try:
            if self._reader is not None:
                self._reader.Close()
        except Exception:
            pass
        self._reader = None
        app = QApplication.instance()
        if app is not None and getattr(app, "_pixverse_splash", None) is self:
            app._pixverse_splash = None
        self.close()

    def mousePressEvent(self, event):
        self._finish()

    def keyPressEvent(self, event):
        self._finish()


def show_splash(parent=None):
    """Schedule the splash after the main window is shown; never raises.

    Called from MainWindow.__init__ (before show), so defer with a
    timer: the main window appears first, then the splash overlays
    its center at one ninth of the screen area.
    """
    try:
        if not splash_video_path():
            return False
        QTimer.singleShot(300, lambda: _wait_visible(parent, 0))
        return True
    except Exception:
        return False


def _wait_visible(parent, tries):
    """Play only once the main window is actually visible."""
    try:
        if parent is None or tries > 60:
            _play(parent)
        elif parent.isVisible():
            # Main window paints while initializing; give its GPU
            # presenter time to settle before decoding the splash.
            QTimer.singleShot(500, lambda: _play(parent))
        else:
            QTimer.singleShot(500, lambda: _wait_visible(parent, tries + 1))
    except Exception:
        pass


def _play(parent=None):
    try:
        path = splash_video_path()
        if not path:
            return False
        import openshot  # libopenshot, bundled with OpenShot
        reader = openshot.FFmpegReader(path)
        reader.Open()
        info = reader.info
        fps = (info.fps.num / info.fps.den) if info.fps.den else 24
        total = info.video_length or int(fps * 6)
        dialog = _SplashDialog(reader, fps, total, parent)
        # Keep a reference so the non-modal dialog is not GC'd.
        app = QApplication.instance()
        if app is not None:
            app._pixverse_splash = dialog
        dialog.start()
        return True
    except Exception:
        return False
