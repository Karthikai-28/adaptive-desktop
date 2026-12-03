#!/usr/bin/env python3
"""Exercise the packaged engine in private namespaces, with no access to user data."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


def exercise():
    fake_bin = Path('/work/bin')
    fake_bin.mkdir()
    fake_systemctl = fake_bin / 'systemctl'
    fake_systemctl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> /work/systemctl-calls\n')
    fake_systemctl.chmod(0o755)
    install_env = dict(os.environ, PATH='/work/bin:/usr/bin:/bin', ADAPTIVE_REPO='/fixture',
                       XDG_CONFIG_HOME='/work/installed-config')
    installer = ['/bin/bash', '/fixture/scripts/install-phonebox.sh']
    subprocess.run(installer, env=install_env, check=True, stdout=subprocess.DEVNULL)
    installed_config = Path('/work/installed-config/adaptive-desktop/phonebox/config.json')
    installed = json.loads(installed_config.read_text())
    assert installed['lan']['enabled'] is False
    assert installed['display']['openOnConnect'] is False
    assert installed_config.stat().st_mode & 0o777 == 0o600
    installed['deviceSerial'] = 'selected-fixture-phone'
    installed_config.write_text(json.dumps(installed))
    before = installed_config.read_bytes()
    subprocess.run(installer, env=install_env, check=True, stdout=subprocess.DEVNULL)
    assert installed_config.read_bytes() == before, 'Reinstall must preserve existing settings'
    assert 'enable --now adaptive-phonebox.service' in Path('/work/systemctl-calls').read_text()
    print('PASS installer: private defaults, correct service, preserved settings (systemctl mocked)')
    config = Path('/work/config.json')
    config.write_text(json.dumps({'deviceSerial': 'no-test-device', 'adbPath': '/bin/false',
                                 'updates': {'auto': False}, 'display': {'openOnConnect': False},
                                 'lan': {'enabled': False}, 'ping': {'host': ''}}))
    base = 'http://127.0.0.1:18765'

    def request(path, headers=None, method='GET'):
        req = urllib.request.Request(base + path, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    with open('/work/engine.log', 'w') as log:
        process = subprocess.Popen(['/engine/PhoneBoxAgent', '--config', str(config), '--port', '18765'],
                                   stdout=log, stderr=log)
        try:
            for _ in range(80):
                assert process.poll() is None, 'Packaged engine exited during startup'
                try:
                    if request('/api/catalog')[0] == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.25)
            else:
                raise AssertionError('Packaged engine did not become ready')
            catalog = json.loads(request('/api/catalog')[1])
            assert len(catalog['widgets']) == 148
            assert len(catalog['templates']) == 30
            assert request('/panel/')[0] == 200
            assert request('/panel/widgets/controls.js')[0] == 200
            config_reply = json.loads(request('/api/config')[1])
            assert len(config_reply['config']['pages']) >= 6, 'First launch must include usable template pages'
            assert request('/api/state')[0] == 200
            assert request('/api/catalog', {'Origin': 'https://untrusted.invalid'})[0] == 403
            assert request('/api/catalog', {'Host': 'untrusted.invalid'})[0] == 403
            assert request('/api/bridge/clipboard')[0] == 403
            updates = json.loads(request('/api/update')[1])
            assert updates['installed'] is False, 'Standalone updater must stay disabled'
            assert request('/api/update/apply', method='POST')[0] == 202
            assert process.poll() is None, 'Disabled update must not replace/restart the engine'
            print('PASS packaged engine: startup, 148 widgets, 30 templates, default pages, assets, state, origin/host guards, bridge isolation, managed updates')
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == '__main__':
    if '--inside' in sys.argv:
        exercise()
    else:
        repo = Path(__file__).resolve().parent.parent
        engine = repo / 'dist/phonebox'
        assert (engine / 'PhoneBoxAgent').is_file(), 'Run scripts/build-phonebox.sh first'
        with tempfile.TemporaryDirectory(prefix='phonebox-check-', dir=repo / '.local') as tmp:
            # HOME keeps its actual value; only its filesystem mount is replaced.
            # Neither the real home nor its credentials are visible to the engine.
            original_home = str(Path.home())
            private_home = Path(tmp) / 'home'
            private_home.mkdir()
            cmd = ['bwrap', '--unshare-all', '--die-with-parent', '--new-session']
            for path in ['/usr', '/bin', '/lib', '/lib64', '/etc']:
                if Path(path).exists():
                    cmd += ['--ro-bind', path, path]
            cmd += ['--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--dir', '/run',
                    '--bind', str(private_home), original_home, '--bind', tmp, '/work',
                    '--ro-bind', str(repo / 'scripts'), '/fixture/scripts',
                    '--ro-bind', str(repo / 'services/adaptive-phonebox.service'), '/fixture/services/adaptive-phonebox.service',
                    '--ro-bind', str(engine), '/fixture/dist/phonebox',
                    '--ro-bind', str(engine), '/engine', '--ro-bind', str(Path(__file__).resolve()), '/check.py',
                    '--chdir', '/work', '/usr/bin/python3', '/check.py', '--inside']
            env = {'HOME': original_home, 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8',
                   'XDG_CONFIG_HOME': '/work/config', 'XDG_DATA_HOME': '/work/data',
                   'DOTNET_CLI_TELEMETRY_OPTOUT': '1'}
            subprocess.run(cmd, env=env, check=True, timeout=60)
