#!/usr/bin/env bash
set -euo pipefail

if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now wave-lyrics-widget.service >/dev/null 2>&1 || true
fi
rm -f "$HOME/.config/systemd/user/wave-lyrics-widget.service"
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
fi

rm -rf "$HOME/.local/share/wave-lyrics-widget"
rm -rf "$HOME/.cache/wave-lyrics-widget"

if command -v kpackagetool6 >/dev/null 2>&1; then
    kpackagetool6 -t Plasma/Applet -r org.custom.wavebar >/dev/null 2>&1 || true
fi
rm -rf "$HOME/.local/share/plasma/plasmoids/org.custom.wavebar"

echo "Uninstalled Wave Lyrics widget, background service, and lyrics cache."
echo "If the widget is still pinned on a panel, remove it in Panel Edit Mode or reload Plasma:"
echo "  systemctl --user restart plasma-plasmashell.service"
