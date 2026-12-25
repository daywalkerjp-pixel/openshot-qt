"""
 @file
 @brief "Generate with PixVerse" dialog (prototype, mock-first).

 Flow: prompt/settings -> credit estimate + confirmation -> background
 submit/poll with progress + cancel -> download into the project assets
 folder -> emit `media_generated(path)` so the main window can add the
 file to Project Files (same hand-off the Animated Title dialog uses).

 Mock mode is ON by default in this prototype: no network, no credits,
 a locally generated sample MP4 is imported instead. Turning mock off
 requires a PixVerse API key (platform.pixverse.ai); API credits are
 separate from PixVerse Web / CPP credits. The key is kept in memory
 only here; production should store it in the OS keyring, never in the
 project file.

 @section LICENSE
 Copyright (c) 2008-2026 OpenShot Studios, LLC
 This file is part of OpenShot Video Editor (http://www.openshot.org),
 licensed under the GNU General Public License v3 or later.
"""

import os
import time

try:  # OpenShot runtime
    from qt_api import (QCheckBox, QComboBox, QDialog, QFileDialog,
                        QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                        QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
                        QThread, QVBoxLayout, pyqtSignal)
    from classes.pixverse_client import (GenerationRequest,
                                         MockPixVerseClient, PixVerseClient,
                                         estimate_credits)
except ImportError:  # standalone prototype/demo
    try:
        from PySide6.QtCore import QThread, Signal as pyqtSignal
        from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                                       QFileDialog, QHBoxLayout, QLabel,
                                       QLineEdit, QMessageBox, QPlainTextEdit,
                                       QProgressBar, QPushButton, QSpinBox,
                                       QVBoxLayout)
    except ImportError:
        from PyQt5.QtCore import QThread, pyqtSignal
        from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog,
                                     QFileDialog, QHBoxLayout, QLabel,
                                     QLineEdit, QMessageBox, QPlainTextEdit,
                                     QProgressBar, QPushButton, QSpinBox,
                                     QVBoxLayout)
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from classes.pixverse_client import (GenerationRequest,
                                         MockPixVerseClient, PixVerseClient,
                                         estimate_credits)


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

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            self.progress_changed.emit(2, "Submitting...")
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
                time.sleep(0.5)
            self.progress_changed.emit(96, "Downloading...")
            os.makedirs(os.path.dirname(self.dest_path), exist_ok=True)
            self.client.download(result, self.dest_path)
            self.progress_changed.emit(100, "Done.")
            self.finished_ok.emit(self.dest_path)
        except Exception as exc:  # surfaced in the dialog, never swallowed
            self.failed.emit(str(exc))


class PixVerseGenerateDialog(QDialog):
    media_generated = pyqtSignal(str)

    def __init__(self, assets_dir, parent=None):
        super().__init__(parent)
        self.assets_dir = assets_dir
        self.worker = None
        self.setWindowTitle("Generate Video with PixVerse")
        self.setMinimumWidth(560)
        self._build_ui()
        self._update_estimate()

    # -- UI ------------------------------------------------------------
    def _build_ui(self):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Prompt"))
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setPlaceholderText(
            "Describe the shot: subject, action, camera, lighting...")
        self.prompt_edit.setFixedHeight(90)
        layout.addWidget(self.prompt_edit)

        row = QHBoxLayout()
        row.addWidget(QLabel("Model"))
        self.model_combo = QComboBox()
        self.model_combo.addItems(["v6", "c1", "v7"])
        row.addWidget(self.model_combo)
        row.addWidget(QLabel("Duration (s)"))
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(3, 60)
        self.duration_spin.setValue(5)
        row.addWidget(self.duration_spin)
        row.addWidget(QLabel("Aspect"))
        self.aspect_combo = QComboBox()
        self.aspect_combo.addItems(["16:9", "9:16", "1:1", "4:3", "3:4"])
        row.addWidget(self.aspect_combo)
        row.addWidget(QLabel("Quality"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["540p", "720p", "1080p"])
        self.quality_combo.setCurrentText("720p")
        row.addWidget(self.quality_combo)
        layout.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Reference image (optional)"))
        self.reference_edit = QLineEdit()
        self.reference_edit.setPlaceholderText(
            "Leave empty for text-to-video")
        row.addWidget(self.reference_edit)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_reference)
        row.addWidget(browse)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.audio_check = QCheckBox("Generate audio")
        row.addWidget(self.audio_check)
        self.mock_check = QCheckBox("Mock mode (no network / no credits)")
        self.mock_check.setChecked(True)
        self.mock_check.toggled.connect(self._on_mock_toggled)
        row.addWidget(self.mock_check)
        layout.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("API key"))
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText(
            "platform.pixverse.ai (API credits are separate from Web/CPP)")
        self.api_key_edit.setEnabled(False)
        row.addWidget(self.api_key_edit)
        layout.addLayout(row)

        self.estimate_label = QLabel()
        layout.addWidget(self.estimate_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Ready.")
        layout.addWidget(self.status_label)

        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._on_cancel)
        row.addWidget(self.cancel_button)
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

    # -- helpers ---------------------------------------------------------
    def _request(self):
        return GenerationRequest(
            prompt=self.prompt_edit.toPlainText().strip(),
            model=self.model_combo.currentText(),
            duration=self.duration_spin.value(),
            aspect_ratio=self.aspect_combo.currentText(),
            quality=self.quality_combo.currentText(),
            reference_image=self.reference_edit.text().strip(),
            generate_audio=self.audio_check.isChecked())

    def _update_estimate(self, *_args):
        credits = estimate_credits(self._request())
        note = "mock: free" if self.mock_check.isChecked() else \
            "estimate only; PixVerse decides actual billing"
        self.estimate_label.setText(
            "Estimated cost: %d API credits (%s)" % (credits, note))

    def _on_mock_toggled(self, checked):
        self.api_key_edit.setEnabled(not checked)
        self._update_estimate()

    def _browse_reference(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Reference image", "",
            "Images (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.reference_edit.setText(path)

    # -- generation ------------------------------------------------------
    def _on_generate(self):
        request = self._request()
        if not request.prompt:
            QMessageBox.warning(self, "Prompt required",
                                "Enter a prompt first.")
            return
        if request.reference_image and not os.path.isfile(
                request.reference_image):
            QMessageBox.warning(self, "Reference image",
                                "Reference image file not found.")
            return
        mock = self.mock_check.isChecked()
        if not mock:
            if not self.api_key_edit.text().strip():
                QMessageBox.warning(self, "API key required",
                                    "Enter a PixVerse API key, or use "
                                    "mock mode.")
                return
            answer = QMessageBox.question(
                self, "Confirm generation",
                "Generate %ds at %s for an estimated %d API credits?\n"
                "API credits are separate from Web/CPP credits."
                % (request.duration, request.quality,
                   estimate_credits(request)))
            if answer != QMessageBox.Yes:
                return
            client = PixVerseClient(self.api_key_edit.text().strip())
        else:
            client = MockPixVerseClient(
                os.path.join(self.assets_dir, ".pixverse-mock"))

        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest_path = os.path.join(
            self.assets_dir, "pixverse-%s-%s.mp4" % (request.model, stamp))
        self.worker = _GenerateWorker(client, request, dest_path, self)
        self.worker.progress_changed.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.generate_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.worker.start()

    def _on_progress(self, percent, message):
        self.progress_bar.setValue(percent)
        self.status_label.setText(message)

    def _on_finished(self, path):
        self.generate_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.status_label.setText("Imported: %s" % os.path.basename(path))
        self.media_generated.emit(path)

    def _on_failed(self, message):
        self.generate_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.status_label.setText("Failed: %s" % message)

    def _on_cancel(self):
        if self.worker:
            self.worker.cancel()
