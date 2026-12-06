# Sourced by the macOS comparisons. The EXIT trap restores the initial setting.
if [ "$toggle" = yes ]; then
    control="$run/navigation"
    xcrun swiftc reference/interaction/KeyboardNavigation.swift -o "$control"
    pane='x-apple.systempreferences:com.apple.Keyboard-Settings.extension'
    was_open=$("$control" settings-running)
    initial=
    set_navigation() {
        for ((i=0; i<30; i++)); do
            "$control" "$1" && [ "$("$control" read)" = "$1" ] && return 0
            sleep .2
        done
        return 1
    }
    restore() {
        local status=$?
        trap - EXIT
        if [ -n "$initial" ] && [ "$("$control" read || true)" != "$initial" ]; then
            open "$pane" && set_navigation "$initial" || status=1
        fi
        if [ "$was_open" = no ]; then "$control" close-settings; fi
        exit "$status"
    }
    trap restore EXIT
    trap 'exit 1' HUP INT TERM
    open "$pane"
    for ((i=0; i<30; i++)); do initial=$("$control" read) && break; sleep .2; done
    if [ -z "$initial" ]; then echo "Keyboard Navigation switch unavailable" >&2; exit 1; fi
    set_navigation on
fi
