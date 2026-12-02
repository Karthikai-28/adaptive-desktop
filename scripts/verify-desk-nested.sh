#!/usr/bin/env bash
# Sourced only inside verify-shell-nested.sh's isolated desktop.
focus_call() {
    gdbus call --session --dest org.gnome.Shell --object-path /org/adaptive/Shell \
        --method org.adaptive.Shell.FocusTimer "$1" "${2:-1500}" |
        python3 -c 'import ast,json,sys; print(json.loads(ast.literal_eval(sys.stdin.read())[0]).get(sys.argv[1], ""))' "$3"
}
[ "$(focus_call start 60 status)" = RUNNING ]; check $? "desk: focus starts through the exported D-Bus method"
[ "$(focus_call read 1500 totalSeconds)" = 60 ]; check $? "desk: focus reads the shell timer"
[ "$(focus_call start 0 error)" = 'Invalid timer action' ]; check $? "desk: invalid focus duration is refused"
[ "$(focus_call read 1500 totalSeconds)" = 60 ]; check $? "desk: invalid action leaves the timer intact"
[ "$(focus_call stop 1500 status)" = IDLE ]; check $? "desk: focus stops through D-Bus"
