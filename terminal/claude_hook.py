#!/usr/bin/env python3
"""Forward Claude hook metadata to the owner's local link socket; fail silently."""
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time


class Unix(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(.5)
        self.sock.connect(str(Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'adaptive-link.sock'))
        self.sock.settimeout(self.timeout)


def main():
    connection = None
    try:
        action = sys.argv[1]
        data = json.loads(sys.stdin.buffer.read(1024 * 1024))
        if not isinstance(data, dict):
            return
        # Never forward the transcript path or file contents, even to the daemon.
        inputs = data.get('tool_input', {})
        inputs = {k: v for k, v in inputs.items() if k in ('command', 'file_path', 'path', 'notebook_path')} if isinstance(inputs, dict) else {}
        body = {k: data[k] for k in ('session_id', 'cwd', 'tool_name', 'permission_suggestions', 'last_assistant_message') if k in data}
        body.update(tool_input=inputs, at=time.time(), action=sys.argv[2] if action == 'session' else action, tmux='')
        if os.environ.get('TMUX'):
            result = subprocess.run(['tmux', 'display-message', '-p', '#{socket_path}\t#S'], capture_output=True, timeout=.3, check=False)
            parts = result.stdout.decode().strip().split('\t')
            if len(parts) == 2 and Path(parts[0]).name == 'adaptive-agents' and re.fullmatch(r'claude(?:-\d+)?', parts[1]):
                body['tmux'] = parts[1]
        connection = Unix('localhost', timeout=121 if action == 'ask' else .5)
        connection.request('POST', '/claude/ask' if action == 'ask' else '/claude/event', json.dumps(body), {'Content-Type': 'application/json'})
        response = connection.getresponse()
        answer = json.loads(response.read(256 * 1024))
        if action == 'ask' and response.status == 200 and answer.get('behavior') in ('allow', 'deny'):
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': answer}}))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, http.client.HTTPException, subprocess.SubprocessError):
        pass
    finally:
        if connection:
            connection.close()


if __name__ == '__main__':
    main()
