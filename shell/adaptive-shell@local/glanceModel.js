// What each Glance card says, as plain data - kept out of the widgets so it can
// be checked headless (scripts/verify-glance.js). glance.js draws it.
//
// The inputs are what the shell already has: the island's quota provider
// (describeUsage), its media provider (getCurrentTrack), and the hub's day as
// tools/glance_info.py reduces it (next event, weather, office, phone, system).
'use strict';
/* global module */

const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
    'September', 'October', 'November', 'December'];

function _num(value) {
    return typeof value === 'number' && isFinite(value) ? value : null;
}

function _pct(value) {
    const n = _num(value);
    return n === null ? null : Math.max(0, Math.min(100, Math.round(n)));
}

// 'Tuesday 8 December · 18:52'
function headerDate(date) {
    const hh = String(date.getHours()).padStart(2, '0');
    const mm = String(date.getMinutes()).padStart(2, '0');
    return `${DAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]} · ${hh}:${mm}`;
}

// 'in 38 min', 'in 1 h 5 min', 'in 2 h'
function _inWords(minutes) {
    if (minutes < 60)
        return `in ${minutes} min`;
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `in ${h} h ${m} min` : `in ${h} h`;
}

// The Next up card.
function nextCard(info) {
    if (!info || !info.hub)
        return { title: 'Mario is not running', sub: 'Your day comes from Mario Home', empty: true };
    const next = info.next;
    if (!next) {
        const sub = info.calendar_note
            ? info.calendar_note
            : info.all_day ? `${info.all_day} all-day event${info.all_day === 1 ? '' : 's'}` : 'Nothing else today';
        return { title: 'No more meetings', sub, empty: true };
    }
    let when = `${next.start} · ${_inWords(next.in_min)}`;
    if (next.now)
        when = next.in_min === 0 ? 'Now · starting' : `Now · started ${Math.abs(next.in_min)} min ago`;
    const parts = [when];
    if (next.where)
        parts.push(next.where);
    if (next.later)
        parts.push(`${next.later} more today`);
    return { title: next.title, sub: parts.join(' · '), empty: false, soon: !next.now && next.in_min <= 10 };
}

// The Weather card.
function weatherCard(info) {
    const w = info && info.weather;
    if (!w || _num(w.temp) === null)
        return { big: '–', sub: info && info.hub ? 'No weather yet' : 'Mario is not running', place: '' };
    const parts = [];
    if (w.sky)
        parts.push(w.sky);
    if (_num(w.low) !== null && _num(w.high) !== null)
        parts.push(`${Math.round(w.low)}°–${Math.round(w.high)}°`);
    if (_num(w.rain) !== null)
        parts.push(`rain ${Math.round(w.rain)}%`);
    return { big: `${Math.round(w.temp)}°`, sub: parts.join(' · '), place: w.place || '' };
}

// The AI limits card: one row per live window, from describeUsage().
function limitRows(described) {
    const rows = [];
    for (const provider of described || []) {
        if (!provider.rows.length) {
            // No figures: the reason is a sentence, drawn on its own line, not a bar.
            rows.push({ label: provider.name, pct: null, text: provider.unavailable || 'Unavailable', level: 'normal', note: true });
            continue;
        }
        for (const row of provider.rows) {
            rows.push({
                label: `${provider.name} · ${row.label}`,
                pct: row.used,
                text: row.used === null ? 'reset' : `${row.used}%`,
                level: row.level,
                note: false,
            });
        }
    }
    return rows;
}

// The This computer card: rows with a bar.
function systemRows(info) {
    const s = info && info.system;
    if (!s)
        return [];
    const rows = [];
    if (_pct(s.cpu) !== null)
        rows.push({ label: 'CPU', pct: _pct(s.cpu), text: `${_pct(s.cpu)}%` });
    if (_pct(s.gpu) !== null)
        rows.push({ label: 'GPU', pct: _pct(s.gpu), text: `${_pct(s.gpu)}%` });
    const used = _num(s.mem_used);
    const total = _num(s.mem_total);
    if (used !== null && total)
        rows.push({ label: 'Memory', pct: _pct(used / total * 100), text: `${used.toFixed(1)} / ${Math.round(total)} GB` });
    const dUsed = _num(s.disk_used);
    const dTotal = _num(s.disk_total);
    if (dUsed !== null && dTotal)
        rows.push({ label: 'Disk', pct: _pct(dUsed / dTotal * 100), text: `${Math.round(dUsed)} / ${Math.round(dTotal)} GB` });
    return rows;
}

// The Agent Office card, with the phone line under it.
function officeCard(info) {
    const o = info && info.office;
    const out = { chips: [], line: '', phone: '' };
    if (!info || !info.hub) {
        out.line = 'Mario is not running';
    } else if (!o || !o.running) {
        out.line = 'Agent Office is not running';
    } else {
        if (o.paused)
            out.chips.push({ text: 'paused', level: 'caution' });
        out.chips.push({ text: `${o.working} working`, level: o.working ? 'ok' : 'normal' });
        if (o.needs_you)
            out.chips.push({ text: `${o.needs_you} need${o.needs_you === 1 ? 's' : ''} you`, level: 'caution' });
        out.line = o.line || (o.agents ? `${o.agents} agents` : 'No agents');
    }
    const p = info && info.phone;
    if (p && p.linked)
        out.phone = p.problem ? `${p.name || 'Phone'}: ${p.problem}` : `${p.name || 'Phone'} · ${p.present ? 'nearby' : 'away'}`;
    return out;
}

// The Now playing card, from the media provider's current track.
function mediaCard(track) {
    if (!track || !track.title)
        return { title: 'Nothing playing', sub: '', playing: false, source: '', empty: true };
    return {
        title: track.title,
        sub: track.artist || track.album || '',
        playing: !!track.isPlaying,
        source: track.identity || '',
        empty: false,
        canNext: !!track.canGoNext,
        canPrevious: !!track.canGoPrevious,
    };
}

// Glance lives in the island: a hover over the island opens it when the
// island has nothing of its own to show. A surfaced event (a limit warning, a
// finished task) or a live activity (a timer, music, a cast...) keeps its own
// card, which carries the same tabs, so Glance is one click from it.
function hoverOpensGlance(state) {
    if (!state)
        return true;
    if (state.surfacedEvent)
        return false;
    return !(state.multiActivity && state.multiActivity.primary);
}

// The island's tabs, in order. `active` is the page on screen ('glance',
// 'timer', 'media'; null on another of the island's cards); the Shelf tab
// opens the Shelf window and says how much is on it.
var TABS = ['glance', 'shelf', 'timer', 'media'];
const TAB_LABELS = { glance: 'Glance', shelf: 'Shelf', timer: 'Timer', media: 'Media' };

function tabs(active, shelfCount) {
    return TABS.map(id => ({
        id,
        label: id === 'shelf' && typeof shelfCount === 'number' && shelfCount > 0
            ? `Shelf · ${shelfCount}` : TAB_LABELS[id],
        active: id === active,
    }));
}

// The mode chip in Glance's header: 'Deep Work · 42 min left', 'Deep Work'
// when it has no end, null with no mode on.
function modeChip(mode, nowMs) {
    if (!mode || !mode.name)
        return null;
    if (!mode.endsAt)
        return mode.name;
    const left = Math.max(0, Math.ceil((mode.endsAt - nowMs) / 60000));
    return `${mode.name} · ${_until(left)} left`;
}

function _until(minutes) {
    if (minutes < 60)
        return `${minutes} min`;
    const h = Math.floor(minutes / 60), m = minutes % 60;
    return m ? `${h} h ${m} min` : `${h} h`;
}

var GlanceModel = { headerDate, nextCard, weatherCard, limitRows, systemRows, officeCard, mediaCard,
    hoverOpensGlance, tabs, modeChip, TABS };

if (typeof module !== 'undefined' && module.exports)
    module.exports = GlanceModel;
