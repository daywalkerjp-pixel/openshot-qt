"""Startup splash video for the PixVerse Edition (unofficial derivative).

Plays pixverse_splash.mp4 (next to this module) in a frameless window
before the main window is shown. Click or any key skips immediately;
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
    def __init__(self, reader, fps, total_frames):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog
                            | Qt.WindowStaysOnTopHint)
        self.setModal(True)
        self._reader = reader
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
        self._timer.start(self._interval)
        return self.exec_()

    def _next_frame(self):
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
                width = min(image.width(), int(avail.width() * 0.8))
                height = int(width * image.height() / image.width())
                if height > avail.height() * 0.8:
                    height = int(avail.height() * 0.8)
                    width = int(height * image.width() / image.height())
                self.resize(width, height)
                self.move(avail.center().x() - width // 2,
                          avail.center().y() - height // 2)
        self._label.setPixmap(QPixmap.fromImage(image).scaled(
            self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _finish(self):
        self._timer.stop()
        self.accept()

    def mousePressEvent(self, event):
        self._finish()

    def keyPressEvent(self, event):
        self._finish()


def show_splash():
    """Play the splash video if enabled; never raises."""
    try:
        path = splash_video_path()
        if not path:
            return False
        import openshot  # libopenshot, bundled with OpenShot
        clip = openshot.Clip(path)
        reader = clip.Reader()
        reader.Open()
        try:
            info = reader.info
            fps = (info.fps.num / info.fps.den) if info.fps.den else 24
            total = info.video_length or int(fps * 6)
            _SplashDialog(reader, fps, total).start()
        finally:
            reader.Close()
        return True
    except Exception:
        return False
