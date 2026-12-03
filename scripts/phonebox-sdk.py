#!/usr/bin/env python3
"""Fetch a checksum-pinned build SDK into the checkout; never run an installer."""
import hashlib
import json
import platform
import tarfile
import urllib.request
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
if platform.machine() != 'x86_64':
    raise SystemExit('This build targets the supported x86_64 laptop.')
lock = json.loads((repo / 'third_party/phonebox/UPSTREAM.json').read_text())
version = lock['sdk_version']
archive = repo / '.local/dotnet10-sdk.tar.gz'
archive.parent.mkdir(exist_ok=True)
if not archive.exists():
    partial = archive.with_suffix('.download')
    urllib.request.urlretrieve(f'https://builds.dotnet.microsoft.com/dotnet/Sdk/{version}/dotnet-sdk-{version}-linux-x64.tar.gz', partial)
    partial.replace(archive)
if hashlib.sha512(archive.read_bytes()).hexdigest() != lock['sdk_linux_x64_sha512']:
    raise SystemExit('SDK checksum mismatch; remove the archive and retry.')
destination = repo / '.local/dotnet10'
destination.mkdir(exist_ok=True)
with tarfile.open(archive) as source:
    source.extractall(destination, filter='data')
