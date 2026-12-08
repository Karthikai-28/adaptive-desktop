/* exported init, enable, disable */
'use strict';

// Test-only probe for scripts/verify-shell-nested.sh.
//
// GNOME 41+ refuses org.gnome.Shell.Eval to other processes, so a check
// running outside the shell cannot see a panel button, open a menu or count
// its items - which is where a GJS module actually breaks. This exports that
// one ability on the sandbox's private session bus:
//
//   org.adaptive.Probe.Eval(js) -> JSON of what the snippet returned
//
// The snippet is the body of a function given Main, global, imports and
// `adaptive` (the Adaptive extension's module scope). A promise is awaited.
//
// It evaluates code, so it only starts when ADAPTIVE_NESTED_SANDBOX names the
// sandbox the verifier made, and it is never copied anywhere but that sandbox.

const { Gio, GLib } = imports.gi;
const Main = imports.ui.main;
const ExtensionUtils = imports.misc.extensionUtils;

const PATH = '/org/adaptive/Probe';
const XML = `
<node>
  <interface name="org.adaptive.Probe">
    <method name="Eval">
      <arg type="s" name="js" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
  </interface>
</node>`;

// Calls back with the Adaptive extension's modules, as `adaptive.extension`,
// `adaptive.shade`... GNOME 42 keeps them on the extension's `imports`, which
// must never pass through a promise: resolving one looks up `.then` on it, and
// the importer takes that for a module called "then". GNOME 45+ loads ES
// modules, and importing one again by its URL gives the instance the shell runs.
function withAdaptiveScope(callback) {
    const adaptive = Main.extensionManager.lookup('adaptive-shell@local');
    if (!adaptive)
        return callback(null);
    if (adaptive.imports)
        return callback(adaptive.imports);
    return esmScope(adaptive).then(scope => callback(scope));
}

async function esmScope(adaptive) {
    const scope = {};
    const files = adaptive.dir.enumerate_children('standard::name', Gio.FileQueryInfoFlags.NONE, null);
    let info;
    while ((info = files.next_file(null))) {
        const name = info.get_name();
        if (name.endsWith('.js') && !name.startsWith('_'))
            scope[name.slice(0, -3)] = await import(adaptive.dir.get_child(name).get_uri());
    }
    return scope;
}

class Probe {
    EvalAsync([js], invocation) {
        const reply = value => invocation.return_value(new GLib.Variant('(s)', [value]));
        const fail = e => reply(JSON.stringify({ error: `${e}`, stack: e && e.stack ? e.stack : '' }));
        try {
            const body = new Function('Main', 'global', 'imports', 'adaptive', js);
            Promise.resolve(withAdaptiveScope(adaptive => body(Main, global, imports, adaptive)))
                .then(value => reply(JSON.stringify(value === undefined ? null : value)), fail);
        } catch (e) {
            fail(e);
        }
    }
}

let _export = null;

function init() {
}

function enable() {
    const sandbox = GLib.getenv('ADAPTIVE_NESTED_SANDBOX');
    if (!sandbox || !GLib.get_home_dir().startsWith(sandbox)) {
        log('[Adaptive Probe] not in the verifier sandbox; staying off');
        return;
    }
    _export = Gio.DBusExportedObject.wrapJSObject(XML, new Probe());
    _export.export(Gio.DBus.session, PATH);
}

function disable() {
    if (_export) {
        _export.unexport();
        _export = null;
    }
}
