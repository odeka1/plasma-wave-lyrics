#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$HOME/.local/share/wave-lyrics-widget"
PLASMOID_DIR="$HOME/.local/share/plasma/plasmoids/org.custom.wavebar"
SYSTEMD_DIR="$HOME/.config/systemd/user"

mkdir -p "$BACKEND_DIR" "$SYSTEMD_DIR"

install -m 0755 "$ROOT_DIR/backend/server.py" "$BACKEND_DIR/server.py"
install -m 0644 "$ROOT_DIR/systemd/wave-lyrics-widget.service" "$SYSTEMD_DIR/wave-lyrics-widget.service"

if command -v kpackagetool6 >/dev/null 2>&1; then
    if kpackagetool6 -t Plasma/Applet --show org.custom.wavebar >/dev/null 2>&1; then
        kpackagetool6 -t Plasma/Applet -u "$ROOT_DIR/plasmoid"
    else
        kpackagetool6 -t Plasma/Applet -i "$ROOT_DIR/plasmoid"
    fi
else
    mkdir -p "$PLASMOID_DIR"
    cp -r "$ROOT_DIR/plasmoid/." "$PLASMOID_DIR/"
fi

systemctl --user daemon-reload
systemctl --user enable --now wave-lyrics-widget.service

echo "Installed Wave Lyrics widget and started wave-lyrics-widget.service."
echo "Add 'Wave Lyrics' to your KDE Plasma 6 panel via Edit Mode -> Add Widgets."
