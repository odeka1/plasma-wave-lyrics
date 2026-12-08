# Wave Lyrics for KDE Plasma 6

A lightweight KDE Plasma 6 panel widget that combines a real-time 24-bar PipeWire audio spectrum visualizer, synced LRC lyrics with vertical roll transitions, and a native MPRIS2 media controller popup.

## Preview

**Media Player Popup and Panel Bar**

![Media Player Popup and Panel Bar](assets/media-popup.jpg)

**Top Panel Integration**

![Desktop Top Panel Integration](assets/desktop-preview.jpg)

## Features

- **Real-time 24-band audio spectrum**: Captures the active default PipeWire output monitor via `parec` and computes 24 logarithmically spaced FFT frequency bands with asymmetric attack/decay smoothing and adaptive gain control.
- **Synced lyrics display**: Automatically tracks the active MPRIS2 player (`ytm-rs`, Spotify, browsers, and other compliant players), resolves timestamped LRC lyrics from local `.lrc` sidecars or LRCLIB, and renders them to the left of the spectrum bars inside a fixed-width container.
- **Vertical roll transitions**: New lyric lines roll upward smoothly into view while previous lines roll out; longer lines elide cleanly without distracting horizontal bouncing.
- **Built-in GUI settings**: Right-click the widget and open **Configure Wave Lyrics...** to adjust width, font size, bar width/spacing, spectrum color, transparent vs pill background, lyric visibility, and WebSocket port.
- **Built-in Media Player popup**: Left-clicking the widget opens a native Plasma popup featuring album artwork, player badge (clickable to raise the player window), track metadata, active lyric preview, an interactive seek slider, and transport controls (shuffle, previous, play/pause, next, loop).
- **Minimal dependencies**: Uses a pure Python standard library WebSocket server (`127.0.0.1:41923`) alongside `numpy` and `PyGObject` (`gi.repository.Gio`).

## Architecture

```text
PipeWire Monitor (parec + pactl) --+
                                   +--> backend/server.py (FFT + MPRIS2 + LRC)
Session D-Bus (MPRIS2 via Gio) ----+            |
                                                | ws://127.0.0.1:41923 (JSON, 45 FPS)
                                                v
                                     org.custom.wavebar (Plasma 6 QML)
                                     - Compact panel widget: LyricLine + 24 bars
                                     - Popup dialog: MediaPopup controller
                                     - Config UI: ConfigGeneral.qml
```

## Requirements

- KDE Plasma 6 (`libplasma`, `kpackagetool6`, `qt6-websockets` / `QtWebSockets`)
- PipeWire with PulseAudio compatibility utilities (`parec`, `pactl`)
- Python 3 with `numpy` and `PyGObject` (`gi.repository.Gio`, `GLib`)

Install dependencies by distribution:

- **Arch Linux / CachyOS**

  ```bash
  sudo pacman -S pipewire-pulse python-numpy python-gobject qt6-websockets
  ```

- **Fedora**

  ```bash
  sudo dnf install pipewire-utils python3-numpy python3-gobject qt6-qtwebsockets
  ```

- **Debian / Ubuntu / KDE Neon**

  ```bash
  sudo apt install pulseaudio-utils python3-numpy python3-gi qml6-module-qtwebsockets
  ```

- **openSUSE Tumbleweed**

  ```bash
  sudo zypper install pipewire-pulseaudio python3-numpy python3-gobject qt6-websockets-imports
  ```

## Installation

### Option 1: One-Line Installer

```bash
curl -fsSL https://raw.githubusercontent.com/odeka1/plasma-wave-lyrics/main/install.sh | bash
```

### Option 2: Clone and Install

```bash
git clone https://github.com/odeka1/plasma-wave-lyrics.git
cd plasma-wave-lyrics
./install.sh
```

The installer verifies required dependencies, installs the backend to `~/.local/share/wave-lyrics-widget/server.py`, registers `org.custom.wavebar` via `kpackagetool6`, and enables `wave-lyrics-widget.service` as a user daemon.

### Adding to Your Panel

1. Right-click your Plasma panel and choose **Enter Edit Mode**.
2. Click **Add Widgets**, search for **Wave Lyrics**, and place it on the panel.

## Packaging (.plasmoid)

To build a standalone `.plasmoid` archive (`dist/org.custom.wavebar.plasmoid`):

```bash
./package.sh
```

Note that the widget still requires the `wave-lyrics-widget.service` backend running locally.

## Controls

| Action | Behavior |
| --- | --- |
| Left click | Open or close the Media Player popup |
| Middle click | Toggle Play / Pause |
| Right click | Open **Configure Wave Lyrics...**, Play/Pause, Previous Track, Next Track |
| Popup seek slider | Scrub to any position in the active track |
| Popup player badge | Focus/raise the active media player window |

## Customization

Right-click the widget and select **Configure Wave Lyrics...**:

- **Show synced lyrics**: Toggle synced lyric display on or off (disabling shrinks the widget to visualizer bars only).
- **Widget width & lyric font size**: Customize fixed horizontal width (`180` to `640` px) and text size (`9` to `20` px).
- **Visualizer appearance**: Adjust bar width, bar spacing, custom hex/picker color (default `#a4c3ff`), and **Transparent** vs dark navy pill background.
- **WebSocket port**: Change port if `41923` is already in use (remember to match `WAVE_LYRICS_PORT` in the systemd service if changed).

## Uninstallation

```bash
./uninstall.sh
```

Then remove the widget from your panel in **Enter Edit Mode** if it is still pinned.

## Troubleshooting

- Check backend service status and logs:

  ```bash
  systemctl --user status wave-lyrics-widget.service
  journalctl --user -u wave-lyrics-widget.service -n 50 --no-pager
  ```

- Reload Plasma after upgrading from an earlier version:

  ```bash
  systemctl --user restart plasma-plasmashell.service
  ```

- Clear cached lyrics if an incorrect LRC match was stored:

  ```bash
  rm -rf ~/.cache/wave-lyrics-widget/lyrics/
  ```

## License

GNU General Public License v2.0 or later. See [LICENSE](LICENSE).
