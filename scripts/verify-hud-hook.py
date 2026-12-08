#!/usr/bin/env python3
"""The terminal hook behind the HUD's check line (terminal/last-check.zsh), in a real zsh.

Which command lines count as a check, and that a check's exit code, time and
directory reach $XDG_RUNTIME_DIR/adaptive-last-check.json - including the first
command's code in a pipeline, and a hook that runs after the prompt's own.
Every run uses a throwaway runtime directory; the real one is never written.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "terminal" / "last-check.zsh"
failed = 0


def check(ok, message, detail=None):
    global failed
    if ok:
        print(f"OK   hud hook: {message}")
    else:
        failed += 1
        print(f"FAIL hud hook: {message}" + ("" if detail is None else f" ({detail!r})"))


def zsh(script, runtime):
    env = {"PATH": "/usr/bin:/bin", "HOME": runtime, "XDG_RUNTIME_DIR": runtime, "TERM": "dumb"}
    return subprocess.run(["zsh", "-f", "-i", "-c", f"source {HOOK}\n{script}"], env=env,
                          capture_output=True, text=True, timeout=30)


CHECKS = [
    "./scripts/verify-all.sh --quick", "scripts/verify-glance.py --pure", "python3 scripts/verify-shelf.py",
    "node scripts/verify-modes.js", "python3 -m pytest -k fast", "pytest", "py.test tests/",
    "colcon build --symlink-install", "colcon test", "npm test", "npm t", "npm run test:unit", "yarn test",
    "pnpm test", "cargo test", "go test ./...", "make test", "make check", "CI=1 pytest", "time ./verify-x.sh",
    "sudo -E colcon build", "./scripts/verify-all.sh | tail -3",
]
NOT_CHECKS = [
    "ls", "git status", "npm install", "npm run build", "colcon list", "cargo build", "make", "go build",
    "vim scripts/verify-all.sh", "cat verify-x.sh", "python3 app.py", "echo pytest", "grep pytest -r .",
    "cd scripts && ./verify-all.sh", "", "   ", "pytest() { return 5; }", "pytest () { true; }", "function pytest { true; }",
]


def main():
    if not shutil.which("zsh"):
        print("SKIP hud hook: zsh is not installed")
        return 0
    with tempfile.TemporaryDirectory() as runtime:
        lines = "\n".join(f"_adaptive_is_check {json.dumps(c)} && print -r -- yes || print -r -- no" for c in CHECKS + NOT_CHECKS)
        done = zsh(lines, runtime)
        answers = done.stdout.split()
        check(len(answers) == len(CHECKS + NOT_CHECKS), "every line answered", done.stderr[-300:])
        for command, answer in zip(CHECKS + NOT_CHECKS, answers):
            want = "yes" if command in CHECKS else "no"
            if answer != want:
                check(False, f"{command!r} is {'a check' if want == 'yes' else 'not a check'}", answer)
        check(True, f"{len(CHECKS)} kinds of check are recorded, {len(NOT_CHECKS)} other command lines are not")

        record = Path(runtime) / "adaptive-last-check.json"

        def run_one(command, status_script, first_status=None):
            record.unlink(missing_ok=True)
            script = f"""
_adaptive_check_preexec {json.dumps(command)}
{status_script}
_adaptive_check_precmd
sleep 0.1
"""
            zsh(script, runtime)
            for _ in range(50):
                if record.exists():
                    break
                time.sleep(0.1)
            return json.loads(record.read_text()) if record.exists() else None

        got = run_one("./scripts/verify-x.sh --quick", "sh -c 'exit 3'")
        check(got and got["code"] == 3 and got["command"] == "./scripts/verify-x.sh --quick" and got["cwd"]
              and abs(got["at"] - time.time()) < 30 and got["seconds"] >= 0, "a failed check is recorded with its code", got)
        got = run_one("pytest", "true")
        check(got and got["code"] == 0, "a passing check is recorded as 0", got)
        got = run_one("./scripts/verify-all.sh | tail -3", "sh -c 'exit 4' | true")
        check(got and got["code"] == 4, "in a pipeline the check's own code is kept, not the last command's", got)
        got = run_one("ls -la", "false")
        check(got is None, "any other command writes nothing")
        # The real thing: an interactive zsh calls preexec and precmd itself, with a
        # prompt hook of its own that runs a command (as starship does).
        record.unlink(missing_ok=True)
        lines = [f"source {HOOK}", "prompt_like() { true; }", "precmd_functions+=(prompt_like)",
                 "pytest() { return 5; }", "pytest -k fast", "sleep 0.3", "exit"]
        subprocess.run(["zsh", "-f", "-i", "-s"], input="\n".join(lines) + "\n", text=True, capture_output=True, timeout=30,
                       env={"PATH": "/usr/bin:/bin", "HOME": runtime, "XDG_RUNTIME_DIR": runtime, "TERM": "dumb"})
        for _ in range(50):
            if record.exists():
                break
            time.sleep(0.1)
        got = json.loads(record.read_text()) if record.exists() else None
        check(got and got["code"] == 5 and got["command"] == "pytest -k fast",
              "a real interactive zsh with a prompt hook of its own: the command's own code is recorded", got)
        done = zsh("print -l -- $precmd_functions", runtime)
        check(done.stdout.split()[:1] == ["_adaptive_check_precmd"], "the hook runs first among the prompt hooks", done.stdout)
        done = zsh("source " + str(HOOK) + "\nprint -l -- $precmd_functions", runtime)
        check(done.stdout.split().count("_adaptive_check_precmd") == 1, "sourcing it twice adds it once", done.stdout)
        check(not list(Path(runtime).glob("*.tmp")), "no half-written record is left behind")

        done = subprocess.run(["zsh", "-f", "-c", f"source {HOOK}; print -r -- ${{+functions[_adaptive_is_check]}}"],
                              env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": runtime}, capture_output=True, text=True)
        check(done.stdout.strip() == "0", "a script (not an interactive shell) loads nothing", done.stdout)
    if failed:
        print(f"{failed} hud hook check(s) failed")
        return 1
    print("HUD hook checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
