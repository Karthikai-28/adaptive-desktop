#!/usr/bin/env python3
"""Merge or remove the link's hooks without replacing anyone else's configuration."""
import argparse
import copy
import json
import os
from pathlib import Path
import tempfile
import time

EVENTS = {'PermissionRequest': ('ask', '*'), 'PostToolUse': ('went-on', '*'),
          'UserPromptSubmit': ('went-on', None), 'Stop': ('done', None),
          'Notification': ('waiting', 'idle_prompt'), 'SessionStart': ('session start', None),
          'SessionEnd': ('session end', None)}
COMMANDS = {'adaptive-claude-hook ' + cmd for cmd, _ in EVENTS.values()}


def merge(settings, remove=False):
    result = copy.deepcopy(settings)
    hooks = result.setdefault('hooks', {})
    if not isinstance(hooks, dict):
        raise ValueError('hooks must be an object')
    for event, (command, matcher) in EVENTS.items():
        groups = []
        for original in hooks.get(event, []):
            group = copy.deepcopy(original)
            group['hooks'] = [h for h in group.get('hooks', []) if not
                              (h.get('type') == 'command' and h.get('command') in COMMANDS)]
            if group['hooks']:
                groups.append(group)
        if not remove:
            hook = {'type': 'command', 'command': 'adaptive-claude-hook ' + command}
            if event == 'PermissionRequest':
                hook['timeout'] = 130
            elif event not in ('SessionStart', 'SessionEnd'):
                hook['async'] = True
            group = {'hooks': [hook]}
            if matcher:
                group['matcher'] = matcher
            groups.append(group)
        if groups:
            hooks[event] = groups
        else:
            hooks.pop(event, None)
    if not hooks:
        result.pop('hooks', None)
    return result


def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--remove', action='store_true')
    parser.add_argument('--settings', type=Path, default=Path.home() / '.claude/settings.json')
    parser.add_argument('--bin-dir', type=Path, default=Path.home() / '.local/bin')
    args = parser.parse_args()
    if args.settings.is_symlink():
        raise SystemExit('Refusing to replace a settings symlink')
    old = args.settings.read_text() if args.settings.exists() else '{}'
    settings = json.loads(old)
    if not isinstance(settings, dict):
        raise SystemExit('Settings must be an object')
    updated = merge(settings, args.remove)
    target = args.bin_dir / 'adaptive-claude-hook'
    if not args.remove:
        atomic(target, (Path(__file__).resolve().parents[1] / 'terminal/claude_hook.py').read_text())
        target.chmod(0o700)
    if updated != settings:
        if args.settings.exists():
            atomic(args.settings.with_name(args.settings.name + f'.adaptive-backup-{time.time_ns()}'), old)
        atomic(args.settings, json.dumps(updated, indent=2) + '\n')
    if args.settings.exists():
        args.settings.chmod(0o600)
    if args.remove and target.exists() and not target.is_symlink():
        if target.read_text() == (Path(__file__).resolve().parents[1] / 'terminal/claude_hook.py').read_text():
            target.unlink()


if __name__ == '__main__':
    main()
