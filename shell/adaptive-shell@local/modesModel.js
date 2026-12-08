// Modes: what each of the five modes changes, and how switching puts things back.
// Pure - no GJS imports - so scripts/verify-modes.js checks every rule under Node.
// modes.js applies what this decides; docs/MODES.md is the user's description.
//
// A mode is a set of levers. Two kinds:
//
//   saved   a desktop setting that outlives the shell (Do Not Disturb). Turning a
//           mode on records what it replaced; turning it off restores exactly that,
//           unless you changed it by hand in between: then your change wins.
//   owned   something only the shell holds (a power-profile hold, a stay-awake
//           inhibitor, the dock hidden, the island private, the HUD). It is on while
//           the mode wants it and gone when the shell stops, so nothing to restore.
//
// Switching straight from one mode to another is the same as off-then-on, without
// the flicker: a saved lever both modes set keeps its first original.
'use strict';
/* global module */

var SAVED = ['dnd'];
var OWNED = ['power', 'awake', 'dock', 'private', 'hud'];
var LEVERS = SAVED.concat(OWNED);
var ACTIONS = ['resume-project'];

// What a lever may be set to. undefined (left out) means the mode does not touch it.
var VALUES = {
    dnd: [true, false],
    power: ['performance', 'power-saver'],
    awake: [true],
    dock: ['hidden'],
    private: [true],
    hud: [true, false],
};

var DEFAULT_MODES = [
    {
        id: 'deep-work', name: 'Deep Work', icon: 'weather-clear-night-symbolic', key: 1,
        summary: 'Notifications held (urgent ones still come), HUD off, your parked project back',
        minutes: 90, endBeforeMeeting: true,
        levers: { dnd: true, hud: false }, actions: ['resume-project'],
    },
    {
        id: 'dev', name: 'Dev', icon: 'utilities-terminal-symbolic', key: 2,
        summary: 'Dev HUD on, performance power profile',
        minutes: 0, endBeforeMeeting: false,
        levers: { hud: true, power: 'performance' }, actions: [],
    },
    {
        id: 'meeting', name: 'Meeting', icon: 'camera-web-symbolic', key: 3,
        summary: 'Notifications held, screen stays awake, HUD off',
        minutes: 60, endBeforeMeeting: false,
        levers: { dnd: true, awake: true, hud: false }, actions: [],
    },
    {
        id: 'present', name: 'Present', icon: 'video-display-symbolic', key: 4,
        summary: 'Notifications held, island private, dock hidden, no sleep',
        minutes: 0, endBeforeMeeting: false,
        levers: { dnd: true, private: true, dock: 'hidden', awake: true, hud: false }, actions: [],
    },
    {
        id: 'play', name: 'Play', icon: 'input-gaming-symbolic', key: 5,
        summary: 'Notifications held, performance power profile, HUD off',
        minutes: 0, endBeforeMeeting: false,
        levers: { dnd: true, power: 'performance', hud: false }, actions: [],
    },
];

// A meeting closer than this to the start does not shorten a mode: you are
// switching on the mode for it, or just before it.
var MEETING_GRACE_MIN = 5;
// The mode ends this long before the meeting it was shortened for.
var MEETING_LEAD_MIN = 2;
var MAX_MINUTES = 24 * 60;

function _copy(value) {
    return JSON.parse(JSON.stringify(value));
}

function _same(a, b) {
    return JSON.stringify(a) === JSON.stringify(b);
}

// One mode's levers with the unknown and impossible ones dropped.
function _levers(levers) {
    const out = {};
    for (const lever of LEVERS) {
        if (levers && Object.prototype.hasOwnProperty.call(levers, lever) && VALUES[lever].includes(levers[lever]))
            out[lever] = levers[lever];
    }
    return out;
}

// modes.json -> the five modes. The file may change a mode's minutes, levers,
// actions or endBeforeMeeting; ids, names, icons and keys stay as shipped.
// Anything it cannot use is ignored, never fatal.
function normalize(config) {
    const edits = {};
    const list = config && Array.isArray(config.modes) ? config.modes : [];
    for (const edit of list) {
        if (edit && typeof edit === 'object' && typeof edit.id === 'string')
            edits[edit.id] = edit;
    }
    return DEFAULT_MODES.map(base => {
        const mode = _copy(base);
        const edit = edits[mode.id];
        if (!edit)
            return mode;
        if (Number.isFinite(edit.minutes) && edit.minutes >= 0)
            mode.minutes = Math.min(MAX_MINUTES, Math.round(edit.minutes));
        if (typeof edit.endBeforeMeeting === 'boolean')
            mode.endBeforeMeeting = edit.endBeforeMeeting;
        if (edit.levers && typeof edit.levers === 'object')
            mode.levers = _levers(edit.levers);
        if (Array.isArray(edit.actions))
            mode.actions = edit.actions.filter(a => ACTIONS.includes(a));
        return mode;
    });
}

function find(modes, id) {
    return (modes || []).find(m => m.id === id) || null;
}

// The mode for a word someone typed or said: its id, its name, or the start of either.
function match(modes, words) {
    const w = String(words || '').trim().toLowerCase().replace(/\s+mode$/, '').replace(/[\s_]+/g, '-');
    if (!w)
        return null;
    const exact = (modes || []).find(m => m.id === w || m.name.toLowerCase().replace(/\s+/g, '-') === w);
    if (exact)
        return exact;
    const starts = (modes || []).filter(m => m.id.startsWith(w) || m.name.toLowerCase().startsWith(w.replace(/-/g, ' ')));
    return starts.length === 1 ? starts[0] : null;
}

// When a mode switched on at `now` ends (ms since epoch), or 0 for "when you turn
// it off". nextMeeting: the next meeting's start in ms, or 0.
function endsAt(mode, now, nextMeeting) {
    if (!mode || !mode.minutes)
        return 0;
    let end = now + mode.minutes * 60000;
    if (mode.endBeforeMeeting && nextMeeting > now + MEETING_GRACE_MIN * 60000) {
        const before = nextMeeting - MEETING_LEAD_MIN * 60000;
        if (before < end)
            end = before;
    }
    return end;
}

// The saved levers' plan for switching from what is held now to `mode` (null = off).
//   held     {lever: {original, applied}} - what the active mode replaced and set
//   current  {lever: value} - the saved levers as they are now
// -> { set: {lever: value} to write now, held: the new mode's record }
function switchPlan(held, mode, current) {
    held = held || {};
    current = current || {};
    const wants = mode ? mode.levers || {} : {};
    const set = {};
    const nextHeld = {};
    for (const lever of SAVED) {
        const h = held[lever];
        const now = current[lever];
        // You changed it while the mode held it: your value is the baseline now.
        const yours = !h || !_same(now, h.applied);
        const baseline = yours ? now : h.original;
        const want = wants[lever];
        if (want === undefined) {
            if (!yours && !_same(now, baseline))
                set[lever] = baseline;
            continue;
        }
        if (!_same(now, want))
            set[lever] = want;
        nextHeld[lever] = { original: baseline, applied: want };
    }
    return { set, held: nextHeld };
}

// The owned levers while `mode` is on (null = off): every one has a value, so
// switching modes turns off what the new one does not want.
function owned(mode, overrides) {
    const wants = mode ? mode.levers || {} : {};
    const out = {
        power: wants.power || null,
        awake: wants.awake === true,
        dock: wants.dock || null,
        private: wants.private === true,
        hud: wants.hud === undefined ? null : wants.hud,   // null: the HUD's own switch decides
    };
    // A lever you changed by hand during this mode stays yours until it ends.
    for (const lever of Object.keys(overrides || {})) {
        if (OWNED.includes(lever))
            out[lever] = overrides[lever];
    }
    return out;
}

// What to do with a mode found in the state file when the shell starts: the
// shell stopped (a restart, a crash) while it was on.
//   'resume'  still within its time: hold the owned levers again
//   'end'     its time passed while the shell was away: put the saved levers back
//   'none'    nothing was on
function recover(state, modes, now) {
    if (!state || !state.mode)
        return 'none';
    if (!find(modes, state.mode))
        return 'end';
    if (state.endsAt && state.endsAt <= now)
        return 'end';
    return 'resume';
}

// '42:10' left, or '1:05:00'.
function remaining(endsAtMs, now) {
    if (!endsAtMs)
        return '';
    const total = Math.max(0, Math.ceil((endsAtMs - now) / 1000));
    const h = Math.floor(total / 3600);
    const m = Math.floor(total % 3600 / 60);
    const s = total % 60;
    const two = n => String(n).padStart(2, '0');
    return h ? `${h}:${two(m)}:${two(s)}` : `${m}:${two(s)}`;
}

// 'Ends at 19:30' / 'Until you turn it off'
function endLine(endsAtMs) {
    if (!endsAtMs)
        return 'Until you turn it off';
    const d = new Date(endsAtMs);
    return `Ends at ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

var ModesModel = {
    SAVED, OWNED, LEVERS, ACTIONS, VALUES, DEFAULT_MODES, MEETING_GRACE_MIN, MEETING_LEAD_MIN,
    normalize, find, match, endsAt, switchPlan, owned, recover, remaining, endLine,
};

if (typeof module !== 'undefined' && module.exports)
    module.exports = ModesModel;
