# Wave Lyrics for KDE Plasma 6

A lightweight, transparent KDE Plasma 6 panel widget that combines a real-time 24-bar PipeWire audio spectrum visualizer, synced LRC lyrics with vertical roll transitions, and a full MPRIS2 media controller popup.

## Preview

**Media Player Popup and Panel Bar**

![Media Player Popup and Panel Bar](assets/media-popup.jpg)

**Top Panel Integration**

![Desktop Top Panel Integration](assets/desktop-preview.jpg)

## Features

- **Real-time 24-band audio spectrum**: Captures the active default PipeWire output monitor via `parec` and computes 24 logarithmically spaced FFT frequency bands with asymmetric attack/decay smoothing and adaptive gain control.
- **Synced lyrics display**: Automatically tracks the active MPRIS2 player (`ytm-rs`, Spotify, browsers, and other compliant players), resolves timestamped LRC lyrics from local `.lrc` sidecars or LRCLIB, and renders them to the left of the spectrum bars inside a fixed-width (`340px`) container.
- **Vertical roll transitions**: New lyric lines roll upward smoothly into view while previous lines roll out; lines longer than the fixed slot elide cleanly without horizontal bouncing.
- **Transparent panel integration**: Renders borderless directly over your Plasma panel background and uses `Kirigami.Theme.textColor` so lyrics match your desktop theme automatically.
- **Built-in Media Player popup**: Left-clicking the widget opens a native Plasma popup featuring album artwork, player identity (clickable to focus the player window), track metadata, active lyric preview, an interactive seek bar, and transport controls (shuffle, previous, play/pause, next, loop).
- **Zero external Python package bloat**: Uses pure Python standard library WebSocket server (`127.0.0.1:41923`) alongside `numpy` and `PyGObject` (`gi.repository.Gio`).

## Architecture

```text
PipeWire Monitor (parec + pactl) --+
                                   +--> backend/server.py (FFT + MPRIS2 + LRC)
Session D-Bus (MPRIS2 via Gio) ----+            |
                                                | ws://127.0.0.1:41923 (JSON, 45 FPS)
                                                v
                                     org.custom.wavebar (Plasma 6 QML)
                                     - Compact panel pill: LyricLine + 24 bars
                                     - Popup dialog: MediaPopup controller
```

## Requirements

- KDE Plasma 6 (`libplasma`, `kpackagetool6`, `qt6-websockets` / `QtWebSockets`)
- PipeWire with PulseAudio compatibility utilities (`parec`, `pactl`)
- Python 3 with:
  - `numpy`
  - `PyGObject` (`gi.repository.Gio`, `GLib`)

On Arch Linux, the typical dependencies are:

```bash
sudo pacman -S pipewire-pulse python-numpy python-gobject qt6-websockets
```

## Installation

1. Clone this repository:

   ```bash
   git clone https://github.com/odeka1/plasma-wave-lyrics.git
   cd plasma-wave-lyrics
   ```

2. Run the installer:

   ```bash
   chmod +x install.sh uninstall.sh
   ./install.sh
   ```

   This copies the backend to `~/.local/share/wave-lyrics-widget/server.py`, installs the Plasmoid (`org.custom.wavebar`) via `kpackagetool6`, and enables the `wave-lyrics-widget.service` user daemon.

3. Add the widget to your Plasma panel:
   - Right-click your panel and select **Enter Edit Mode**.
   - Click **Add Widgets**, search for **Wave Lyrics**, and drag it onto your panel.

## Controls

| Action | Behavior |
| --- | --- |
| Left click | Open or close the Media Player popup |
| Middle click | Toggle Play / Pause |
| Right click | Context menu with Play/Pause, Previous Track, Next Track |
| Popup seek slider | Scrub to any position in the active track |
| Popup player badge | Focus/raise the active media player window |

## Customization

Edit constants at the top of `plasmoid/contents/ui/main.qml` and reload Plasma (`systemctl --user restart plasma-plasmashell.service`) or re-run `./install.sh`:

- `fixedPillWidth`: Total widget width in pixels on the panel (default: `340`).
- `barCount`, `barWidth`, `barSpacing`: Spectrum bar geometry (default: `24` bars, `2px` wide, `2px` spacing).
- Bar color in `main.qml`: `#a4c3ff` (`Qt.rgba(164 / 255, 195 / 255, 255 / 255, ...)`).

## Uninstallation

```bash
./uninstall.sh
```

## Troubleshooting

- Check backend service status and logs:

  ```bash
  systemctl --user status wave-lyrics-widget.service
  journalctl --user -u wave-lyrics-widget.service -n 50 --no-pager
  ```

- Clear cached lyrics if a wrong match was stored:

  ```bash
  rm -rf ~/.cache/wave-lyrics-widget/lyrics/
  ```

## License

GNU General Public License v2.0 or later. See [LICENSE](LICENSE).
