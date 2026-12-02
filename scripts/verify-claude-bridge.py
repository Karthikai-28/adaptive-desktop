#!/usr/bin/env python3
"""Exercise real signatures and concurrent hook lifecycle without real agents or phones."""
import asyncio
import base64
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/adaptive-link'))
import pydeps
import alerts
import claude_bridge as C
import desk
import identity
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import ec


def load_installer():
    spec = importlib.util.spec_from_file_location('hooks_install', ROOT / 'scripts/install-claude-hooks.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def checks():
    config = {'claude': True, 'allow_exec': True}
    assert C.decide(config, True, 'Bash')
    for changed, heard, tool, idle in [({'claude': False}, True, 'Bash', None), ({}, False, 'Bash', None),
            ({}, True, 'AskUserQuestion', None), ({'claude_away_only': True}, True, 'Bash', 59),
            ({'claude_away_only': True}, True, 'Bash', None), ({'allow_exec': False}, True, 'Bash', None)]:
        assert not C.decide(dict(config, **changed), heard, tool, idle)
    assert C.decide(dict(config, claude_away_only=True), True, 'Bash', 60)
    assert C.needs_auth({'tool_name': 'Bash'})
    assert not C.needs_auth({'tool_name': 'Write', 'cwd': '/tmp/project', 'tool_input': {'file_path': 'a'}})
    assert C.needs_auth({'tool_name': 'Edit', 'cwd': '/tmp/project', 'tool_input': {'file_path': '../a'}})
    phones, keys = [], []
    for name in ('one', 'two', 'not-delivered'):
        key, cert = identity.make_certificate(name)
        pem, _, fingerprint = identity.check_phone_certificate(cert)
        phones.append({'fingerprint': fingerprint, 'cert_pem': pem, 'deny': []})
        keys.append(serialization.load_pem_private_key(key, password=None))
    events = alerts.Events()
    bridge = C.Bridge(events, config, lambda: phones, timeout=.05)
    queue = events.listen({'claude-ask', 'claude-withdraw'})
    bridge.listeners[queue] = phones[0]['fingerprint']
    data = {'session_id': 's', 'cwd': '/tmp/project', 'tmux': 'claude', 'tool_name': 'Bash',
            'tool_input': {'command': 'echo hello'}, 'permission_suggestions': [{'type': 'addRules',
                'rules': [{'toolName': 'Bash', 'ruleContent': 'echo hello'}], 'behavior': 'allow', 'destination': 'localSettings'}]}
    async def start():
        task = asyncio.create_task(bridge.ask(dict(data, at=time.time())))
        while True:
            item = await queue.get()
            if item['kind'] == 'claude-ask':
                break
        bridge.delivered(item, phones[0]['fingerprint'])
        bridge.delivered(item, phones[1]['fingerprint'])
        return task, item
    def answer(item, choice, index=0):
        signature = base64.b64encode(keys[index].sign(C.message(choice, item['nonce']), ec.ECDSA(hashes.SHA256()))).decode()
        return {'ask': item['ask'], 'choice': choice, 'signature': signature}
    for choice in ('allow', 'session', 'deny'):
        task, item = await start()
        assert not bridge.answer(answer(item, choice, 2), phones[2])
        assert not bridge.answer(dict(answer(item, 'allow'), signature='forged'), phones[0])
        assert bridge.answer(answer(item, choice), phones[0])
        assert not bridge.answer(answer(item, choice, 1), phones[1])
        result = await task
        assert result['behavior'] == ('deny' if choice == 'deny' else 'allow')
        assert (result.get('updatedPermissions', [{}])[0].get('destination') == 'session') == (choice == 'session')
        assert not bridge.answer(answer(item, choice), phones[0])
    first, first_item = await start()
    second, second_item = await start()
    assert not first.done()
    assert bridge.answer(answer(second_item, 'deny'), phones[0])
    assert bridge.answer(answer(first_item, 'allow'), phones[0])
    assert (await first)['behavior'] == 'allow' and (await second)['behavior'] == 'deny'
    task, item = await start()
    assert not bridge.answer(dict(answer(item, 'allow'), choice='session'), phones[0])
    bridge.withdraw('s', time.time() - 10)
    assert not task.done()
    bridge.event(dict(data, action='went-on', at=time.time()))
    assert await task == {}
    task, item = await start()
    phones[0]['deny'] = ['claude']
    assert not bridge.answer(answer(item, 'allow'), phones[0])
    phones[0]['deny'] = []
    assert await task == {}
    assert not bridge.pending
    task, item = await start()
    bridge.pending[item['ask']]['deadline'] = time.monotonic() - 1
    assert not bridge.answer(answer(item, 'allow'), phones[0])
    bridge.close()
    assert await task == {}
    assert not any(e['kind'] == 'claude-ask' for e in events.since(0))
    assert C.decision('session', [{'type': 'setMode', 'mode': 'bypassPermissions'}]) == {'behavior': 'allow'}
    print('PASS bridge: gates, signatures, recipient binding, replay, first answer, withdrawal, expiry, safe session rules')


async def session_route_checks():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    import mobile_session
    desktop = mobile_session.MobileDesktop.__new__(mobile_session.MobileDesktop)
    allowed = {'allow_input', 'allow_exec', 'claude'}
    def permit(name='allow_input'):
        if name not in allowed:
            raise PermissionError(name)
    desktop.permit = permit
    desktop.owner = lambda request: 'owner'
    session = SimpleNamespace(lock=asyncio.Lock())
    desktop.session = lambda ident, owner: session
    desktop.link = SimpleNamespace(claude=SimpleNamespace(snapshot=lambda: [{'tmux': 'claude-2'}]))
    desktop.launch = AsyncMock(return_value={'ok': True})
    request = SimpleNamespace(json=AsyncMock(return_value={'session': 'phone', 'app_id': 'claude-session:claude-2'}))
    reply = await desktop.change_app(request)
    assert reply['app_id'] == 'adaptive-agent-claude.desktop'
    desktop.launch.assert_awaited_once_with(session, 'adaptive-agent-claude.desktop', new=True, agent_session='claude-2')
    request.json.return_value['app_id'] = 'claude-session:claude-99'
    try:
        await desktop.change_app(request)
        assert False
    except ValueError:
        pass
    allowed.remove('allow_exec')
    try:
        await desktop.change_app(request)
        assert False
    except PermissionError:
        pass
    assert desktop.launch.await_count == 1
    print('PASS session route: canonical app ID, exact live target, no missing-session launch, command gate')


async def lifecycle_checks():
    from unittest.mock import patch
    config = {'claude': True, 'allow_exec': True}
    phone = {'fingerprint': 'phone', 'deny': []}
    events = alerts.Events()
    bridge = C.Bridge(events, config, lambda: [phone], timeout=.01)
    queue = events.listen({'claude-ask'})
    bridge.listeners[queue] = 'phone'
    data = {'session_id': 'ended', 'tool_name': 'Read', 'cwd': '/tmp/project'}
    now = time.time()
    bridge.event(dict(data, action='end', at=now))
    bridge.event(dict(data, action='waiting', at=now - 1))
    assert not bridge.snapshot(), 'late hook resurrected an ended session'
    assert await bridge.ask(dict(data, at=now - 1)) == {}
    assert await bridge.ask(dict(data, at=now)) == {}
    assert queue.empty(), 'late permission request was sent after session end'
    bridge.event(dict(data, action='start', at=now + 1))
    assert len(bridge.snapshot()) == 1, 'a newer session start must still work'
    for invalid in (float('nan'), float('inf'), -float('inf'), True, 10 ** 1000):
        bad = dict(data, session_id='bad', at=invalid)
        bridge.event(bad)
        assert await bridge.ask(bad) == {}
        assert 'bad' not in bridge.sessions and queue.empty()
    config['claude_away_only'] = True
    async def disconnect(*args):
        bridge.listeners.clear()
        return 120
    with patch.object(C.asyncio, 'to_thread', side_effect=disconnect):
        assert await bridge.ask(dict(data, session_id='away', at=time.time())) == {}
    assert queue.empty(), 'request was emitted after the last phone disconnected'
    config['claude_away_only'] = False
    bridge.listeners[queue] = 'phone'
    for i in range(200):
        bridge.event(dict(data, session_id=str(i), at=now + 2))
    assert await bridge.ask(dict(data, session_id='older', at=now)) == {}
    assert not bridge.pending and queue.empty()
    print('PASS lifecycle: ended sessions, invalid timestamps, disconnect during idle check, full session cache')


async def http_checks():
    from aiohttp import web, ClientSession, UnixConnector
    from aiohttp.test_utils import TestClient, TestServer
    from unittest.mock import Mock, patch
    import server
    key, cert = identity.make_certificate('phone')
    pem, _, fingerprint = identity.check_phone_certificate(cert)
    phone = {'fingerprint': fingerprint, 'cert_pem': pem.decode(), 'deny': []}
    key = serialization.load_pem_private_key(key, password=None)
    with tempfile.TemporaryDirectory() as folder:
        link = server.Link.__new__(server.Link)
        link.link_dir = Path(folder)
        link.config = {'enabled': True, 'claude': True, 'allow_exec': True}
        link.phones = [phone]
        link.events = alerts.Events()
        link.claude = C.Bridge(link.events, link.config, lambda: link.phones, timeout=2)
        link._sockets = set()
        link.audit = Mock()
        @web.middleware
        async def paired(request, handler):
            request['phone'], request['peer'] = phone, 'test-phone'
            token = server.CALLER.set(phone)
            try:
                return await handler(request)
            finally:
                server.CALLER.reset(token)
        app = web.Application(middlewares=[paired])
        app.router.add_get('/v1/events', link.h_events)
        app.router.add_get('/v1/claude/sessions', link.h_claude_sessions)
        app.router.add_post('/v1/claude/answer', link.h_claude_answer)
        app.router.add_post('/v1/desk', link.h_desk)
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': folder, 'TMUX': ''}):
            await link._start_control()
            try:
                async with TestClient(TestServer(app)) as client:
                    ws = await client.ws_connect('/v1/events?kinds=claude-ask,claude-withdraw')
                    def hook():
                        return subprocess.run([sys.executable, str(ROOT / 'terminal/claude_hook.py'), 'ask'],
                            input=json.dumps({'session_id': 'real-hook', 'cwd': '/tmp/project', 'tool_name': 'Bash',
                                              'tool_input': {'command': 'echo hello'}}), text=True, capture_output=True)
                    task = asyncio.create_task(asyncio.to_thread(hook))
                    event = await ws.receive_json(timeout=3)
                    signature = base64.b64encode(key.sign(C.message('allow', event['nonce']), ec.ECDSA(hashes.SHA256()))).decode()
                    response = await client.post('/v1/claude/answer', json={'ask': event['ask'], 'choice': 'allow', 'signature': signature})
                    assert (await response.json())['ok']
                    result = await task
                    assert result.returncode == 0 and json.loads(result.stdout)['hookSpecificOutput'] == {
                        'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'allow'}}
                    assert (await ws.receive_json(timeout=3))['kind'] == 'claude-withdraw'
                    assert (await (await client.get('/v1/claude/sessions')).json())['sessions'][0]['project'] == 'project'
                    phone['deny'] = ['claude']
                    assert (await client.get('/v1/claude/sessions')).status == 403
                    phone['deny'] = []
                    with patch.object(server.desktop, 'locked', return_value=False):
                        response = await client.post('/v1/desk', json={'tiles': ['claude']})
                        assert response.status == 200 and (await response.json())['tiles'] == ['claude']
                    link.config['allow_exec'] = False
                    assert (await client.post('/v1/desk', json={'tiles': []})).status == 403
                    await ws.close()
            finally:
                link.claude.close()
                await link._control_runner.cleanup()
    print('PASS HTTP: actual hook over Unix socket, streamed card, signed answer, withdrawal, per-phone guards, desk writes')


def main():
    asyncio.run(checks())
    asyncio.run(lifecycle_checks())
    asyncio.run(session_route_checks())
    if "--http" in sys.argv:
        asyncio.run(http_checks())
    installer = load_installer()
    original = {'permissions': {'allow': ['Read']}, 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'keep-me'}]}]}}
    updated = installer.merge(original)
    assert installer.merge(updated) == updated
    assert installer.merge(updated, True) == original
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        settings, bins = root / 'settings.json', root / 'bin'
        settings.write_text(json.dumps(original))
        cmd = [sys.executable, str(ROOT / 'scripts/install-claude-hooks.py'), '--settings', str(settings), '--bin-dir', str(bins)]
        subprocess.run(cmd, check=True)
        assert settings.stat().st_mode & 0o777 == 0o600
        before = settings.read_bytes()
        subprocess.run(cmd, check=True)
        assert settings.read_bytes() == before and len(list(root.glob('*.adaptive-backup-*'))) == 1
        subprocess.run(cmd + ['--remove'], check=True)
        assert json.loads(settings.read_text()) == original
        assert not (bins / 'adaptive-claude-hook').exists()
        start = time.monotonic()
        result = subprocess.run([sys.executable, str(ROOT / 'terminal/claude_hook.py'), 'ask'], input=json.dumps({'session_id': 's'}),
                                text=True, capture_output=True, env=dict(os.environ, XDG_RUNTIME_DIR=folder, TMUX=''))
        assert result.returncode == 0 and not result.stdout and not result.stderr and time.monotonic() - start < 1
        saved = desk.write(root, dict(desk.DEFAULT, tiles=['usage', 'claude']))
        assert desk.read(root) == saved
        assert (root / 'desk.json').stat().st_mode & 0o777 == 0o600
        try:
            desk.clean({'tiles': ['bad']})
            assert False
        except ValueError:
            pass
    print('PASS installer preservation/removal, stopped hook, desk configuration')


if __name__ == '__main__':
    main()
