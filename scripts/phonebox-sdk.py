#!/usr/bin/env python3
"""Fetch a checksum-pinned build SDK into the checkout; never run an installer."""
import hashlib
import json
import platform
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
if platform.machine() != 'x86_64':
    raise SystemExit('This build targets the supported x86_64 laptop.')
lock = json.loads((repo / 'third_party/phonebox/UPSTREAM.json').read_text())
version = lock['sdk_version']
archive = repo / '.local/dotnet10-sdk.tar.gz'
archive.parent.mkdir(exist_ok=True)


def fetch(url, target, attempts=8):
    """Download with a read timeout, resuming the partial file after a stall.

    A connection that stops sending without closing would otherwise hang the
    install for ever (urlretrieve has no timeout).
    """
    for attempt in range(1, attempts + 1):
        have = target.stat().st_size if target.exists() else 0
        request = urllib.request.Request(url, headers={'Range': f'bytes={have}-'} if have else {})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                mode = 'ab' if have and response.status == 206 else 'wb'
                with open(target, mode) as out:
                    while chunk := response.read1(1 << 20):
                        out.write(chunk)
            return
        except urllib.error.HTTPError as error:
            if error.code == 416:  # already complete
                return
            if attempt == attempts:
                raise
        except (OSError, TimeoutError) as error:
            if attempt == attempts:
                raise SystemExit(f'SDK download failed after {attempts} tries: {error}')
            print(f'SDK download stalled ({error}); resuming, try {attempt + 1} of {attempts}', flush=True)


if not archive.exists():
    partial = archive.with_suffix('.download')
    fetch(f'https://builds.dotnet.microsoft.com/dotnet/Sdk/{version}/dotnet-sdk-{version}-linux-x64.tar.gz', partial)
    partial.replace(archive)
if hashlib.sha512(archive.read_bytes()).hexdigest() != lock['sdk_linux_x64_sha512']:
    raise SystemExit('SDK checksum mismatch; remove the archive and retry.')
destination = repo / '.local/dotnet10'
destination.mkdir(exist_ok=True)
with tarfile.open(archive) as source:
    source.extractall(destination, filter='data')
