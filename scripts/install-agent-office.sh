#!/usr/bin/env bash
# Install and start Agent Office: a pixel office where Gemini agents (through agy, on the owner's
# Google AI Pro plan) do the work and Claude manages them. One command on a fresh machine:
#
#   scripts/install-agent-office.sh              install whatever is missing, start it, print the URL
#   scripts/install-agent-office.sh --autostart  also start it at every login
#   scripts/install-agent-office.sh --open       open it in the browser when done
#   scripts/install-agent-office.sh --status     say what is missing; change nothing
#
# It installs: bubblewrap (apt, asks for sudo), the Python packages (into .local/office-pydeps),
# the agy and claude command-line tools (their official installers), the `office` command, and the
# adaptive-agent-office user service. The two sign-ins it cannot do for you - Google for agy and
# Anthropic for claude - it checks and tells you how to do. Local models (Ollama, the fallback while
# Gemini is out of quota) are optional: it only reports whether Ollama runs and the model is pulled.
#
# What the office produces lives in ~/.local/share/adaptive-desktop/agent-office, outside the repo.
# Undo with ./uninstall.sh (your office data stays). See docs/AGENT_OFFICE.md.
set -Eeuo pipefail

. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
REPO="$ADAPTIVE_REPO"
APP="$REPO/services/agent-office"
PYDEPS="$REPO/.local/office-pydeps"
UNIT="adaptive-agent-office.service"
UNIT_DIR="$HOME/.config/systemd/user"
BIN="$HOME/.local/bin"
PORT="$(python3 -c "import json;print(json.load(open('$APP/config.json'))['port'])")"
MODEL="$(python3 -c "import json;c=json.load(open('$APP/config.json'));print(next((p['model'] for p in c.get('providers',{}).values() if p['engine']=='agy'),c.get('gemini_model','')))")"
# local providers (engine ollama), one "model url" per line - optional: the office runs without them
LOCAL="$(python3 -c "import json;c=json.load(open('$APP/config.json'));[print(p['model'],p.get('url','http://127.0.0.1:11434')) for p in c.get('providers',{}).values() if p['engine']=='ollama']")"
PY_MODULES="fastapi uvicorn websockets pydantic edge_tts yaml"
PY_PACKAGES="fastapi>=0.110 uvicorn>=0.29 websockets>=12 pydantic>=2 edge-tts>=6.1 pyyaml>=5.4"

MODE=install; AUTOSTART=0; OPEN=0
for arg in "$@"; do
    case "$arg" in
        --status) MODE=status ;;
        --autostart) AUTOSTART=1 ;;
        --open) OPEN=1 ;;
        -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
    esac
done
export PATH="$BIN:$HOME/bin:$PATH"

ok() { printf '  ok       %s\n' "$*"; }
need() { printf '  needed   %s\n' "$*"; MISSING=$((MISSING + 1)); }
opt() { printf '  optional %s\n' "$*"; }
MISSING=0

# The dock and app-grid button: office-window starts the service when needed and opens the page in its own
# window. Pinned to the dock once (left alone if the owner unpins it later: the mark file says it was done).
install_launcher() {
    local apps="$HOME/.local/share/applications" icons="$HOME/.local/share/icons/hicolor/scalable/apps"
    local mark="$HOME/.local/share/adaptive-desktop/agent-office-pinned"
    mkdir -p "$apps" "$icons" "$(dirname "$mark")"
    adaptive_render "$APP/com.karthi.AgentOffice.desktop" "$apps/com.karthi.AgentOffice.desktop"
    cp "$APP/static/icon.svg" "$icons/com.karthi.AgentOffice.svg"
    gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
    update-desktop-database -q "$apps" 2>/dev/null || true
    if [ ! -e "$mark" ] && command -v gsettings >/dev/null; then
        python3 - <<'PY' && touch "$mark"
import ast, subprocess
apps = ast.literal_eval(subprocess.run(["gsettings", "get", "org.gnome.shell", "favorite-apps"],
                                       capture_output=True, text=True, check=True).stdout.strip() or "[]")
if "com.karthi.AgentOffice.desktop" not in apps:
    subprocess.run(["gsettings", "set", "org.gnome.shell", "favorite-apps",
                    repr([*apps, "com.karthi.AgentOffice.desktop"])], check=True)
PY
    fi
}
have_py() { PYTHONPATH="$PYDEPS" python3 -c "import ${PY_MODULES// /, }" 2>/dev/null; }
agy_signed_in() { agy models 2>/dev/null | grep -q '^gemini-'; }
claude_signed_in() { claude auth status --json 2>/dev/null | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("loggedIn") else 1)' 2>/dev/null; }
server_up() { curl -fsS -o /dev/null "http://127.0.0.1:$PORT/api/state" 2>/dev/null; }
# The agents' sandbox works: bwrap can make its user namespace. Ubuntu 24.04 on
# refuses that to any program an AppArmor profile does not allow it to.
sandbox_ok() { bwrap --ro-bind / / --unshare-user true 2>/dev/null; }
BWRAP_PROFILE=/etc/apparmor.d/adaptive-bwrap

check() {
    MISSING=0
    command -v bwrap >/dev/null && ok "bubblewrap (agent sandbox)" || need "bubblewrap: sudo apt install bubblewrap"
    if command -v bwrap >/dev/null; then
        sandbox_ok && ok "the sandbox can start" ||
            need "the sandbox cannot start (AppArmor): scripts/install-agent-office.sh adds $BWRAP_PROFILE"
    fi
    have_py && ok "Python packages" || need "Python packages ($PY_PACKAGES)"
    [ -e "$HOME/.local/share/applications/com.karthi.AgentOffice.desktop" ] && ok "launcher (app grid and dock)" || need "launcher: scripts/install-agent-office.sh"
    command -v agy >/dev/null && ok "agy $(agy --version 2>/dev/null)" || need "agy (Antigravity CLI)"
    if command -v agy >/dev/null; then
        if agy_signed_in; then
            agy models 2>/dev/null | grep -q "^$MODEL\b" && ok "agy signed in, $MODEL available" ||
                need "$MODEL is not offered to this account (agy models lists what is; set the gemini provider's model in $APP/config.json)"
        else need "agy sign-in: run 'agy' once and sign in with the Google account that has AI Pro"; fi
    fi
    command -v claude >/dev/null && ok "claude $(claude --version 2>/dev/null | cut -d' ' -f1)" || need "claude (Claude Code CLI)"
    if command -v claude >/dev/null; then
        claude_signed_in && ok "claude signed in" || need "claude sign-in: run 'claude' once and log in"
    fi
    command -v edge-tts >/dev/null || PYTHONPATH="$PYDEPS" python3 -c "import edge_tts" 2>/dev/null &&
        ok "voices (edge-tts)" || need "edge-tts (agent voices)"
    while read -r lm lurl; do
        [ -n "$lm" ] || continue
        if ! curl -fsS -o /dev/null --max-time 3 "$lurl/api/version" 2>/dev/null; then
            opt "local model $lm: Ollama is not running at $lurl (install: curl -fsSL https://ollama.com/install.sh | sh)"
        elif curl -fsS --max-time 3 "$lurl/api/tags" | python3 -c "import json,sys; n={m['name'] for m in json.load(sys.stdin)['models']}; sys.exit(0 if '$lm' in n or '$lm:latest' in n else 1)" 2>/dev/null; then
            ok "local model $lm (Ollama)"
        else opt "local model $lm is not pulled: ollama pull $lm"; fi
    done <<< "$LOCAL"
    [ -x "$BIN/office" ] && ok "office command" || need "office command in $BIN"
    [ -f "$UNIT_DIR/$UNIT" ] && ok "user service installed" || need "user service $UNIT"
    server_up && ok "running at http://127.0.0.1:$PORT" || need "the office is not running"
}

if [ "$MODE" = status ]; then
    check
    [ "$MISSING" = 0 ] && echo "Agent Office is installed and running." || echo "$MISSING thing(s) missing: scripts/install-agent-office.sh"
    exit 0
fi

echo "== system packages"
if ! command -v bwrap >/dev/null || ! command -v curl >/dev/null || ! python3 -m pip --version >/dev/null 2>&1; then
    pkgs=(); command -v bwrap >/dev/null || pkgs+=(bubblewrap); command -v curl >/dev/null || pkgs+=(curl)
    python3 -m pip --version >/dev/null 2>&1 || command -v uv >/dev/null || pkgs+=(python3-pip)
    if [ "${#pkgs[@]}" != 0 ]; then
        echo "   installing ${pkgs[*]} (sudo)"
        sudo apt-get install -y "${pkgs[@]}"
    fi
fi
# Ubuntu 24.04 on: allow bwrap, and nothing else, to make the user namespace
# the agents' sandbox is built in (the same kind of profile Ubuntu gives its
# own sandboxing tools).
if ! sandbox_ok && [ "$(sysctl -n kernel.apparmor_restrict_unprivileged_userns 2>/dev/null)" = 1 ]; then
    echo "   allowing bwrap its user namespace: $BWRAP_PROFILE (sudo)"
    printf '%s\n' 'abi <abi/4.0>,' 'include <tunables/global>' '' \
        'profile adaptive-bwrap /usr/bin/bwrap flags=(unconfined) {' '  userns,' \
        '  include if exists <local/adaptive-bwrap>' '}' | sudo tee "$BWRAP_PROFILE" >/dev/null
    sudo apparmor_parser -r "$BWRAP_PROFILE"
    sandbox_ok || echo "   ! the sandbox still cannot start; see docs/AGENT_OFFICE.md" >&2
fi
echo "   ok"

echo "== Python packages"
if ! have_py; then
    mkdir -p "$PYDEPS"
    if python3 -m pip --version >/dev/null 2>&1; then
        # shellcheck disable=SC2086 # one word per package
        python3 -m pip install --quiet --upgrade --target "$PYDEPS" $PY_PACKAGES
    else
        # shellcheck disable=SC2086
        uv pip install --quiet --python python3 --target "$PYDEPS" $PY_PACKAGES
    fi
fi
have_py || { echo "   could not import: $PY_MODULES (PYTHONPATH=$PYDEPS)" >&2; exit 1; }
echo "   ok ($PYDEPS)"

echo "== agy (Antigravity CLI, the Gemini agents)"
if ! command -v agy >/dev/null; then
    curl -fsSL https://antigravity.google/cli/install.sh | bash
    hash -r
fi
command -v agy >/dev/null || { echo "   agy did not install; see https://antigravity.google" >&2; exit 1; }
echo "   ok ($(command -v agy))"

echo "== claude (Claude Code, the manager)"
if ! command -v claude >/dev/null; then
    curl -fsSL https://claude.ai/install.sh | bash
    hash -r
fi
command -v claude >/dev/null || { echo "   claude did not install; see https://docs.claude.com/claude-code" >&2; exit 1; }
echo "   ok ($(command -v claude))"

echo "== office command"
mkdir -p "$BIN"
ln -sfn "$APP/bin/office" "$BIN/office"
echo "   ok ($BIN/office)"

echo "== launcher (app grid and dock)"
install_launcher
echo "   ok (Agent Office in the app grid, pinned in the dock)"

echo "== user service"
mkdir -p "$UNIT_DIR"
# the unit is a template: this checkout's path goes in as it is installed
adaptive_render "$REPO/services/$UNIT" "$UNIT_DIR/$UNIT"
systemctl --user daemon-reload
if [ "$AUTOSTART" = 1 ]; then systemctl --user enable "$UNIT" >/dev/null 2>&1; echo "   starts at login"; fi
systemctl --user restart "$UNIT"
for _ in $(seq 1 30); do server_up && break; sleep 0.5; done
server_up || { echo "   the service did not come up:" >&2; journalctl --user -u "$UNIT" -n 30 --no-pager >&2; exit 1; }
echo "   running at http://127.0.0.1:$PORT"

echo
echo "== check"
check
echo
if [ "$MISSING" = 0 ]; then
    echo "Agent Office is ready: http://127.0.0.1:$PORT  (Chrome for voice input)"
else
    echo "Installed. $MISSING thing(s) above still need you - usually the two sign-ins:"
    echo "  agy      run 'agy', sign in with the Google account that has AI Pro, then quit it"
    echo "  claude   run 'claude' and log in"
    echo "Then: scripts/install-agent-office.sh --status"
fi
[ "$OPEN" = 1 ] && { xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1 || true; }
exit 0
