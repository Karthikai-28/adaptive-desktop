// What the HUD says (hud.js), as plain data - checked under Node by scripts/verify-hud.js.
//
// The HUD is four lines at the top right while you code: load, git, the last
// check you ran in the terminal, the tightest AI limit. Its inputs are what the
// shell already has: telemetry's snapshot, the project indicator's git status,
// $XDG_RUNTIME_DIR/adaptive-last-check.json (written by terminal/last-check.zsh),
// and the island's quota description.
'use strict';
/* global module */

function _num(value) {
    return typeof value === 'number' && isFinite(value) ? value : null;
}

// '23%' or '–'
function _pct(value) {
    const n = _num(value);
    return n === null ? '–' : `${Math.round(Math.max(0, Math.min(100, n)))}%`;
}

// 'just now', '4 min ago', '2 h ago', 'yesterday or before'
function age(seconds) {
    if (!(seconds >= 0) || seconds < 60)
        return 'just now';
    if (seconds < 3600)
        return `${Math.floor(seconds / 60)} min ago`;
    if (seconds < 86400)
        return `${Math.floor(seconds / 3600)} h ago`;
    return 'a day ago or more';
}

// The load line from telemetry's snapshot.
function loadLine(snapshot) {
    const s = snapshot || {};
    const cpu = s.cpu ? s.cpu.percent : null;
    const gpuInfo = s.gpu && s.gpu.available ? s.gpu : s.igpu && s.igpu.available ? s.igpu : null;
    const mem = s.memory || {};
    const parts = [`CPU ${_pct(cpu)}`];
    if (gpuInfo)
        parts.push(`GPU ${_pct(gpuInfo.percent)}`);
    const used = _num(mem.usedBytes);
    const total = _num(mem.totalBytes);
    if (used !== null && total)
        parts.push(`RAM ${(used / 2 ** 30).toFixed(1)}/${Math.round(total / 2 ** 30)} GB`);
    const temp = s.cpu ? _num(s.cpu.tempC) : null;
    if (temp !== null)
        parts.push(`${Math.round(temp)}°C`);
    return parts.join('  ');
}

// The git line from the active project and its parsed status.
function gitLine(project, git) {
    if (!project)
        return { text: 'No active project', level: 'muted' };
    if (!git)
        return { text: `${project.name || 'Project'} · not a git repository`, level: 'muted' };
    const parts = [`${project.name || 'Project'} · ${git.branch || '?'}`];
    if (git.dirty)
        parts.push(`${git.dirty} changed`);
    if (git.ahead)
        parts.push(`↑${git.ahead}`);
    if (git.behind)
        parts.push(`↓${git.behind}`);
    if (!git.dirty && !git.ahead && !git.behind)
        parts.push('clean');
    return { text: parts.join(' · '), level: git.dirty ? 'normal' : 'muted' };
}

// The terminal hook's record -> the check line. null when there is none.
//   { command, code, at (s), seconds, cwd }
function parseCheck(raw) {
    let data = raw;
    if (typeof raw === 'string') {
        try {
            data = JSON.parse(raw);
        } catch (e) {
            return null;
        }
    }
    if (!data || typeof data !== 'object' || typeof data.command !== 'string' || !data.command.trim())
        return null;
    const code = Number.isInteger(data.code) ? data.code : null;
    const at = _num(data.at);
    if (code === null || at === null)
        return null;
    return {
        command: data.command.trim(),
        code,
        ok: code === 0,
        at,
        seconds: _num(data.seconds),
        cwd: typeof data.cwd === 'string' ? data.cwd : '',
    };
}

// What the command is called in a line of 46 characters: 'verify-glance.py', 'pytest -k fast', 'colcon build'.
function commandName(command) {
    const words = command.trim().split(/\s+/);
    while (words.length && (/^[A-Za-z_][A-Za-z0-9_]*=/.test(words[0]) || ['time', 'sudo', 'nice', 'command', 'env', 'nohup'].includes(words[0])))
        words.shift();
    if (['python', 'python3', 'node', 'bash', 'sh', 'zsh'].includes(words[0]) && words.length > 1 && words[1] !== '-m')
        words.shift();
    if (['python', 'python3'].includes(words[0]) && words[1] === '-m')
        words.splice(0, 2);
    if (words.length)
        words[0] = words[0].replace(/^.*\//, '');
    const text = words.join(' ');
    return text.length > 46 ? `${text.slice(0, 45)}…` : text;
}

function checkLine(check, nowSeconds) {
    if (!check)
        return { text: 'No check run yet', level: 'muted' };
    const took = check.seconds !== null && check.seconds >= 1 ? ` in ${Math.round(check.seconds)} s` : '';
    const what = commandName(check.command);
    const when = age(nowSeconds - check.at);
    return check.ok
        ? { text: `✓ ${what} passed${took} · ${when}`, level: 'ok' }
        : { text: `✗ ${what} failed (exit ${check.code}) · ${when}`, level: 'critical' };
}

// Should this record go to the island? Only a new failure: not one already
// shown, not one older than the HUD's start (a failure from yesterday).
function isNewFailure(check, lastShownAt, startedAt) {
    return !!check && !check.ok && check.at > (lastShownAt || 0) && check.at >= (startedAt || 0);
}

// The tightest live AI window from the island's describeUsage(), or a quiet line.
function limitLine(described) {
    let best = null;
    for (const provider of described || []) {
        for (const row of provider.rows || []) {
            if (row.used === null || row.used === undefined)
                continue;
            if (!best || row.used > best.used)
                best = { name: provider.name, label: row.label, used: row.used, level: row.level };
        }
    }
    if (!best)
        return { text: 'AI limits not read yet', level: 'muted' };
    return { text: `${best.name} ${best.label} ${best.used}% used`, level: best.level || 'normal' };
}

var HudModel = { age, loadLine, gitLine, parseCheck, commandName, checkLine, isNewFailure, limitLine };

if (typeof module !== 'undefined' && module.exports)
    module.exports = HudModel;
