# Phonebox in Adaptive Link

Upstream: https://github.com/ersinkoc/phonebox, revision `4679750b11b7678cd7dfb457b6b5e42ef6e1c8a8` (0.10.10 and later fixes, 2026-12-04). MIT license and copyright are retained in `third_party/phonebox/LICENSE` and the APK assets.

## What is included

The complete upstream Android panel and .NET engine are bundled from source: 150 widget types, 31 templates, the browser layout editor, portrait/landscape layouts, Smart Stack, page navigation and rotation, appearance settings and translations, data feeds, automation rules, webhooks, MQTT, AI sessions/quotas/approvals, and Control Deck. The Android native bridge (dictation, alarms, phone controls, USB and pinned Wi-Fi) is retained. Codex/ChatGPT integrations and optional Tailscale connectivity are included at the owner’s explicit request on 2026-12-03.

These are in-panel widgets. Adaptive Link’s existing Android launcher widgets and Mobile Desktop cards remain available. **Desk Panel** in the app grid and laptop tools opens the reused panel; the classic seven-card implementation remains in the source for compatibility.

## Build and install

```sh
./scripts/build-phonebox.sh                 # pinned SDK, self-contained Linux engine in dist/phonebox
./scripts/build-link-app.sh                # one APK including the Phonebox library
./install.sh --only phonebox               # install/start its separate user service
```

The local editor is `http://127.0.0.1:8765`. In General, select a USB device or enable paired Wi-Fi and scan its QR code. Then open Desk Panel in Adaptive Link. Phonebox retains its own computer pairing, layout profiles and TLS pins; it does not silently reuse Adaptive Link credentials. USB pairing targets the combined Adaptive Link APK. The installer starts with no USB device selected and automatic opening disabled. Existing settings are preserved.

The optional Tailscale route uses the computer’s configured address and the same pinned Wi-Fi transport. This integration does not install or change VPN software.

The engine is supervised by `adaptive-phonebox.service`, separately from `adaptive-link.service`. Its config is under `$XDG_CONFIG_HOME/adaptive-desktop/phonebox/` (normally `~/.config/adaptive-desktop/phonebox/`). Stop/remove with `systemctl --user disable --now adaptive-phonebox.service`; preserve or remove its config deliberately. No existing Adaptive Link pairing is deleted.

## Platform and configuration limits

This repository targets Ubuntu 22.04. The full upstream implementation is retained, but Windows-only controls and macOS-only phone bridge functions retain their upstream platform restrictions. Hardware-dependent widgets require the corresponding hardware; third-party integrations require the owner to configure their accounts, endpoints and permissions. Presence in the catalog is not a claim that an unconfigured external service has been tested. See the retained upstream `docs/SETUP.md`, `docs/CONTROL-DECK.md`, `PRIVACY.md` and integration guides.

Custom HTML and LAN dashboards may use HTTP, so the containing app allows owner-configured HTTP embeds. Both computer transports continue to pin TLS certificates. The virtual `appassets.androidplatform.net` origin explicitly refuses cleartext network requests to prevent redirect impersonation. Native bridge capabilities and iframe isolation remain upstream’s implementation.

Standalone Phonebox app/agent updates are disabled in this embedded build: updates must rebuild Adaptive Link and the pinned engine together. This prevents replacing the combined APK or losing the USB integration patch.

## Source maintenance

`third_party/phonebox/UPSTREAM.json` pins the source revision, downloaded archive hash and build SDK hash. The Android library uses the upstream class namespace and prefixed resources to avoid collisions. Integration changes are documented in `third_party/phonebox/ADAPTATION.md`. Upstream styling is preserved and excluded narrowly from Adaptive’s authored-color check. Build caches, SDKs and review copies stay under `.local`; generated build outputs are ignored.

## Verification

Verified on 2026-12-03: 73 Adaptive Link and 48 Phonebox Android unit tests;
237 selected upstream configuration and transport/security tests; seven browser
scenarios including all 148 widget types, the editor, portrait layout and automation;
all eleven Android emulator tests in one verification run. The panel test
checks all widget implementations load in the real WebView, there is only one app
launcher, and the USB provider requires Android’s DUMP permission. Android lint
reports zero errors (194 warnings and eight hints). External services and physical
hardware were not configured or exercised. The live services and physical phone
were not changed.

The packaged engine and installer are also checked by
`scripts/verify-phonebox-engine.py`. It uses private filesystem and network
namespaces, an empty home mount, and mocked systemctl calls. It verifies first-run
pages, catalog/assets, state, origin/host rejection, bridge isolation, disabled
standalone updates, private config permissions, and preservation on reinstall.
No user credentials or live services are accessible to this check.

## Complete widget inventory

Verification commands: Android unit tests are `:app:testDebugUnitTest` and
`:phonebox:testDebugUnitTest` in the Adaptive Link Gradle project. With the dedicated
emulator running, `scripts/verify-link-island.sh` includes the combined panel test.
The upstream browser tests are under `third_party/phonebox/tools/ui-tests`; run
`npm ci --ignore-scripts` there, then use `PHONEBOX_TEST_CHROME=/usr/bin/google-chrome`
with Playwright when using the installed browser. The catalog scenario renders
every widget with fixture data, without contacting external integrations.

### Web & data

| Widget | Type |
| --- | --- |
| Stocks | `stocks` |
| Stock forum | `guba` |
| Slack | `slack` |
| Custom HTML | `html` |
| Home Assistant | `ha` |
| Home Assistant dashboard | `hadash` |
| Pushed value | `push` |
| Klipper printer | `klipper` |
| Bambu Lab printer | `bambu` |
| MQTT | `mqtt` |
| Notifications | `inbox` |
| News feeds | `feeds` |
| Hacker News | `hackernews` |
| Exchange rates | `exchange` |
| Crypto prices | `crypto` |
| Image | `image` |
| Camera | `camera` |

### Time

| Widget | Type |
| --- | --- |
| Clock | `clock` |
| Analog clock | `analog` |
| World clocks | `worldclock` |
| Calendar | `calendar` |
| Time progress | `progress` |
| Countdown | `countdown` |
| Pomodoro | `pomodoro` |
| Focus history | `focushistory` |
| Quick timer | `timer` |
| Next alarm | `alarm` |
| Water intake | `water-intake` |
| Stopwatch | `stopwatch` |
| Word clock | `wordclock` |
| Next up | `nextup` |
| Prayer times | `prayer-times` |

### Personal

| Widget | Type |
| --- | --- |
| Agenda | `agenda` |
| Note | `note` |
| Checklist | `checklist` |
| Counter | `counter` |
| Breathe | `breathe` |
| Quote | `quote` |
| Title | `label` |
| Phone battery | `battery` |
| Computers | `pcswitch` |
| Photo frame | `photos` |
| Apps (this device) | `phoneapps` |

### Weather & sky

| Widget | Type |
| --- | --- |
| Weather | `weather` |
| Forecast | `forecast` |
| Sun & moon | `sun` |
| Air quality | `air` |
| Moon | `moon` |

### Computer

| Widget | Type |
| --- | --- |
| Metric tile | `stat` |
| Gauge | `gauge` |
| Chart | `chart` |
| Memory & disks | `meters` |
| GPU details | `gpu` |
| Top processes | `topprocs` |
| Processes | `processes` |
| Now playing | `media` |
| Synced lyrics | `lyrics` |
| Volume | `volume` |
| Spectrum bars | `spectrum` |
| Shortcut grid | `shortcuts` |
| Big button | `button` |
| Trackpad | `trackpad` |
| Docker | `docker` |
| Discord | `discord` |
| Discord current channel | `discord-bar` |
| Discord quick view | `discord-chat` |
| Discord ping ticker | `discord-pings` |
| Steam friends | `steam` |
| Steam friend activity | `steam-activity` |
| Game library | `steam-library` |
| All apps | `apps` |
| OBS Studio | `obs` |
| App console | `app-console` |
| Dictation | `dictate` |
| Command | `command` |
| Device batteries | `batteries` |
| On air | `onair` |
| Rules | `rules` |
| Battery care | `chargecare` |
| Clipboard history (Windows only upstream) | `clipboard` |

### AI & code

| Widget | Type |
| --- | --- |
| AI quotas | `quotas` |
| CodexBar | `codexbar` |
| llama-swap | `llama-swap` |
| Quota ring | `quotaring` |
| AI sessions | `sessions` |
| GitHub | `github` |
| GitHub stars | `github-stars` |

### Layout

| Widget | Type |
| --- | --- |
| Smart Stack | `stack` |
| Page buttons | `pagebuttons` |

### Control Deck

| Widget | Type |
| --- | --- |
| Application mixer | `audio-mixer` |
| Application volume | `app-volume` |
| Device volume | `device-volume` |
| Channel balance | `audio-balance` |
| Audio levels | `audio-meter` |
| Emergency mute | `panic-mute` |
| Mics off, camera off | `mics-camera-off` |
| Microphone | `microphone` |
| Microphone selection | `audio-inputs` |
| Output selection | `audio-outputs` |
| Push to talk | `push-to-talk` |
| Audio profiles | `audio-profiles` |
| Audio ducking | `audio-ducking` |
| Media sources | `media-sources` |
| Media remote | `media-remote` |
| Playback position | `media-seek` |
| Shuffle and repeat | `media-modes` |
| Music sleep timer | `media-sleep` |
| Display brightness | `brightness` |
| Power plans | `power-plans` |
| Virtual desktops | `desktops` |
| Lock and displays | `system-keys` |
| Power controls | `power-controls` |
| Listen to PC audio | `pc-listen` |
| Application dock | `app-dock` |
| Keyboard shortcuts | `hotkeys` |
| Macro pad | `macro-pad` |
| Window layouts | `window-layouts` |
| Project launcher | `project-launcher` |
| Text snippets | `snippets` |
| Presentation remote | `presentation` |
| Display profiles | `display-profiles` |
| Focus profiles | `focus-profile` |
| Meeting controls | `meeting-controls` |
| Discord controls | `discord-controls` |
| Meeting profiles | `meeting-profile` |
| Build and test | `task-runner` |
| Development servers | `dev-servers` |
| Computer services | `services` |
| GitHub workflows | `workflow-runner` |
| Script pad | `script-pad` |
| Soundboard | `soundboard` |
| Internet radio | `radio` |
| Playlists | `playlists` |
| Application routing | `audio-routing` |
| External mixer | `external-mixer` |
| MIDI pad | `midi-pad` |
| OSC pad | `osc-pad` |
| Meeting status | `meeting-status` |
| OBS mixer | `obs-mixer` |
| OBS scenes | `obs-scenes` |
| OBS sources | `obs-sources` |
| OBS recording and stream | `obs-recording` |
| OBS replay buffer | `obs-replay` |
| OBS transition | `obs-transition` |
| OBS virtual camera | `obs-camera` |
| Spotify queue | `media-queue` |
| Plex queue | `plex-queue` |
| Plex playlists | `plex-playlists` |
| Spotify favorites | `media-favorites` |
| Meeting timer | `meeting-timer` |

## Templates

- Home
- AI quotas
- CodexBar
- Sessions
- System
- Processes
- Shortcuts
- Music
- Clock
- Focus
- World
- Dashboard
- DevOps
- Feeds
- Ambient
- Markets
- Daily
- Status
- Calm
- Nightstand
- Planner
- Automation
- Weekend
- Deep work
- Audio deck
- Streaming deck
- Meeting deck
- Development deck
- Music deck
- Computer controls
- Apps
