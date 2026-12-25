# CamView

A simple camera viewer for Linux. Pick your camera, microphone and speaker from
dropdowns, watch the live picture, take photos and record videos.

## Features

- **Glassmorphism look**: gradient backdrop, frosted translucent cards, rounded
  video area with a blurred backdrop behind the picture.
- **Dropdowns** for camera, resolution, microphone and speaker. The lists update
  by themselves when you plug in or unplug a device.
- **Live preview** that scales to fit the window.
- **Mirror** (left/right) and **Flip** (upside down) the preview. Your choice is
  remembered between runs.
- **Snapshots**: saved as JPG.
- **Video recording**: saved as MP4 (H.265 video, AAC sound from the chosen
  microphone), with a running timer.
- **Listen option**: play the microphone through the chosen speaker
  (off by default; use headphones to avoid echo).
- **Reset to defaults**: system default devices, automatic resolution, mirror
  and flip off, save folder back to Pictures.

## Requirements

- Linux with a webcam (V4L2) and PulseAudio or PipeWire
- Python 3.9 or newer
- [PySide6](https://pypi.org/project/PySide6/)

```
pip install PySide6
```

## Run

```
python3 camview.py
```

## How to use

1. Choose the camera and resolution. The picture appears right away.
2. Choose the microphone (used for recordings) and the speaker (used by the
   listen option).
3. **Take snapshot** saves a photo. **Start recording** / **Stop recording**
   saves a video.
4. Files go to your Pictures folder, named like `camview-20261222-120839.mp4`.
   Click the folder button to choose another folder.

Mirror and flip only change the preview. Snapshots and recordings are saved
exactly as the camera sees them.

## Add a launcher to your apps menu

Create `~/.local/share/applications/camview.desktop`, changing the two paths to
where you put the project:

```
[Desktop Entry]
Type=Application
Name=CamView
Comment=Camera viewer with input and output dropdowns
Exec=python3 /path/to/camview/camview.py
Path=/path/to/camview
Icon=/path/to/camview/camview.svg
Terminal=false
Categories=AudioVideo;Video;
```

## Settings

Mirror and flip are stored in `~/.config/camview/camview.conf`. Delete that file
to start fresh, or use the **Reset to defaults** button.

## Troubleshooting

- **No camera in the list**: check that `/dev/video0` exists and that you are
  allowed to use it (your user is normally in the `video` group).
- **Another app is using the camera**: close it, then pick the camera again.
- **Recording fails or won't play**: your system may lack an H.265 encoder or
  player. Try another player such as VLC or mpv.

## Self-test

```
QT_QPA_PLATFORM=offscreen python3 camview.py --selftest
```

Opens the app without a screen, records a short clip to a temporary folder and
prints what it found. It uses its own settings, so yours are not touched.
