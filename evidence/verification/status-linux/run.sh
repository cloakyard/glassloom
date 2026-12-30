#!/bin/bash
# Run with an absolute Lightbox path and a new output folder.
set -euo pipefail
probe="$(cd "$(dirname "$0")" && pwd)/capture.py"
runtime=$(mktemp -d)
trap 'rm -rf -- "$runtime"' EXIT
mkdir "$2"
unset DISPLAY XAUTHORITY WAYLAND_DISPLAY WAYLAND_SOCKET ZED_HEADLESS SWAYSOCK
unset AT_SPI_BUS_ADDRESS DBUS_SESSION_BUS_ADDRESS DBUS_STARTER_ADDRESS DBUS_STARTER_BUS_TYPE
export HOME="$runtime" XDG_RUNTIME_DIR="$runtime" XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=GNOME
export XDG_CACHE_HOME="$runtime/cache" XDG_CONFIG_HOME="$runtime/config" GSETTINGS_BACKEND=keyfile
export LP_NUM_THREADS=3 LC_ALL=C.UTF-8 GPUI_X11_SCALE_FACTOR=1
mkdir -p "$XDG_CONFIG_HOME/xdg-desktop-portal"
printf '[preferred]\ndefault=gtk\n' > "$XDG_CONFIG_HOME/xdg-desktop-portal/portals.conf"
for appearance in light dark; do
    gsettings set org.gnome.desktop.interface color-scheme "prefer-$appearance"
    xvfb-run -a -s "-screen 0 1024x720x24 -nolisten tcp" dbus-run-session -- \
        scripts/ubuntu-software-vulkan /usr/bin/python3 -Bu "$probe" "$1" "$2/$appearance" "${@:3}"
    if [[ -n "${3:-}" ]]; then break; fi
done
