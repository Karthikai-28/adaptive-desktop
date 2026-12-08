#!/usr/bin/env python3
"""Build the shell extension for GNOME Shell 45 and later from its one source.

GNOME 45 loads an extension as ES modules and cannot load a legacy one; GNOME
42 (Ubuntu 22.04) cannot load ES modules. The source in
shell/adaptive-shell@local/ stays written for 42 and stays the only place to
edit. This writes the second build from it, mechanically:

    const Main = imports.ui.main;          import * as Main from 'resource:///org/gnome/shell/ui/main.js';
    const { Gio, St } = imports.gi;        import Gio from 'gi://Gio'; import St from 'gi://St';
    const Shade = Me.imports.shade;        import * as __m_shade from './shade.js'; const Shade = __m_shade;
    var x = 1; function f() {}             export var x = 1; export function f() {}
    function enable() / disable()          + export default class ... extends Extension

`Me` (the extension's dir, path, uuid, metadata) comes from _esm.js, which
works it out from its own location. What differs at run time between GNOME
versions is not handled here but in compat.js, which both builds share.

    scripts/build-shell-esm.py                    build into .local/shell-esm/
    scripts/build-shell-esm.py --out DIR          build into DIR/adaptive-shell@local
    scripts/build-shell-esm.py --shell-version 50 also accept this GNOME version
    scripts/build-shell-esm.py --check            build into a temporary folder and
                                                  check it (syntax, imports, exports)
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UUID = "adaptive-shell@local"
SOURCE = REPO / "shell" / UUID
DEFAULT_OUT = REPO / ".local" / "shell-esm"
SUPPORT = REPO / "config" / "ubuntu-releases.json"

RESOURCE = "resource:///org/gnome/shell"
# Directories under ui/ and misc/; every other name after them is a module.
SUBDIRS = {"status", "components"}

GI_DESTRUCTURE = re.compile(r"^const\s*\{([^}]*)\}\s*=\s*imports\.gi;\s*$")
SIMPLE_IMPORT = re.compile(r"^const\s+(\w+)\s*=\s*(imports\.[\w.]+);\s*$")
GI_EXPR = re.compile(r"\bimports\.gi\.(\w+)")
SHELL_EXPR = re.compile(r"\bimports\.(ui|misc)((?:\.\w+)+)")
ME_EXPR = re.compile(r"\b(?:imports\.misc\.extensionUtils|ExtensionUtils)\.getCurrentExtension\(\)")
ME_IMPORTS = re.compile(r"\bMe\.imports\.(\w+)")
ME_DYNAMIC = re.compile(r"\bMe\.imports\[(\w+)\]")
LOAD_MODULE = re.compile(r"_loadModule\(['\"](\w+)['\"]\)")
TOP_DECL = re.compile(r"^(var|let|const|function\*?|async\s+function|class)\s")
# Typelibs with more than one version installed: name the one GNOME 45+ uses.
GI_VERSIONS = {"Soup": "3.0"}


def gi_url(name):
    version = GI_VERSIONS.get(name)
    return f"gi://{name}?version={version}" if version else f"gi://{name}"


def shell_url(root, dotted):
    """imports.ui.status.volume -> resource:///org/gnome/shell/ui/status/volume.js"""
    parts = dotted.strip(".").split(".")
    path = [root]
    for i, part in enumerate(parts):
        path.append(part)
        if part not in SUBDIRS or i == len(parts) - 1:
            # The first non-directory name is the module; the rest are members.
            return f"{RESOURCE}/{'/'.join(path)}.js", parts[i + 1:]
    raise ValueError(dotted)


class Module:
    def __init__(self, name, text, siblings):
        self.name = name
        self.text = text
        self.siblings = siblings
        self.imports = {}       # statement -> order
        self.env = set()        # names taken from _esm.js

    def add(self, statement):
        self.imports.setdefault(statement, len(self.imports))

    def sibling(self, module):
        if module not in self.siblings:
            raise SystemExit(f"{self.name}.js: Me.imports.{module} is not a module of the extension")
        alias = f"__m_{module}"
        self.add(f"import * as {alias} from './{module}.js';")
        return alias

    def shell_module(self, root, dotted):
        url, members = shell_url(root, dotted)
        alias = "__" + re.sub(r"\W", "_", url[len(RESOURCE) + 1:-3])
        self.add(f"import * as {alias} from '{url}';")
        return ".".join([alias] + members)

    def gi(self, name):
        alias = f"__gi_{name}"
        self.add(f"import {alias} from '{gi_url(name)}';")
        return alias

    def convert_line(self, line):
        stripped = line.lstrip()
        if stripped.startswith(("//", "*", "/*")):
            return line

        if line.startswith("const ExtensionUtils = imports.misc.extensionUtils;"):
            return None

        match = GI_DESTRUCTURE.match(line)
        if match:
            for item in match.group(1).split(","):
                item = item.strip()
                if not item:
                    continue
                if ":" in item:
                    source, alias = (part.strip() for part in item.split(":"))
                else:
                    source = alias = item
                self.add(f"import {alias} from '{gi_url(source)}';")
            return None

        match = SIMPLE_IMPORT.match(line)
        if match:
            alias, expr = match.groups()
            parts = expr.split(".")
            if parts[1] == "gi" and len(parts) == 3:
                self.add(f"import {alias} from '{gi_url(parts[2])}';")
                return None
            if parts[1] == "cairo" and len(parts) == 2:
                self.add(f"import {alias} from 'cairo';")
                return None
            if parts[1] in ("ui", "misc") and parts[2] != "extensionUtils":
                url, members = shell_url(parts[1], ".".join(parts[2:]))
                if not members:
                    self.add(f"import * as {alias} from '{url}';")
                    return None

        line = ME_EXPR.sub("__Me", line)
        if "__Me" in line:
            self.env.add("Me")
        line = ME_DYNAMIC.sub(lambda m: f"__modules[{m.group(1)}]", line)
        # `Me && Me.imports && ...`: the module table stands in for Me.imports.
        line = re.sub(r"\bMe\.imports\b(?![.\[])", "__modules", line)
        line = re.sub(r"\b(?:__Me|Me)\.imports\.(\w+)", lambda m: self.sibling(m.group(1)), line)
        line = GI_EXPR.sub(lambda m: self.gi(m.group(1)), line)
        line = SHELL_EXPR.sub(lambda m: self.shell_module(m.group(1), m.group(2)), line)
        if re.search(r"\bimports\.byteArray\b", line):
            line = re.sub(r"\bimports\.byteArray\b", "__ByteArray", line)
            self.env.add("ByteArray")
        if re.search(r"\bimports\.cairo\b", line):
            self.add("import __cairo from 'cairo';")
            line = re.sub(r"\bimports\.cairo\b", "__cairo", line)
        if re.search(r"\bimports\.(gi|ui|misc|cairo|byteArray|mainloop|lang)\b", line) and \
                "typeof imports" not in line and "imports[name]" not in line:
            raise SystemExit(f"{self.name}.js: cannot convert: {line.strip()}")

        # A column-0 `class` right after `registerClass(` is an argument, not
        # a declaration.
        if TOP_DECL.match(line) and not self.open_expression:
            line = "export " + line
        return line

    def build(self):
        out = []
        self.open_expression = False
        for line in self.text.split("\n"):
            converted = self.convert_line(line)
            if converted is not None:
                out.append(converted)
            code = line.split("//")[0].rstrip()
            if code and not code.lstrip().startswith(("*", "/*")):
                self.open_expression = code.endswith(("(", ",", "=", "=>", "?", ":", "||", "&&"))
        body = "\n".join(out)

        loaded = LOAD_MODULE.findall(self.text)
        if "__modules[" in body:
            entries = ", ".join(f"{m}: {self.sibling(m)}" for m in loaded)
            body = body.replace("\nexport function _loadModule", f"\nconst __modules = {{{entries}}};\nexport function _loadModule", 1)
            if "const __modules" not in body:
                raise SystemExit(f"{self.name}.js: Me.imports[...] outside _loadModule")

        header = []
        if self.env:
            names = ", ".join(f"{n} as __{n}" for n in sorted(self.env))
            header.append(f"import {{{names}}} from './_esm.js';")
        header.extend(sorted(self.imports, key=self.imports.get))

        if self.name == "extension":
            header.append("import {Extension as __Extension} from "
                          f"'{RESOURCE}/extensions/extension.js';")
            body += (
                "\n\n// GNOME 45+: the extension is a class; it drives the same enable() and\n"
                "// disable() the GNOME 42 build exports.\n"
                "export default class GeneratedExtension extends __Extension {\n"
                "    enable() {\n        enable();\n    }\n\n"
                "    disable() {\n        disable();\n    }\n}\n")
        banner = (f"// Generated from {self.name}.js by scripts/build-shell-esm.py\n"
                  "// for GNOME Shell 45 and later. Edit the source, not this file.\n")
        return banner + "\n".join(header) + "\n\n" + body


ESM_ENV = """// Generated by scripts/build-shell-esm.py: what the GNOME 42 build gets from
// ExtensionUtils, worked out from this file's own location.
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const dir = Gio.File.new_for_uri(import.meta.url).get_parent();
const [, contents] = dir.get_child('metadata.json').load_contents(null);
const metadata = JSON.parse(new TextDecoder().decode(contents));

// The record GNOME keeps for the extension has the same dir, path, uuid and
// metadata; it exists before the extension's modules are imported.
export const Me = Main.extensionManager?.lookup(metadata.uuid) ?? {
    uuid: metadata.uuid,
    dir,
    path: dir.get_path(),
    metadata,
};

// imports.byteArray is gone from ES modules; the two calls the source makes.
export const ByteArray = {
    toString: bytes => new TextDecoder().decode(bytes),
    fromString: text => new TextEncoder().encode(text),
};
"""


def supported_versions():
    data = json.loads(SUPPORT.read_text())
    return [str(v) for v in data["esm_shell_versions"]]


def build(out_root, extra_versions=(), source=SOURCE):
    target = out_root / source.name
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.js", "metadata.json"))
    siblings = {p.stem for p in source.glob("*.js")}
    for path in sorted(source.glob("*.js")):
        module = Module(path.stem, path.read_text(), siblings)
        (target / path.name).write_text(module.build())
    (target / "_esm.js").write_text(ESM_ENV)

    metadata = json.loads((source / "metadata.json").read_text())
    versions = supported_versions()
    for version in extra_versions:
        if version not in versions:
            versions.append(version)
    metadata["shell-version"] = versions
    (target / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    return target


EXPORTED = re.compile(r"^export\s+(?:var|let|const|function\*?|async\s+function|class)\s+([A-Za-z_$][\w$]*)", re.M)
NAMESPACE = re.compile(r"import \* as (__m_\w+) from '\./(\w+)\.js';")


def check(target):
    """Every file parses as a module, every local import exists, and every
    member used through a sibling's namespace is something it exports."""
    failures = 0
    exports = {}
    for path in sorted(target.glob("*.js")):
        exports[path.stem] = set(EXPORTED.findall(path.read_text()))
    parse_dir = Path(tempfile.mkdtemp())
    node = shutil.which("node")
    if not node:
        print("SKIP parsing as ES modules: node is not installed (bootstrap.sh's node stage installs it)")
    for path in sorted(target.glob("*.js")):
        # .mjs: parsed as a module whatever Node's default is.
        copy = parse_dir / (path.stem + ".mjs")
        shutil.copyfile(path, copy)
        result = subprocess.run([node, "--check", str(copy)], capture_output=True, text=True) if node else None
        if result is not None and result.returncode != 0:
            print(f"FAIL {path.name}: does not parse as a module\n{result.stderr.strip()}")
            failures += 1
            continue
        text = path.read_text()
        for alias, module in NAMESPACE.findall(text):
            for member in set(re.findall(rf"\b{alias}\.(\w+)", text)):
                if member not in exports.get(module, ()):
                    print(f"FAIL {path.name}: {module}.js does not export {member}")
                    failures += 1
            # `const X = __m_y;` then X.member
            for local in re.findall(rf"^export const (\w+) = {alias};", text, re.M):
                for member in set(re.findall(rf"(?<![\w.]){local}\.(\w+)", text)):
                    if member not in exports.get(module, ()):
                        print(f"FAIL {path.name}: {local} ({module}.js) has no export {member}")
                        failures += 1
    shutil.rmtree(parse_dir, ignore_errors=True)
    if "export default class" not in (target / "extension.js").read_text():
        print("FAIL extension.js has no default export")
        failures += 1
    count = len(list(target.glob("*.js")))
    print(f"{'OK  ' if not failures else 'FAIL'} GNOME 45+ build: {count} modules, {failures} problem(s)")
    return failures == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="another extension to convert (the nested check's probe)")
    parser.add_argument("--shell-version", action="append", default=[])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        with tempfile.TemporaryDirectory() as tmp:
            target = build(Path(tmp), args.shell_version, args.source.resolve())
            return 0 if check(target) else 1
    target = build(args.out or DEFAULT_OUT, args.shell_version, args.source.resolve())
    ok = check(target)
    print(target)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
