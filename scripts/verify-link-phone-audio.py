#!/usr/bin/env python3
"""Meeting audio: on demand, one phone at a time, nothing left behind. No sound server or live service is touched."""
import asyncio
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services/adaptive-link'))
import pydeps  # noqa: F401
import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import companion
import server


class FakeAudio:
    """Stands in for the PulseAudio devices; remembers what the bridge did with them."""
    made = []

    def __init__(self, on_speaker_pcm):
        self.speak, self.heard, self.stopped = on_speaker_pcm, [], False
        FakeAudio.made.append(self)

    def start(self):
        return True

    def push_microphone(self, pcm):
        self.heard.append(pcm)

    def stop(self):
        self.stopped = True


async def check():
    link = server.Link.__new__(server.Link)
    link._allowed = lambda switch: True
    link._track = lambda ws: None
    link.audit = type('Audit', (), {'write': lambda *a: None})()
    app = web.Application()

    @web.middleware
    async def peer(request, handler):
        request['peer'] = 'test'
        return await handler(request)
    app.middlewares.append(peer)
    app.router.add_get('/v1/phone/audio', link.h_phone_audio)
    in_use = {'now': False}
    with patch.object(companion, 'MeetingAudio', FakeAudio), \
         patch.object(companion, 'meeting_audio_in_use', lambda: in_use['now']):
        async with TestClient(TestServer(app)) as client:
            ws = await client.ws_connect('/v1/phone/audio')
            told = await asyncio.wait_for(ws.receive_json(), 5)
            assert told == {'use': False}, told
            audio = FakeAudio.made[-1]
            audio.speak(b'\0\0\0\0')
            await asyncio.sleep(0.2)
            second = await client.get('/v1/phone/audio')
            assert second.status == 409, second.status
            print('PASS one phone at a time: a second phone is told another one is the headset')

            in_use['now'] = True
            told = await asyncio.wait_for(ws.receive_json(), 5)
            assert told == {'use': True}, told
            audio.speak(b'\1\0\1\0')
            message = await asyncio.wait_for(ws.receive(), 5)
            assert message.type == aiohttp.WSMsgType.BINARY and message.data == b'\1\0\1\0', message
            print('PASS on demand: silence is never streamed; the phone is told, then hears the speaker only while in use')

            await ws.send_bytes(b'\2\0')
            in_use['now'] = False
            told = await asyncio.wait_for(ws.receive_json(), 5)
            assert told == {'use': False} and audio.heard == [b'\2\0'], (told, audio.heard)
            print('PASS released: the phone is told when the meeting app lets go; its microphone reached the computer')

            await ws.close()
            # the bridge lets go once it has seen the close (its watcher may be mid-poll
            # in a worker thread): soon, not within any one scheduler's fixed turn count
            for _ in range(50):
                if audio.stopped:
                    break
                await asyncio.sleep(0.1)
            assert audio.stopped, 'devices left behind'
            third = await client.ws_connect('/v1/phone/audio')
            assert (await asyncio.wait_for(third.receive_json(), 5)) == {'use': False}
            await third.close()
            print('PASS cleanup: the devices go with the phone, and the next phone can take over')

    rows = {'modules': '7\tmodule-null-sink\tsink_name=adaptive_phone_mic sink_properties=x\n'
                       '8\tmodule-alsa-card\tdevice_id="0"\n'
                       '9\tmodule-null-sink\tsink_name=adaptive_phone_speaker rate=48000'}
    unloaded = []

    def pactl(*args):
        if args[:2] == ('list', 'short'):
            return True, rows.get(args[2], '')
        if args[0] == 'unload-module':
            unloaded.append(args[1])
        return True, ''
    with patch.object(companion, '_pactl', pactl):
        companion._unload_leftovers()
    assert unloaded == ['7', '9'], unloaded
    print('PASS leftovers: devices a crashed bridge left are removed before new ones are made, nothing else')

    rows = {'sources': '20\tadaptive_phone_mic_source\tmodule-remap-source.c',
            'sinks': '16\tadaptive_phone_speaker\tmodule-null-sink.c',
            'source-outputs': '47\t19\t-\tmodule-remap-source.c', 'sink-inputs': '60\t15\t3783\tprotocol-native.c'}
    with patch.object(companion, '_pactl', pactl):
        idle = companion.meeting_audio_in_use()
        rows['source-outputs'] += '\n70\t20\t4000\tprotocol-native.c'
        recording = companion.meeting_audio_in_use()
    assert idle is False and recording is True, (idle, recording)
    print("PASS in use: the bridge's own streams do not count; an app recording from Phone Microphone does")


asyncio.run(check())
