#!/bin/bash
# Pass an absolute path to the Almanac executable and a new folder.
set -euo pipefail
probe="$(cd "$(dirname "$0")" && pwd)/capture.py"
output="$2"
mkdir "$output"
runtime=$(mktemp -d)
trap 'rm -rf -- "$runtime"' EXIT
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET ZED_HEADLESS XAUTHORITY
unset AT_SPI_BUS_ADDRESS DBUS_SESSION_BUS_ADDRESS DBUS_STARTER_ADDRESS DBUS_STARTER_BUS_TYPE
export HOME="$runtime" XDG_RUNTIME_DIR="$runtime" XDG_CONFIG_HOME="$runtime/config" XDG_CACHE_HOME="$runtime/cache"
export GSETTINGS_BACKEND=memory GPUI_X11_SCALE_FACTOR=1 XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=GNOME
export LP_NUM_THREADS=3 LC_ALL=C.UTF-8
capture() {
    if [[ "${4:-}" == --startup ]]; then
        export XDG_CACHE_HOME="$runtime/cache-startup"
    else
        export XDG_CACHE_HOME="$runtime/cache-$(basename "$2")"
    fi
    xvfb-run -a -s "-screen 0 1024x720x24 -nolisten tcp" dbus-run-session -- \
        scripts/ubuntu-software-vulkan /usr/bin/python3 -Bu "$probe" "$@"
}
for layout in desktop touch; do
    capture "$1" "$output/$layout" "$layout"
    capture "$1" "$output/$layout-nested" "$layout" --nested
done
capture "$1" "$output/reduced" reduced
capture "$(dirname "$1")/fixture_x11_keys" "$output/keys" keys
for trial in cold reused reused2; do
    capture "$1" "$output/$trial" desktop --startup
done
# An isolated keyfile keeps this appearance override inside the temporary
# display. Both the test app and its D-Bus services inherit the same file.
export GSETTINGS_BACKEND=keyfile XDG_CONFIG_HOME="$runtime/dark-config"
mkdir -p "$XDG_CONFIG_HOME/xdg-desktop-portal"
printf '[preferred]\ndefault=gtk\n' > "$XDG_CONFIG_HOME/xdg-desktop-portal/portals.conf"
gsettings set org.gnome.desktop.interface color-scheme prefer-dark
capture "$1" "$output/dark" desktop --dark
capture "$1" "$output/dark-touch" touch --dark
