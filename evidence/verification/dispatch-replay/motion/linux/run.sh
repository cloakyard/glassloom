#!/bin/bash
# Run from the repository root with absolute paths to the binaries and a fresh output directory.
set -euo pipefail
probe="$(cd "$(dirname "$0")" && pwd)/capture.py"
output="$3"
mkdir "$output"
runtime=$(mktemp -d)
trap 'rm -rf -- "$runtime"' EXIT
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET ZED_HEADLESS XAUTHORITY
unset AT_SPI_BUS_ADDRESS DBUS_SESSION_BUS_ADDRESS DBUS_STARTER_ADDRESS DBUS_STARTER_BUS_TYPE
export HOME="$runtime" XDG_RUNTIME_DIR="$runtime" XDG_CONFIG_HOME="$runtime/config" XDG_CACHE_HOME="$runtime/cache"
export GSETTINGS_BACKEND=memory GPUI_X11_SCALE_FACTOR=1 XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=GNOME
export LP_NUM_THREADS=3 LC_ALL=C.UTF-8
capture() {
    xvfb-run -a -s "-screen 0 1024x720x24 -nolisten tcp" dbus-run-session -- \
        scripts/ubuntu-software-vulkan /usr/bin/python3 -Bu "$probe" "$@"
}
capture "$1" "$output/dispatch"
capture "$2" "$output/almanac"
capture "$2" "$output/reduced" --reduced
capture "$1" "$output/holds" --holds
