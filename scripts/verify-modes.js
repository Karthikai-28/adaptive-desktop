#!/usr/bin/env node
// Modes (shell/.../modesModel.js): on then off leaves every setting as it was;
// switching modes directly does the same; a change you make by hand wins; a mode
// found after a restart resumes or ends; what modes.json may change; times.

const M = require('../shell/adaptive-shell@local/modesModel.js');

let failed = 0;
function check(value, message, detail) {
    if (value) {
        console.log(`OK   modes: ${message}`);
    } else {
        console.error(`FAIL modes: ${message}${detail === undefined ? '' : ` (${JSON.stringify(detail)})`}`);
        failed++;
    }
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const modes = M.normalize(null);
const mode = id => M.find(modes, id);

// A pretend desktop: the saved levers, written only through a plan.
function desktop(start) {
    const d = { values: Object.assign({}, start), held: {} };
    d.switchTo = m => {
        const plan = M.switchPlan(d.held, m, d.values);
        Object.assign(d.values, plan.set);
        d.held = plan.held;
        return plan;
    };
    return d;
}

check(same(modes.map(m => m.id), ['deep-work', 'dev', 'meeting', 'present', 'play']) &&
    same(modes.map(m => m.key), [1, 2, 3, 4, 5]), 'five modes on Super+Alt+1 to 5');
check(modes.every(m => Object.keys(m.levers).every(l => M.LEVERS.includes(l) && M.VALUES[l].includes(m.levers[l]))),
    'every shipped lever value is a valid one');

// On, then off
for (const start of [false, true]) {
    for (const m of modes) {
        const d = desktop({ dnd: start });
        d.switchTo(m);
        if (m.levers.dnd !== undefined)
            check(d.values.dnd === m.levers.dnd, `${m.name} sets Do Not Disturb (was ${start})`, d.values);
        d.switchTo(null);
        check(d.values.dnd === start && same(d.held, {}), `${m.name} on then off leaves Do Not Disturb ${start}`, d);
    }
}

// Straight from one mode to another, every pair, then off
for (const start of [false, true]) {
    for (const a of modes) {
        for (const b of modes) {
            const d = desktop({ dnd: start });
            d.switchTo(a);
            d.switchTo(b);
            const wantB = b.levers.dnd === undefined ? start : b.levers.dnd;
            const okOn = d.values.dnd === wantB;
            d.switchTo(null);
            if (!okOn || d.values.dnd !== start)
                check(false, `${a.name} → ${b.name} → off`, { start, d });
        }
    }
}
check(true, 'every pair of modes, switched straight across and then off, leaves the desktop as it was');

// A manual change wins
let d = desktop({ dnd: false });
d.switchTo(mode('deep-work'));
d.values.dnd = false;                    // you turned Do Not Disturb off yourself
let plan = d.switchTo(null);
check(d.values.dnd === false && same(plan.set, {}), 'turned off by hand during the mode: ending it does not touch it', plan);
d = desktop({ dnd: false });
d.switchTo(mode('deep-work'));
d.values.dnd = false;
d.switchTo(mode('meeting'));             // the next mode wants it on again
check(d.values.dnd === true && d.held.dnd.original === false, 'the next mode records your value as the one to come back to', d.held);
d.switchTo(null);
check(d.values.dnd === false, '…and puts it back at the end');
d = desktop({ dnd: true });
d.switchTo(mode('dev'));                 // Dev leaves notifications alone
check(same(d.held, {}) && d.values.dnd === true, 'a mode that does not set a lever does not hold it');
d.switchTo(null);
check(d.values.dnd === true, '…and leaves it at the end');

d = desktop({ dnd: true });
d.switchTo(mode('deep-work'));
d.values.dnd = false;                    // it was on, the mode kept it on, you turned it off
d.switchTo(null);
check(d.values.dnd === false, 'turned off by hand when it was on before the mode: ending the mode does not turn it back on');
d = desktop({ dnd: true });
d.switchTo(mode('deep-work'));
d.values.dnd = false;
d.switchTo(mode('meeting'));
check(d.held.dnd.original === false, 'switching on after your change keeps your change as the original', d.held);
d.switchTo(null);
check(d.values.dnd === false, '…and ends with your value');

// Something else (the focus timer) turned it on before the mode: nothing to undo.
d = desktop({ dnd: true });
d.switchTo(mode('deep-work'));
check(same(d.held.dnd, { original: true, applied: true }), 'already on: the mode records on as the original');
d.switchTo(null);
check(d.values.dnd === true, '…so ending it leaves it on for whoever turned it on');

// Owned levers
check(same(M.owned(mode('present')), { power: null, awake: true, dock: 'hidden', private: true, hud: false }), 'Present: awake, dock hidden, island private, HUD off');
check(same(M.owned(mode('dev')), { power: 'performance', awake: false, dock: null, private: false, hud: true }), 'Dev: performance profile, HUD on');
check(same(M.owned(null), { power: null, awake: false, dock: null, private: false, hud: null }), 'no mode: nothing owned, the HUD back on its own switch');
check(M.owned(mode('dev'), { hud: false }).hud === false, 'the HUD switched off by hand stays off for the rest of the mode');
check(M.owned(mode('dev'), { nonsense: 1 }).nonsense === undefined, 'an unknown override is ignored');

// Times
const now = Date.UTC(2026, 11, 8, 12, 0, 0);
const min = 60000;
check(M.endsAt(mode('deep-work'), now, 0) === now + 90 * min, 'Deep Work runs 90 minutes with nothing in the way');
check(M.endsAt(mode('deep-work'), now, now + 40 * min) === now + 38 * min, 'it ends two minutes before a meeting that comes first');
check(M.endsAt(mode('deep-work'), now, now + 3 * min) === now + 90 * min, 'a meeting starting within five minutes does not cut it short');
check(M.endsAt(mode('deep-work'), now, now + 120 * min) === now + 90 * min, 'a meeting after the end changes nothing');
check(M.endsAt(mode('meeting'), now, now + 40 * min) === now + 60 * min, 'Meeting is not shortened by a meeting');
check(M.endsAt(mode('dev'), now, now + 40 * min) === 0, 'Dev has no end until you turn it off');
check(M.remaining(now + (42 * 60 + 10) * 1000, now) === '42:10' && M.remaining(now + 3900 * 1000, now) === '1:05:00'
    && M.remaining(now - 1, now) === '0:00' && M.remaining(0, now) === '', 'time left reads 42:10, 1:05:00, 0:00');
check(M.endLine(0) === 'Until you turn it off' && /^Ends at \d\d:\d\d$/.test(M.endLine(now)), 'the end line');

// After a restart or a crash
check(M.recover(null, modes, now) === 'none' && M.recover({}, modes, now) === 'none', 'nothing saved: nothing to do');
check(M.recover({ mode: 'dev', endsAt: 0 }, modes, now) === 'resume', 'a mode without an end resumes');
check(M.recover({ mode: 'deep-work', endsAt: now + min }, modes, now) === 'resume', 'a mode still in its time resumes');
check(M.recover({ mode: 'deep-work', endsAt: now - min }, modes, now) === 'end', 'a mode whose time passed ends');
check(M.recover({ mode: 'gone', endsAt: 0 }, modes, now) === 'end', 'a mode that no longer exists ends');
// Crash between writing the state and applying it: the levers were never set.
d = desktop({ dnd: false });
const written = M.switchPlan({}, mode('deep-work'), d.values).held;   // saved, never applied
d.held = written;
d.switchTo(null);
check(d.values.dnd === false, 'a crash before the switch was applied: ending puts nothing wrong back');
// Crash after applying: the state says what to restore.
d = desktop({ dnd: false });
d.switchTo(mode('deep-work'));
const saved = JSON.parse(JSON.stringify(d.held));
const after = desktop(d.values);
after.held = saved;
after.switchTo(null);
check(after.values.dnd === false, 'a crash after the switch: ending from the saved state restores');

// modes.json
let edited = M.normalize({ modes: [
    { id: 'deep-work', minutes: 45, levers: { dnd: true, hud: 'maybe', power: 'performance', bogus: 1 }, actions: ['resume-project', 'rm -rf'] },
    { id: 'dev', name: 'Renamed', key: 9, minutes: -5, endBeforeMeeting: 'yes' },
    { id: 'unknown', minutes: 10 }, null, 'x',
] });
const dw = M.find(edited, 'deep-work');
check(dw.minutes === 45 && same(dw.levers, { dnd: true, power: 'performance' }) && same(dw.actions, ['resume-project']),
    'modes.json changes minutes, levers and actions, dropping what is not allowed', dw);
const dev = M.find(edited, 'dev');
check(dev.name === 'Dev' && dev.key === 2 && dev.minutes === 0 && dev.endBeforeMeeting === false,
    'names and keys stay as shipped; a negative time or a wrong type is ignored', dev);
check(edited.length === 5 && !M.find(edited, 'unknown'), 'an unknown mode is not added');
check(M.normalize({ modes: [{ id: 'play', minutes: 100000 }] }).find(m => m.id === 'play').minutes === 24 * 60, 'a mode lasts a day at most');
check(M.normalize({ modes: 'x' }).length === 5 && M.normalize('garbage').length === 5, 'a broken file gives the shipped modes');
edited = M.normalize({ modes: [{ id: 'present', levers: {} }] });
check(same(M.find(edited, 'present').levers, {}), 'a mode can be told to change nothing');
check(M.DEFAULT_MODES[0].levers.dnd === true, 'normalize never changes the shipped modes');

// Words
check(M.match(modes, 'meeting').id === 'meeting' && M.match(modes, 'Deep work mode').id === 'deep-work'
    && M.match(modes, 'deep_work').id === 'deep-work' && M.match(modes, 'deep').id === 'deep-work', 'modes by name, id or a start');
check(M.match(modes, 'p') === null, 'an ambiguous start (Present, Play) is no match');
check(M.match(modes, 'pl').id === 'play' && M.match(modes, '') === null && M.match(modes, 'sleep') === null, 'a unique start matches; nothing else does');

if (failed) {
    console.error(`${failed} modes check(s) failed`);
    process.exit(1);
}
console.log('Modes checks passed');
