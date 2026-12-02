"""Bounded Claude hook sessions and single-use, device-bound permission requests."""
import asyncio
import base64
import secrets
import subprocess
import time
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec


def message(choice, nonce):
    return f"adaptive-link claude\n{choice}\n{nonce}".encode()


def valid_time(at):
    now = time.time()
    return type(at) in (int, float) and now - 300 <= at <= now + 300


def signed(cert, choice, nonce, signature):
    try:
        x509.load_pem_x509_certificate((cert.encode() if isinstance(cert, str) else cert)).public_key().verify(
            base64.b64decode(signature, validate=True), message(choice, nonce), ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, TypeError, AttributeError, InvalidSignature):
        return False


def idle_seconds():
    try:
        return int(subprocess.run(['xprintidle'], capture_output=True, timeout=.5, check=True).stdout) / 1000
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def decide(config, listening, tool, idle=None):
    return bool(config.get('claude') and config.get('allow_exec') and listening and tool != 'AskUserQuestion'
                and (not config.get('claude_away_only') or (idle is not None and idle >= 60)))


def summary(data):
    tool = str(data.get('tool_name', ''))[:100]
    inputs = data.get('tool_input') or {}
    if not isinstance(inputs, dict):
        inputs = {}
    text = inputs.get('command') if tool == 'Bash' else inputs.get('file_path', inputs.get('path', tool))
    return ' '.join(str(text or tool).split())[:200]


def needs_auth(data):
    tool = data.get('tool_name')
    if tool == 'Bash':
        return True
    if tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
        try:
            root = Path(data['cwd']).resolve()
            path = Path(data['tool_input'].get('file_path') or data['tool_input']['notebook_path'])
            return not (root / path).resolve().is_relative_to(root)
        except (KeyError, TypeError, ValueError, OSError):
            return True
    return False


def decision(choice, suggestions):
    if choice == 'deny':
        return {'behavior': 'deny', 'message': 'Denied from the phone'}
    result = {'behavior': 'allow'}
    if choice == 'session' and isinstance(suggestions, list):
        # Never turn a permission-mode change into a blanket approval.
        updates = [dict(s, destination='session') for s in suggestions if isinstance(s, dict)
                   and s.get('type') == 'addRules' and s.get('behavior') == 'allow'
                   and isinstance(s.get('rules'), list) and s['rules']
                   and all(isinstance(r, dict) and isinstance(r.get('toolName'), str) for r in s['rules'])]
        if updates:
            result['updatedPermissions'] = updates
    return result


class Bridge:
    def __init__(self, events, config, phones, timeout=120):
        self.events, self.config, self.phones = events, config, phones
        self.timeout = timeout
        self.sessions = {}
        self.ended = {}  # retain ordering after removing an ended session from the UI
        self.pending = {}
        self.listeners = {}  # event queue -> paired fingerprint

    def eligible(self, fingerprint):
        if not self.config.get("enabled", True):
            return None
        phone = next((p for p in self.phones() if p['fingerprint'] == fingerprint), None)
        return phone if phone and all(self.config.get(k) and k not in phone.get('deny', [])
                                     for k in ('claude', 'allow_exec')) else None

    def delivered(self, event, fingerprint):
        pending = self.pending.get(event.get('ask'))
        if pending and event.get('kind') == 'claude-ask' and self.eligible(fingerprint):
            pending['recipients'].add(fingerprint)

    def snapshot(self):
        now = time.time()
        self.sessions = {k: v for k, v in self.sessions.items() if now - v['at'] < 86400}
        return list(self.sessions.values())

    def event(self, data):
        ident = str(data.get('session_id', ''))[:160]
        if not ident:
            return
        at = data.get('at', time.time())
        if not valid_time(at):
            return
        self.ended = {k: v for k, v in self.ended.items() if v >= time.time() - 300}
        if at <= self.ended.get(ident, float('-inf')):
            return
        previous = self.sessions.get(ident)
        if previous and at < previous['at']:
            return
        action = data.get('action', '')
        if action in ('went-on', 'done', 'end', 'start'):
            self.withdraw(ident, at)
        if action == 'end':
            self.sessions.pop(ident, None)
            self.ended[ident] = at
            if len(self.ended) > 1000:
                self.ended.pop(min(self.ended, key=self.ended.get))
        else:
            state = {'done': 'finished', 'waiting': 'waiting'}.get(action, 'working')
            item = {'session_id': ident, 'project': Path(str(data.get('cwd') or '.')).name[:100],
                    'tmux': str(data.get('tmux', ''))[:100], 'state': state, 'at': at}
            self.sessions[ident] = item
            if len(self.sessions) > 200:
                self.sessions.pop(min(self.sessions, key=lambda k: self.sessions[k]['at']))
            if action in ('done', 'waiting'):
                preview = str(data.get('last_assistant_message', '')).split('\n')[0][:200] if self.config.get('claude_preview') else ''
                self.events.add('claude-' + action, item['project'], preview, data=item)
        self.events.add('claude-sessions', '', keep=False)
        return self.sessions.get(ident)

    def withdraw(self, session, at=float('inf')):
        for pending in list(self.pending.values()):
            if pending['session'] == session and pending['at'] <= at and not pending['future'].done():
                pending['future'].set_result({})

    def revoke(self):
        active = {f for f in self.listeners.values() if self.eligible(f)}
        for pending in self.pending.values():
            if not pending['future'].done() and (not active or (pending['recipients'] and not active.intersection(pending['recipients']))):
                pending['future'].set_result({})

    def close(self):
        for pending in self.pending.values():
            if not pending['future'].done():
                pending['future'].set_result({})

    async def ask(self, data):
        idle = await asyncio.to_thread(idle_seconds) if self.config.get('claude_away_only') else None
        listening = any(self.eligible(f) for f in self.listeners.values())
        if not decide(self.config, listening, data.get('tool_name'), idle) or len(self.pending) >= 100:
            return {}
        session = str(data.get('session_id', ''))[:160]
        if not session:
            return {}
        at = data.get('at', time.time())
        if not valid_time(at):
            return {}
        previous = self.sessions.get(session)
        if previous and at < previous['at']:
            return {}
        item = self.event(dict(data, action='ask', at=at))
        if item is None:
            return {}
        item['state'] = 'waiting'
        ident, nonce = secrets.token_hex(16), secrets.token_hex(24)
        future = asyncio.get_running_loop().create_future()
        self.pending[ident] = {'future': future, 'session': session, 'at': at,
                               'nonce': nonce, 'deadline': time.monotonic() + self.timeout,
                               'recipients': set(), 'suggestions': data.get('permission_suggestions')}
        payload = {'ask': ident, 'nonce': nonce, 'session_id': session,
                   'tmux': str(data.get('tmux', ''))[:100], 'tool': str(data.get('tool_name', ''))[:100],
                   'auth': bool(self.config.get('claude_auth_all') or needs_auth(data)),
                   'expires': time.time() + self.timeout}
        self.events.add('claude-ask', Path(str(data.get('cwd') or '.')).name[:100], summary(data), keep=False, data=payload)
        try:
            return await asyncio.wait_for(future, self.timeout)
        except asyncio.TimeoutError:
            return {}
        finally:
            self.pending.pop(ident, None)
            self.events.add('claude-withdraw', '', keep=False, data={'ask': ident})

    def answer(self, data, phone):
        pending = self.pending.get(str(data.get('ask', '')))
        choice = data.get('choice')
        fingerprint = phone['fingerprint']
        if not pending or pending['future'].done() or time.monotonic() >= pending['deadline'] or choice not in ('allow', 'session', 'deny'):
            return False
        current = self.eligible(fingerprint)
        if not current or fingerprint not in pending['recipients']:
            return False
        if choice != 'deny' and not signed(current['cert_pem'], choice, pending['nonce'], data.get('signature', '')):
            return False
        pending['future'].set_result(decision(choice, pending['suggestions']))
        return True
