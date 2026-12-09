#!/usr/bin/env node
// What each Glance card says (shell/.../glanceModel.js): the next meeting, the
// weather, the AI limits as the island's quota provider describes them, this
// computer's load, the Agent Office and phone line, and what is playing - and
// what every card says when Mario's hub is not there.

const M = require('../shell/adaptive-shell@local/glanceModel.js');
const Quota = require('../shell/adaptive-shell@local/islandQuota.js');

let failed = 0;
function check(value, message, detail) {
    if (value) {
        console.log(`OK   glance model: ${message}`);
    } else {
        console.error(`FAIL glance model: ${message}${detail === undefined ? '' : ` (${JSON.stringify(detail)})`}`);
        failed++;
    }
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// Header
check(M.headerDate(new Date(2026, 11, 8, 9, 5)) === 'Tuesday 8 December · 09:05', 'the header says the day, date and time',
    M.headerDate(new Date(2026, 11, 8, 9, 5)));

// Next up
const event = (over) => Object.assign({ title: 'Design review', start: '14:30', in_min: 38, where: 'Meet', now: false, later: 0 }, over);
let card = M.nextCard({ hub: true, next: event() });
check(card.title === 'Design review' && card.sub === '14:30 · in 38 min · Meet' && !card.empty && !card.soon,
    'a meeting later says when and where', card);
card = M.nextCard({ hub: true, next: event({ in_min: 65, where: '', later: 2 }) });
check(card.sub === '14:30 · in 1 h 5 min · 2 more today', 'over an hour away it says hours and minutes, and what else is left', card.sub);
check(M.nextCard({ hub: true, next: event({ in_min: 120 }) }).sub.startsWith('14:30 · in 2 h ·'), 'whole hours drop the minutes');
check(M.nextCard({ hub: true, next: event({ in_min: 10 }) }).soon === true, 'ten minutes away is soon');
check(M.nextCard({ hub: true, next: event({ in_min: 11 }) }).soon === false, 'eleven minutes away is not soon yet');
card = M.nextCard({ hub: true, next: event({ in_min: -12, now: true }) });
check(card.sub === 'Now · started 12 min ago · Meet' && card.soon === false, 'a meeting going on says how long ago it started', card);
check(M.nextCard({ hub: true, next: event({ in_min: 0, now: true }) }).sub.startsWith('Now · starting'),
    'a meeting this minute is starting, not "0 min ago"');
card = M.nextCard({ hub: true, next: null, all_day: 0 });
check(card.title === 'No more meetings' && card.sub === 'Nothing else today' && card.empty, 'an empty day says so', card);
check(M.nextCard({ hub: true, next: null, all_day: 1 }).sub === '1 all-day event', 'one all-day event, singular');
check(M.nextCard({ hub: true, next: null, all_day: 3 }).sub === '3 all-day events', 'all-day events are counted');
check(M.nextCard({ hub: true, next: null, all_day: 2, calendar_note: 'Calendar not connected' }).sub === 'Calendar not connected',
    'a calendar that is not set up says so instead of "nothing"');
card = M.nextCard({ hub: false });
check(card.title === 'Mario is not running' && card.empty, 'without the hub it says Mario is not running', card);
check(M.nextCard(null).title === 'Mario is not running', 'nothing at all reads as no hub');

// Weather
card = M.weatherCard({ hub: true, weather: { temp: 23.6, sky: 'Clear', low: 17.2, high: 29.6, rain: 10, place: 'Bengaluru' } });
check(card.big === '24°' && card.sub === 'Clear · 17°–30° · rain 10%' && card.place === 'Bengaluru', 'the weather rounds and joins', card);
check(M.weatherCard({ hub: true, weather: { temp: 0 } }).big === '0°', 'zero degrees is a temperature, not missing');
check(M.weatherCard({ hub: true, weather: { temp: 20, low: 10 } }).sub === '', 'a low without a high is left out');
check(M.weatherCard({ hub: true, weather: null }).sub === 'No weather yet', 'no weather yet with the hub up');
check(M.weatherCard({ hub: false }).sub === 'Mario is not running', 'no hub, no weather');
check(M.weatherCard({ hub: true, weather: { temp: 'warm' } }).big === '–', 'a temperature that is not a number is not drawn');

// AI limits through the island's own description
const now = 1_000_000;
const described = Quota.describeUsage({
    claude: { ts: now, windows: [{ label: '5h', used: 42.4, resetsAt: now + 3600 }, { label: 'Weekly', used: 96, resetsAt: now + 86400 }, { label: 'Opus', used: 91, resetsAt: now + 86400 }] },
    gemini: { ts: now, error: 'agy is not signed in', windows: [] },
}, now);
let rows = M.limitRows(described);
check(same(rows.map(r => [r.label, r.pct, r.text, r.note]),
    [['Claude · 5h', 42, '42%', false], ['Claude · Weekly', 96, '96%', false], ['Claude · Opus', 91, '91%', false], ['Gemini', null, 'agy is not signed in', true]]),
'every live window is a bar; a provider without figures is a note with its reason', rows);
check(rows[0].level === 'normal' && rows[1].level === 'critical' && rows[2].level === 'caution', 'the bar colour follows the island\'s levels', rows.map(r => r.level));
rows = M.limitRows(Quota.describeUsage({ claude: { ts: now, windows: [{ label: '5h', used: 80, resetsAt: now - 1 }] } }, now));
check(rows[0].pct === null && rows[0].text === 'reset' && rows[0].note === false, 'a window past its reset is an empty bar saying reset', rows[0]);
check(same(M.limitRows(null), []) && same(M.limitRows([]), []), 'nothing read yet is no rows');

// This computer
rows = M.systemRows({ system: { cpu: 23.4, gpu: 11, mem_used: 9.84, mem_total: 15.5, disk_used: 138.2, disk_total: 301 } });
check(same(rows.map(r => [r.label, r.pct, r.text]), [['CPU', 23, '23%'], ['GPU', 11, '11%'], ['Memory', 63, '9.8 / 16 GB'], ['Disk', 46, '138 / 301 GB']]),
    'the load rows round and share', rows);
rows = M.systemRows({ system: { cpu: 140, gpu: null, mem_used: 4, mem_total: 0 } });
check(same(rows.map(r => [r.label, r.pct]), [['CPU', 100]]), 'a missing GPU and a zero total are left out; percentages stop at 100', rows);
check(same(M.systemRows({ system: null }), []) && same(M.systemRows(null), []), 'no system figures, no rows');

// Agent Office and the phone
card = M.officeCard({ hub: true, office: { running: true, paused: false, agents: 3, working: 2, needs_you: 1, line: 'India AV lidar survey' },
    phone: { linked: true, name: 'Pixel', present: true, problem: '' } });
check(same(card.chips, [{ text: '2 working', level: 'ok' }, { text: '1 needs you', level: 'caution' }]) &&
    card.line === 'India AV lidar survey' && card.phone === 'Pixel · nearby', 'the office says who works and who waits', card);
card = M.officeCard({ hub: true, office: { running: true, paused: true, agents: 2, working: 0, needs_you: 2, line: '' } });
check(same(card.chips.map(c => c.text), ['paused', '0 working', '2 need you']) && card.chips[1].level === 'normal' && card.line === '2 agents',
    'paused comes first; "need" agrees with two; no task line falls back to the agent count', card);
check(M.officeCard({ hub: true, office: { running: true, agents: 0, working: 0, needs_you: 0 } }).line === 'No agents', 'an empty office says so');
check(M.officeCard({ hub: true, office: { running: false } }).line === 'Agent Office is not running', 'a stopped office says so');
check(M.officeCard({ hub: true, office: null }).line === 'Agent Office is not running', 'no office card reads as not running');
check(M.officeCard({ hub: false }).line === 'Mario is not running' && M.officeCard({ hub: false }).chips.length === 0, 'no hub, no chips');
check(M.officeCard({ hub: true, office: null, phone: { linked: true, name: '', present: false } }).phone === 'Phone · away', 'an unnamed phone away');
check(M.officeCard({ hub: true, office: null, phone: { linked: true, name: 'Pixel', problem: 'Link is off' } }).phone === 'Pixel: Link is off',
    'a phone problem is said instead of where it is');
check(M.officeCard({ hub: true, office: null, phone: { linked: false, name: 'Pixel' } }).phone === '', 'an unlinked phone is not mentioned');

// Now playing
card = M.mediaCard({ title: 'Song', artist: 'Band', album: 'Record', isPlaying: true, identity: 'Spotify', canGoNext: true, canGoPrevious: false });
check(card.title === 'Song' && card.sub === 'Band' && card.playing && card.source === 'Spotify' && card.canNext && !card.canPrevious,
    'a track says what, who and which player', card);
check(M.mediaCard({ title: 'Song', album: 'Record' }).sub === 'Record', 'no artist falls back to the album');
check(M.mediaCard({ title: '' }).empty && M.mediaCard(null).title === 'Nothing playing', 'nothing playing says so');

// In the island: what a hover opens
check(M.hoverOpensGlance({ surfacedEvent: null, multiActivity: { primary: null } }), 'a hover over the idle island opens Glance');
check(M.hoverOpensGlance(null) && M.hoverOpensGlance({}), 'no state yet still opens Glance');
check(!M.hoverOpensGlance({ surfacedEvent: { type: 'QUOTA_WARNING' }, multiActivity: { primary: null } }),
    'a surfaced event keeps its own card');
check(!M.hoverOpensGlance({ surfacedEvent: null, multiActivity: { primary: { type: 'timer' } } }), 'a running timer keeps its own card');
check(!M.hoverOpensGlance({ surfacedEvent: null, multiActivity: { primary: { type: 'media' } } }), 'music playing keeps its own card');

// The tab strip
let strip = M.tabs('glance', 4);
check(strip.map(t => t.id).join() === 'glance,shelf,timer,media', 'the tabs are Glance, Shelf, Timer, Media in that order', strip);
check(strip.map(t => t.label).join() === 'Glance,Shelf · 4,Timer,Media', 'the Shelf tab says how much is on it', strip);
check(strip.filter(t => t.active).map(t => t.id).join() === 'glance', 'only the page on screen is the active tab', strip);
strip = M.tabs(null, 0);
check(strip.every(t => !t.active) && strip[1].label === 'Shelf', 'on another card no tab is active; an empty Shelf has no count', strip);
check(M.tabs('timer', null)[1].label === 'Shelf' && M.tabs('timer', null)[2].active, 'an unknown Shelf count is not shown');

// The mode chip
const at = Date.UTC(2026, 11, 9, 10, 0, 0);
check(M.modeChip(null, at) === null && M.modeChip({ name: '' }, at) === null, 'no mode, no chip');
check(M.modeChip({ name: 'Deep Work', endsAt: 0 }, at) === 'Deep Work', 'a mode with no end is just its name');
check(M.modeChip({ name: 'Deep Work', endsAt: at + 41.2 * 60000 }, at) === 'Deep Work · 42 min left', 'minutes left round up');
check(M.modeChip({ name: 'Meeting', endsAt: at + 90 * 60000 }, at) === 'Meeting · 1 h 30 min left', 'an hour and more in hours');
check(M.modeChip({ name: 'Play', endsAt: at - 5000 }, at) === 'Play · 0 min left', 'a mode past its end never goes negative');

if (failed) {
    console.error(`${failed} glance model check(s) failed`);
    process.exit(1);
}
console.log('Glance model checks passed');
