#!/usr/bin/env python3
"""Exercise advisory summary routing without exposing processes or touching live services."""
import asyncio
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/adaptive-link'))
import pydeps
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import server


async def check():
    link = server.Link.__new__(server.Link)
    link._allowed = lambda switch: False
    app = web.Application()
    app.router.add_get('/v1/machine/{what}', link.h_machine)
    app.router.add_get('/v1/tasks', link.h_tasks)
    expected = {'load': [0.5], 'cpus': 4, 'memory': {'total': 8, 'available': 4}, 'disks': [], 'uptime': 10}
    with patch.object(server.system, 'summary', return_value=expected) as summary, \
         patch.object(server.system, 'processes', side_effect=AssertionError('process enumeration forbidden')):
        async with TestClient(TestServer(app)) as client:
            reply = await client.get('/v1/machine/summary')
            assert reply.status == 200 and await reply.json() == expected
            assert (await client.get('/v1/tasks')).status == 403
            assert (await client.get('/v1/machine/unknown')).status == 404
            summary.assert_called_once_with()
    print('PASS summary: read-only numbers; no process enumeration; command permission retained')


if __name__ == '__main__':
    asyncio.run(check())
