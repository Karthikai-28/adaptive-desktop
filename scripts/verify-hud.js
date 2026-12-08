#!/usr/bin/env node
// What the HUD says (shell/.../hudModel.js): load, git, the last check and the
// tightest AI limit, and when a failed check goes to the island.

const M = require('../shell/adaptive-shell@local/hudModel.js');
const Quota = require('../shell/adaptive-shell@local/islandQuota.js');

let failed = 0;
function check(value, message, detail) {
    if (value) {
        console.log(`OK   hud model: ${message}`);
    } else {
        console.error(`FAIL hud model: ${message}${detail === undefined ? '' : ` (${JSON.stringify(detail)})`}`);
        failed++;
    }
}

const GB = 2 ** 30;
let line = M.loadLine({ cpu: { percent: 23.4, tempC: 61.6 }, gpu: { available: false }, igpu: { available: true, percent: 7 },
    memory: { usedBytes: 9.84 * GB, totalBytes: 15.5 * GB } });
check(line === 'CPU 23%  GPU 7%  RAM 9.8/16 GB  62°C', 'the load line, falling back to the built-in GPU', line);
line = M.loadLine({ cpu: { percent: 140 }, gpu: { available: true, percent: 50 }, igpu: { available: true, percent: 7 }, memory: {} });
check(line === 'CPU 100%  GPU 50%', 'a separate GPU comes first; figures stop at 100; no memory, no RAM', line);
check(M.loadLine(null) === 'CPU –' && M.loadLine({ cpu: { percent: NaN } }) === 'CPU –', 'no reading yet is a dash');

let g = M.gitLine({ name: 'Adaptive Desktop' }, { branch: 'master', dirty: 3, ahead: 1, behind: 0 });
check(g.text === 'Adaptive Desktop · master · 3 changed · ↑1' && g.level === 'normal', 'branch, changes and commits to push', g);
g = M.gitLine({ name: 'Robot' }, { branch: 'main', dirty: 0, ahead: 0, behind: 2 });
check(g.text === 'Robot · main · ↓2' && g.level === 'muted', 'behind only', g);
check(M.gitLine({ name: 'X' }, { branch: 'dev', dirty: 0, ahead: 0, behind: 0 }).text === 'X · dev · clean', 'a clean tree says clean');
check(M.gitLine(null, null).text === 'No active project', 'no project');
check(M.gitLine({ name: 'Notes' }, null).text === 'Notes · not a git repository', 'a project that is not a repository');

const at = 1_800_000_000;
let c = M.parseCheck(JSON.stringify({ command: './scripts/verify-glance.py --pure', code: 0, at, seconds: 4.2, cwd: '/x' }));
check(c && c.ok && c.code === 0 && c.command === './scripts/verify-glance.py --pure', 'a record is read', c);
check(M.parseCheck('{ broken') === null && M.parseCheck(null) === null && M.parseCheck('') === null, 'a broken or missing record is none');
check(M.parseCheck({ command: 'pytest', code: '1', at }) === null && M.parseCheck({ command: ' ', code: 0, at }) === null
    && M.parseCheck({ command: 'pytest', code: 0 }) === null, 'a record without a whole exit code, a command or a time is none');

check(M.commandName('./scripts/verify-glance.py --pure') === 'verify-glance.py --pure', 'the path goes, the arguments stay');
check(M.commandName('python3 -m pytest -k fast') === 'pytest -k fast', 'python -m pytest is pytest');
check(M.commandName('CI=1 time node scripts/verify-modes.js') === 'verify-modes.js', 'env, time and the interpreter go');
check(M.commandName('colcon build --packages-select ' + 'x'.repeat(80)).length === 46, 'a long command is cut to the line');

line = M.checkLine(c, at + 240);
check(line.text === '✓ verify-glance.py --pure passed in 4 s · 4 min ago' && line.level === 'ok', 'a pass', line);
line = M.checkLine(M.parseCheck({ command: 'npm test', code: 2, at, seconds: 0.3 }), at + 10);
check(line.text === '✗ npm test failed (exit 2) · just now' && line.level === 'critical', 'a failure, with its exit code', line);
check(M.checkLine(null, at).text === 'No check run yet', 'nothing run yet');
check(M.age(59) === 'just now' && M.age(3600) === '1 h ago' && M.age(90000) === 'a day ago or more' && M.age(-5) === 'just now', 'ages');

const fail = M.parseCheck({ command: 'pytest', code: 1, at });
check(M.isNewFailure(fail, 0, at - 10), 'a new failure goes to the island');
check(!M.isNewFailure(fail, at, at - 10), 'the same failure is not shown twice');
check(!M.isNewFailure(fail, 0, at + 10), 'a failure from before the shell started is not news');
check(!M.isNewFailure(c, 0, 0) && !M.isNewFailure(null, 0, 0), 'a pass or nothing is never shown');

const now = 1000;
const described = Quota.describeUsage({
    claude: { ts: now, windows: [{ label: '5h', used: 42, resetsAt: now + 60 }, { label: 'Weekly', used: 81, resetsAt: now + 60 }] },
    gemini: { ts: now, windows: [{ label: '5h', used: 97, resetsAt: now - 1 }] },
}, now);
line = M.limitLine(described);
check(line.text === 'Claude Weekly 81% used' && line.level === 'caution', 'the tightest live window; a window past its reset does not count', line);
check(M.limitLine(null).text === 'AI limits not read yet', 'no limits yet');

if (failed) {
    console.error(`${failed} hud model check(s) failed`);
    process.exit(1);
}
console.log('HUD model checks passed');
