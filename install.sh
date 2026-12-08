#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/odeka1/plasma-wave-lyrics.git"
BACKEND_DIR="$HOME/.local/share/wave-lyrics-widget"
PLASMOID_DIR="$HOME/.local/share/plasma/plasmoids/org.custom.wavebar"
SYSTEMD_DIR="$HOME/.config/systemd/user"
TMP_CLONE=""

cleanup() {
    if [[ -n "$TMP_CLONE" && -d "$TMP_CLONE" ]]; then
        rm -rf "$TMP_CLONE"
    fi
}
trap cleanup EXIT

print_distro_hints() {
    cat <<'EOF'

Install missing dependencies for your distribution:
  Arch / CachyOS : sudo pacman -S pipewire-pulse python-numpy python-gobject qt6-websockets
  Fedora         : sudo dnf install pipewire-utils python3-numpy python3-gobject qt6-qtwebsockets
  Debian/Ubuntu  : sudo apt install pulseaudio-utils python3-numpy python3-gi qml6-module-qtwebsockets
  openSUSE       : sudo zypper install pipewire-pulseaudio python3-numpy python3-gobject qt6-websockets-imports
EOF
}

check_dependencies() {
    local missing=()
    local cmd
    for cmd in python3 parec pactl systemctl kpackagetool6; do
        if ! command -v "$cmd" >/dev/null 2>&1; then
            missing+=("$cmd")
        fi
    done

    if (( ${#missing[@]} > 0 )); then
        echo "Error: missing required command(s): ${missing[*]}" >&2
        print_distro_hints >&2
        exit 1
    fi

    if ! python3 -c 'import numpy, gi; gi.require_version("Gio", "2.0"); from gi.repository import Gio' >/dev/null 2>&1; then
        echo "Error: missing required Python modules (numpy and/or PyGObject/Gio)." >&2
        print_distro_hints >&2
        exit 1
    fi

    local has_qt_ws=false
    local dir
    for dir in /usr/lib/qt6/qml/QtWebSockets /usr/lib64/qt6/qml/QtWebSockets /usr/lib/x86_64-linux-gnu/qt6/qml/QtWebSockets /usr/lib/aarch64-linux-gnu/qt6/qml/QtWebSockets; do
        if [[ -d "$dir" ]]; then
            has_qt_ws=true
            break
        fi
    done
    if [[ "$has_qt_ws" == false ]]; then
        echo "Warning: QtWebSockets QML module was not found in standard paths." >&2
        echo "If the widget fails to load, install qt6-websockets / qml6-module-qtwebsockets." >&2
    fi
}

resolve_source_dir() {
    local script_path="${BASH_SOURCE[0]:-}"
    if [[ -n "$script_path" && -f "$script_path" ]]; then
        local candidate
        candidate="$(cd -- "$(dirname -- "$script_path")" && pwd)"
        if [[ -f "$candidate/backend/server.py" && -f "$candidate/plasmoid/metadata.json" ]]; then
            echo "$candidate"
            return
        fi
    fi

    if ! command -v git >/dev/null 2>&1; then
        echo "Error: git is required when running installer standalone." >&2
        exit 1
    fi

    TMP_CLONE="$(mktemp -d)"
    echo "Cloning $REPO_URL ..." >&2
    git clone --depth 1 "$REPO_URL" "$TMP_CLONE" >/dev/null
    echo "$TMP_CLONE"
}

main() {
    check_dependencies
    local root_dir
    root_dir="$(resolve_source_dir)"

    mkdir -p "$BACKEND_DIR" "$SYSTEMD_DIR"

    install -m 0755 "$root_dir/backend/server.py" "$BACKEND_DIR/server.py"
    install -m 0644 "$root_dir/systemd/wave-lyrics-widget.service" "$SYSTEMD_DIR/wave-lyrics-widget.service"

    local is_upgrade=false
    if kpackagetool6 -t Plasma/Applet --show org.custom.wavebar >/dev/null 2>&1; then
        is_upgrade=true
        # Remove obsolete files cleanly by upgrading via temporary staging or direct overwrite
        kpackagetool6 -t Plasma/Applet -r org.custom.wavebar >/dev/null 2>&1 || rm -rf "$PLASMOID_DIR"
    fi
    kpackagetool6 -t Plasma/Applet -i "$root_dir/plasmoid"

    systemctl --user daemon-reload
    systemctl --user reset-failed wave-lyrics-widget.service >/dev/null 2>&1 || true
    systemctl --user enable wave-lyrics-widget.service >/dev/null
    systemctl --user restart wave-lyrics-widget.service

    if ! systemctl --user is-active --quiet wave-lyrics-widget.service; then
        echo "Warning: wave-lyrics-widget.service did not report active status." >&2
        echo "Check logs with: journalctl --user -u wave-lyrics-widget.service -n 30 --no-pager" >&2
    fi

    echo "Installed Wave Lyrics (org.custom.wavebar) and started wave-lyrics-widget.service."
    if [[ "$is_upgrade" == true ]]; then
        echo "Upgrade detected: reload Plasma to apply QML changes:"
        echo "  systemctl --user restart plasma-plasmashell.service"
    else
        echo "Next step: right-click your panel -> Enter Edit Mode -> Add Widgets -> Wave Lyrics."
    fi
}

main "$@"
