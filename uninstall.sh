#!/usr/bin/env bash
set -euo pipefail

systemctl --user disable --now wave-lyrics-widget.service >/dev/null 2>&1 || true
rm -f "$HOME/.config/systemd/user/wave-lyrics-widget.service"
systemctl --user daemon-reload || true

rm -rf "$HOME/.local/share/wave-lyrics-widget"
rm -rf "$HOME/.cache/wave-lyrics-widget"

if command -v kpackagetool6 >/dev/null 2>&1; then
    kpackagetool6 -t Plasma/Applet -r org.custom.wavebar >/dev/null 2>&1 || true
fi
rm -rf "$HOME/.local/share/plasma/plasmoids/org.custom.wavebar"

echo "Uninstalled Wave Lyrics widget and removed background service."
