#!/usr/bin/env python3
"""CamView - a simple Linux camera viewer with input/output dropdowns.

Inputs : camera, resolution, microphone
Outputs: speaker (where the microphone is played back), snapshot folder
Run    : python3 camview.py   (needs PySide6)
"""
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, Qt, QTimer, QUrl
from PySide6.QtMultimedia import (QAudioInput, QAudioOutput, QCamera,
                                  QImageCapture, QMediaCaptureSession,
                                  QMediaDevices, QMediaFormat,
                                  QMediaRecorder, QVideoSink)
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QVBoxLayout, QWidget)


class VideoView(QWidget):
    """Paints the camera picture scaled to fit, optionally mirrored/flipped."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(480, 320)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.on_frame)
        self.image = QImage()
        self.mirror = False
        self.flip = False

    def set_orientation(self, mirror, flip):
        self.mirror, self.flip = mirror, flip
        self.update()

    def on_frame(self, frame):
        if frame.isValid():
            self.image = frame.toImage()
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000"))
        if self.image.isNull():
            return
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        iw, ih = self.image.width(), self.image.height()
        scale = min(self.width() / iw, self.height() / ih)
        w, h = iw * scale, ih * scale
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(-1 if self.mirror else 1, -1 if self.flip else 1)
        p.drawImage(QRectF(-w / 2, -h / 2, w, h), self.image)


class CamView(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CamView")
        self.resize(960, 700)
        self.save_dir = Path.home() / "Pictures"

        self.devices = QMediaDevices()
        self.devices.videoInputsChanged.connect(self.refresh_devices)
        self.devices.audioInputsChanged.connect(self.refresh_devices)
        self.devices.audioOutputsChanged.connect(self.refresh_devices)

        self.camera = None
        self.session = QMediaCaptureSession()
        self.audio_in = QAudioInput()
        self.audio_out = QAudioOutput()
        self.audio_out.setMuted(True)
        self.session.setAudioInput(self.audio_in)
        self.session.setAudioOutput(self.audio_out)
        self.capture = QImageCapture()
        self.session.setImageCapture(self.capture)
        self.recorder = QMediaRecorder()
        fmt = QMediaFormat()
        fmt.setFileFormat(QMediaFormat.FileFormat.MPEG4)
        self.recorder.setMediaFormat(fmt)
        self.recorder.setQuality(QMediaRecorder.Quality.HighQuality)
        self.session.setRecorder(self.recorder)
        self.recorder.recorderStateChanged.connect(self.on_recorder_state)
        self.recorder.durationChanged.connect(self.on_duration)
        self.recorder.errorOccurred.connect(
            lambda _e, msg: self.status.setText(f"Recording failed: {msg}"))
        self.capture.imageSaved.connect(
            lambda _i, path: self.status.setText(f"Saved {path}"))
        self.capture.errorOccurred.connect(
            lambda _i, _e, msg: self.status.setText(f"Snapshot failed: {msg}"))

        self.video = VideoView()
        self.session.setVideoSink(self.video.sink)

        self.cam_box = QComboBox()
        self.res_box = QComboBox()
        self.mic_box = QComboBox()
        self.out_box = QComboBox()
        self.mirror_cb = QCheckBox("Mirror (left \u2194 right)")
        self.flip_cb = QCheckBox("Flip (upside down)")
        self.listen = QCheckBox("Play microphone through the speaker (use headphones)")
        self.folder_btn = QPushButton()
        self.snap_btn = QPushButton("Take snapshot")
        self.rec_btn = QPushButton("Start recording")
        self.reset_btn = QPushButton("Reset to defaults")
        self.status = QLabel("")

        form = QFormLayout()
        form.addRow("Camera (input):", self.cam_box)
        form.addRow("Resolution:", self.res_box)
        form.addRow("Microphone (input):", self.mic_box)
        form.addRow("Speaker (output):", self.out_box)
        form.addRow("Picture:", self._row(self.mirror_cb, self.flip_cb))
        form.addRow("", self.listen)
        form.addRow("Save photos and videos in:", self.folder_btn)

        bar = QHBoxLayout()
        bar.addWidget(self.snap_btn)
        bar.addWidget(self.rec_btn)
        bar.addWidget(self.reset_btn)
        bar.addWidget(self.status, 1)

        root = QVBoxLayout()
        root.addWidget(self.video, 1)
        root.addLayout(form)
        root.addLayout(bar)
        w = QWidget()
        w.setLayout(root)
        self.setCentralWidget(w)

        self.cam_box.activated.connect(self.start_camera)
        self.res_box.activated.connect(self.apply_resolution)
        self.mic_box.activated.connect(self.pick_mic)
        self.out_box.activated.connect(self.pick_out)
        self.settings = QSettings()
        self.mirror_cb.setChecked(self.settings.value("mirror", False, type=bool))
        self.flip_cb.setChecked(self.settings.value("flip", False, type=bool))
        self.apply_orientation()
        for cb in (self.mirror_cb, self.flip_cb):
            cb.toggled.connect(self.apply_orientation)
        self.listen.toggled.connect(lambda on: self.audio_out.setMuted(not on))
        self.folder_btn.clicked.connect(self.pick_folder)
        self.snap_btn.clicked.connect(self.snapshot)
        self.rec_btn.clicked.connect(self.toggle_recording)
        self.reset_btn.clicked.connect(self.reset_defaults)
        self.update_folder_label()
        self.refresh_devices()

    def apply_orientation(self, *_):
        mirror, flip = self.mirror_cb.isChecked(), self.flip_cb.isChecked()
        self.video.set_orientation(mirror, flip)
        self.settings.setValue("mirror", mirror)
        self.settings.setValue("flip", flip)

    @staticmethod
    def _row(*widgets):
        box = QHBoxLayout()
        for w in widgets:
            box.addWidget(w)
        box.addStretch(1)
        return box

    # ---- dropdown filling -------------------------------------------------
    def fill(self, box, items, keep_id):
        """Refill a combo box; keep the previous choice if it still exists."""
        box.blockSignals(True)
        box.clear()
        for dev in items:
            box.addItem(dev.description(), dev)
        idx = next((i for i, d in enumerate(items) if bytes(d.id()) == keep_id), 0)
        if items:
            box.setCurrentIndex(idx)
        else:
            box.addItem("(none found)")
        box.blockSignals(False)

    def current_id(self, box):
        d = box.currentData()
        return bytes(d.id()) if d is not None else b""

    def refresh_devices(self):
        cams = QMediaDevices.videoInputs()
        old_cam = self.current_id(self.cam_box)
        self.fill(self.cam_box, cams, old_cam)
        self.fill(self.mic_box, QMediaDevices.audioInputs(), self.current_id(self.mic_box))
        self.fill(self.out_box, QMediaDevices.audioOutputs(), self.current_id(self.out_box))
        self.pick_mic()
        self.pick_out()
        if self.current_id(self.cam_box) != old_cam or self.camera is None:
            self.start_camera()

    # ---- actions ----------------------------------------------------------
    def start_camera(self):
        if self.camera is not None:
            self.camera.stop()
            self.camera.deleteLater()
            self.camera = None
        dev = self.cam_box.currentData()
        self.res_box.clear()
        if dev is None:
            self.status.setText("No camera found")
            return
        self.camera = QCamera(dev)
        self.camera.errorOccurred.connect(
            lambda _e, msg: self.status.setText(f"Camera error: {msg}"))
        seen = set()
        formats = sorted(dev.videoFormats(),
                         key=lambda f: (-f.resolution().width() * f.resolution().height(),
                                        -f.maxFrameRate()))
        for f in formats:
            key = (f.resolution().width(), f.resolution().height())
            if key in seen:
                continue
            seen.add(key)
            self.res_box.addItem(f"{key[0]} x {key[1]}  ({round(f.maxFrameRate())} fps)", f)
        # default: highest resolution that runs at 30 fps or better
        good = [i for i in range(self.res_box.count())
                if self.res_box.itemData(i).maxFrameRate() >= 29]
        self.res_box.setCurrentIndex(good[0] if good else 0)
        self.session.setCamera(self.camera)
        self.apply_resolution()
        self.camera.start()
        self.status.setText(f"Showing {dev.description()}")

    def apply_resolution(self):
        fmt = self.res_box.currentData()
        if self.camera is not None and fmt is not None:
            self.camera.setCameraFormat(fmt)

    def pick_mic(self):
        d = self.mic_box.currentData()
        if d is not None:
            self.audio_in.setDevice(d)

    def pick_out(self):
        d = self.out_box.currentData()
        if d is not None:
            self.audio_out.setDevice(d)

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Save snapshots in", str(self.save_dir))
        if d:
            self.save_dir = Path(d)
            self.update_folder_label()

    def update_folder_label(self):
        self.folder_btn.setText(str(self.save_dir))

    def snapshot(self):
        if self.camera is None:
            return
        self.save_dir.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("camview-%Y%m%d-%H%M%S.jpg")
        self.capture.captureToFile(str(self.save_dir / name))

    def reset_defaults(self):
        """Back to the first-run state: system default devices, nothing ticked."""
        def select(box, default):
            if default.isNull():
                return
            for i in range(box.count()):
                d = box.itemData(i)
                if d is not None and bytes(d.id()) == bytes(default.id()):
                    box.setCurrentIndex(i)
                    return
        self.mirror_cb.setChecked(False)
        self.flip_cb.setChecked(False)
        self.listen.setChecked(False)
        self.save_dir = Path.home() / "Pictures"
        self.update_folder_label()
        select(self.mic_box, QMediaDevices.defaultAudioInput())
        select(self.out_box, QMediaDevices.defaultAudioOutput())
        self.pick_mic()
        self.pick_out()
        select(self.cam_box, QMediaDevices.defaultVideoInput())
        self.start_camera()  # also picks the default resolution
        self.status.setText("Settings reset to defaults")

    def toggle_recording(self):
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.RecordingState:
            self.recorder.stop()
            return
        if self.camera is None:
            return
        self.save_dir.mkdir(parents=True, exist_ok=True)
        name = datetime.now().strftime("camview-%Y%m%d-%H%M%S.mp4")
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(self.save_dir / name)))
        self.recorder.record()

    def on_recorder_state(self, state):
        rec = state == QMediaRecorder.RecorderState.RecordingState
        self.rec_btn.setText("Stop recording" if rec else "Start recording")
        self.rec_btn.setStyleSheet("background:#b91c1c;color:white" if rec else "")
        # the camera and resolution can't change mid-recording
        for w in (self.cam_box, self.res_box, self.reset_btn):
            w.setEnabled(not rec)
        if not rec:
            loc = self.recorder.actualLocation().toLocalFile()
            if loc:
                self.status.setText(f"Saved {loc}")

    def on_duration(self, ms):
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.RecordingState:
            s = ms // 1000
            self.status.setText(f"Recording {s // 60:02d}:{s % 60:02d}")

    def closeEvent(self, e):
        if self.recorder.recorderState() == QMediaRecorder.RecorderState.RecordingState:
            self.recorder.stop()
        if self.camera is not None:
            self.camera.stop()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setOrganizationName("camview")
    # the self-test uses its own settings so it never touches yours
    app.setApplicationName("camview-selftest" if "--selftest" in sys.argv else "camview")
    win = CamView()
    win.show()
    if "--selftest" in sys.argv:
        def report():
            print("cameras:", [win.cam_box.itemText(i) for i in range(win.cam_box.count())])
            print("resolutions:", win.res_box.count(), "current:", win.res_box.currentText())
            print("mics:", [win.mic_box.itemText(i) for i in range(win.mic_box.count())])
            print("outputs:", [win.out_box.itemText(i) for i in range(win.out_box.count())])
            print("camera active:", win.camera.isActive() if win.camera else None)
            print("frame:", win.video.image.width(), win.video.image.height(), "mirror/flip:", win.video.mirror, win.video.flip)
            print("status:", win.status.text())
            app.quit()
        win.mirror_cb.setChecked(True)
        win.flip_cb.setChecked(True)
        win.save_dir = Path(tempfile.mkdtemp(prefix="camview-selftest-"))
        QTimer.singleShot(1000, win.toggle_recording)
        QTimer.singleShot(3500, win.toggle_recording)
        def reset_check():
            win.reset_defaults()
            print("after reset:", win.mirror_cb.isChecked(), win.flip_cb.isChecked(),
                  win.res_box.currentText(), win.save_dir, "|", win.status.text())
        QTimer.singleShot(4000, reset_check)
        QTimer.singleShot(5500, report)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
