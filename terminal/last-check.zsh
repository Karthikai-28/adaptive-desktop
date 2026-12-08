# Adaptive Desktop: the last check you ran, for the shell's HUD (hud.js).
#
# After a check - verify-*, pytest, colcon build/test, npm/yarn/pnpm test,
# cargo/go test, make test/check - its command, exit code, time and duration go
# to $XDG_RUNTIME_DIR/adaptive-last-check.json. Nothing else is recorded: every
# other command is matched in zsh and left alone, and python3 runs only after a
# check, to write the record. Installed by scripts/install-terminal.py.

[[ -n ${ZSH_VERSION-} && -o interactive ]] || return 0
[[ -n ${XDG_RUNTIME_DIR-} && -d $XDG_RUNTIME_DIR ]] || return 0

zmodload zsh/datetime 2>/dev/null
autoload -Uz add-zsh-hook

# Is this command line a check? Its first command is, after env assignments
# and time/sudo/nice/command/env/nohup; python/node/sh wrappers look at the script.
_adaptive_is_check() {
    local -a w
    w=(${(z)1})
    local wrapped=0
    while (( $#w )); do
        if [[ $w[1] =~ '^[A-Za-z_][A-Za-z0-9_]*=' || $w[1] == (time|sudo|nice|command|env|nohup) ]]; then
            [[ $w[1] == *=* ]] || wrapped=1
        elif (( wrapped )) && [[ $w[1] == -* ]]; then
            :   # a wrapper's own option (sudo -E, nice -n 5 is rare enough to miss)
        else
            break
        fi
        shift w
    done
    (( $#w )) || return 1
    # Defining a function called pytest is not running it.
    [[ $w[1] == *'()'* || ${w[2]-} == '('* || $w[1] == function ]] && return 1
    local first=${w[1]:t}
    if [[ $first == (python|python3|node|bash|sh|zsh) ]]; then
        [[ ${w[2]-} == -m && ${w[3]-} == pytest ]] && return 0
        first=${${w[2]-}:t}
    fi
    case $first in
        verify-*|pytest|py.test) return 0 ;;
        colcon) [[ ${w[2]-} == (build|test) ]] && return 0 ;;
        npm|yarn|pnpm) [[ ${w[2]-} == (test|t) || ( ${w[2]-} == run && ${w[3]-} == test* ) ]] && return 0 ;;
        cargo|go) [[ ${w[2]-} == test ]] && return 0 ;;
        make) [[ ${w[2]-} == (test|check) ]] && return 0 ;;
    esac
    return 1
}

typeset -g _adaptive_check_cmd=''
typeset -gF _adaptive_check_start=0

_adaptive_check_preexec() {
    _adaptive_check_cmd=''
    if _adaptive_is_check "$1"; then
        _adaptive_check_cmd=$1
        _adaptive_check_start=$EPOCHREALTIME
    fi
}

_adaptive_check_precmd() {
    # The exit code of the check itself: the first command of a pipeline.
    local code=$? first=${pipestatus[1]-}
    [[ -n $_adaptive_check_cmd ]] || return 0
    local cmd=$_adaptive_check_cmd
    _adaptive_check_cmd=''
    [[ $cmd == *'|'* && -n $first ]] && code=$first
    local took=$(( EPOCHREALTIME - _adaptive_check_start ))
    python3 -c '
import json, os, sys, time
path = os.path.join(os.environ["XDG_RUNTIME_DIR"], "adaptive-last-check.json")
record = {"command": sys.argv[1][:400], "code": int(sys.argv[2]), "at": time.time(),
          "seconds": round(float(sys.argv[3]), 1), "cwd": sys.argv[4]}
tmp = path + ".tmp"
with open(tmp, "w") as f:
    json.dump(record, f)
os.replace(tmp, path)
' "$cmd" "$code" "$took" "$PWD" 2>/dev/null &!
}

add-zsh-hook preexec _adaptive_check_preexec
# First of the precmd hooks: $? and $pipestatus are the command's only until
# another hook (the prompt) runs a command of its own.
precmd_functions=(_adaptive_check_precmd ${precmd_functions:#_adaptive_check_precmd})
