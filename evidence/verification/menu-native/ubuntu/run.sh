#!/bin/bash
# Run with an absolute menu path and a new output folder.
set -euo pipefail
probe="$(cd "$(dirname "$0")" && pwd)/capture.py"
runtime=$(mktemp -d)
trap 'rm -rf -- "$runtime"' EXIT
if (( $# < 2 || $# > 3 )); then
    echo "usage: $0 /absolute/path/to/menu output-directory [--settled|--hover]" >&2
    exit 1
fi
mkdir "$2"
export GLASS_MENU_REPLAY=ports/linux/menu_tree.py
export GLASS_MENU_DISABLED_DWELL_MS=150
if [[ ${3:-} == --settled ]]; then
    # In the disabled-row probe only, also measure settled menus. The
    # cross-sibling drag and every other pointer interval stay untouched.
    export GLASS_MENU_REPLAY="$runtime/settled.py"
    export GLASS_MENU_DISABLED_DWELL_MS=470
    sed '/^    move("Weight")$/i\
    time.sleep(.32)
' ports/linux/menu_tree.py > "$GLASS_MENU_REPLAY"
    test "$(grep -Fxc '    move("Weight")' ports/linux/menu_tree.py)" = 1
elif [[ ${3:-} == --hover ]]; then
    export GLASS_MENU_REPLAY="$(dirname "$probe")/hover.py"
    export GLASS_APPEARANCE=dark GLASS_MENU_TREE=right GLASS_SCALE=1
elif [[ $# != 2 ]]; then
    echo "usage: $0 /absolute/path/to/menu output-directory [--settled|--hover]" >&2
    exit 1
fi
unset DISPLAY XAUTHORITY WAYLAND_DISPLAY WAYLAND_SOCKET ZED_HEADLESS SWAYSOCK
unset AT_SPI_BUS_ADDRESS DBUS_SESSION_BUS_ADDRESS DBUS_STARTER_ADDRESS DBUS_STARTER_BUS_TYPE
export HOME="$runtime" XDG_RUNTIME_DIR="$runtime" XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=GNOME
export XDG_CACHE_HOME="$runtime/cache" XDG_CONFIG_HOME="$runtime/config" GSETTINGS_BACKEND=keyfile
export LP_NUM_THREADS=3 LC_ALL=C.UTF-8 GPUI_X11_SCALE_FACTOR=1
mkdir -p "$XDG_CONFIG_HOME/xdg-desktop-portal"
printf '[preferred]\ndefault=gtk\n' > "$XDG_CONFIG_HOME/xdg-desktop-portal/portals.conf"
export GLASS_CLEAR_TIMING=1 GLASS_TRACE_FIXTURE=1 RUST_LOG=info
if [[ ${3:-} == --hover ]]; then
    gsettings set org.gnome.desktop.interface color-scheme prefer-dark
    xvfb-run -a -s "-screen 0 1440x900x24 -nolisten tcp" dbus-run-session -- \
        scripts/ubuntu-software-vulkan /usr/bin/python3 -Bu "$probe" "$1" "$2/hover" clear
    exit 0
fi
failed=0
for mode in clear solid; do
    for scale in 1 2; do
        [[ $mode == solid && $scale == 2 ]] && continue
        export GLASS_MENU_TREE=right
        [[ $scale == 2 ]] && export GLASS_MENU_TREE=left
        export GLASS_SCALE=$scale GPUI_X11_SCALE_FACTOR=$scale
        for appearance in light dark; do
            export GLASS_APPEARANCE=$appearance
            gsettings set org.gnome.desktop.interface color-scheme "prefer-$appearance"
            echo "$mode $appearance $scale"
            xvfb-run -a -s "-screen 0 1440x900x24 -nolisten tcp" dbus-run-session -- \
                scripts/ubuntu-software-vulkan /usr/bin/python3 -Bu "$probe" "$1" "$2/$mode/$appearance/x11-$scale" "$mode" || failed=1
        done
    done
done
exit "$failed"
