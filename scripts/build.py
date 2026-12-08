#!/usr/bin/env python3
"""Validate a codebase-explainer report.json and render it into one self-contained HTML file.

Usage: python3 build.py report.json out.html [--root REPO_DIR]
Exit 1 with a list of problems if the JSON breaks the contract; nothing is written then.
With --root, every cited file in a `source` must exist under REPO_DIR (suffix match).
"""
import json
import os
import re
import sys
from pathlib import Path

KINDS = {"entry", "step", "check", "store", "external", "end"}
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "template.html"


def need(obj, key, where, errs, typ=str):
    v = obj.get(key) if isinstance(obj, dict) else None
    if v is None or (typ is str and not str(v).strip()) or (typ is list and not v):
        errs.append(f"{where}: missing '{key}'")
        return None
    if not isinstance(v, typ):
        errs.append(f"{where}: '{key}' must be {typ.__name__}")
        return None
    return v


def has_source(item):
    s = item.get("source")
    return bool(s) and (isinstance(s, str) or (isinstance(s, list) and all(isinstance(x, str) and x for x in s)))


def check_steps(steps, where, errs, depth, counts, minimum=2):
    if not isinstance(steps, list) or len(steps) < minimum:
        errs.append(f"{where}: needs at least {minimum} step(s)")
        return
    for i, s in enumerate(steps):
        w = f"{where}.steps[{i}]"
        need(s, "label", w, errs)
        if s.get("kind", "step") not in KINDS:
            errs.append(f"{w}: kind must be one of {sorted(KINDS)}")
        if not has_source(s):
            errs.append(f"{w}: missing 'source' (file or file:symbol the step comes from)")
        if s.get("children"):
            counts["expandable"] += 1
            counts["max_depth"] = max(counts["max_depth"], depth + 1)
            check_steps(s["children"], f"{w}.children", errs, depth + 1, counts)
        for j, b in enumerate(s.get("branches") or []):
            need(b, "when", f"{w}.branches[{j}]", errs)
            counts["max_depth"] = max(counts["max_depth"], depth + 1)
            check_steps(b.get("steps"), f"{w}.branches[{j}]", errs, depth + 1, counts, minimum=1)
        if s.get("branches") and i != len(steps) - 1:
            errs.append(f"{w}: a step with 'branches' must be the last step of its list (paths do not merge)")


def empty_strings(node, where, errs):
    if isinstance(node, dict):
        for k, v in node.items():
            empty_strings(v, f"{where}.{k}", errs)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            empty_strings(v, f"{where}[{i}]", errs)
    elif isinstance(node, str) and not node.strip():
        errs.append(f"{where}: empty string (drop the key instead)")


FILEISH = re.compile(r"^[\w./-]+\.[A-Za-z0-9]{1,8}$")


def repo_files(root):
    # Prefer git's view: tracked files only, no build output, no folder-name guessing.
    try:
        import subprocess
        out = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
        if any(out):
            return [x for x in out if x]
    except (OSError, subprocess.CalledProcessError):
        pass
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in {".git", ".claude", "node_modules", "target", ".venv"}]
        out += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in files]
    return out


def check_citations(node, where, files, errs):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "source":
                for s in [v] if isinstance(v, str) else v:
                    f = s.split(":", 1)[0].strip()
                    if FILEISH.match(f) and not any(x == f or x.endswith("/" + f) or x.startswith(f + "/") or ("/" + f + "/") in x for x in files):
                        errs.append(f"{where}.source: cited file '{f}' not found under --root")
            else:
                check_citations(v, f"{where}.{k}", files, errs)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            check_citations(v, f"{where}[{i}]", files, errs)


def validate(r):
    errs = []
    empty_strings(r, "root", errs)
    for k in ("title", "scope", "generated"):
        need(r, k, "root", errs)
    p = need(r, "purpose", "root", errs, dict)
    if p:
        need(p, "summary", "purpose", errs)
    caps = need(r, "capabilities", "root", errs, list) or []
    if 0 < len(caps) < 3:
        errs.append("capabilities: list at least 3")
    for i, c in enumerate(caps):
        need(c, "name", f"capabilities[{i}]", errs)
        need(c, "description", f"capabilities[{i}]", errs)
    for key, prefix in (("functional_requirements", "FR-"), ("non_functional_requirements", "NFR-")):
        rows = need(r, key, "root", errs, list) or []
        for i, q in enumerate(rows):
            w = f"{key}[{i}]"
            rid = need(q, "id", w, errs)
            if rid and not rid.startswith(prefix):
                errs.append(f"{w}: id must start with {prefix}")
            need(q, "text", w, errs)
            need(q, "category", w, errs)
            if not has_source(q):
                errs.append(f"{w}: missing 'source' (evidence: file, file:symbol, test name or config key)")
    comps = need(r, "components", "root", errs, list) or []
    for i, c in enumerate(comps):
        for k in ("name", "path", "responsibility"):
            need(c, k, f"components[{i}]", errs)
    names = {c.get("name") for c in comps}
    for i, c in enumerate(comps):
        for d in c.get("depends_on") or []:
            if d not in names:
                errs.append(f"components[{i}].depends_on: '{d}' is not a component name (use the exact name, or list it as a component)")
    gl = need(r, "glossary", "root", errs, list) or []
    for i, g in enumerate(gl):
        need(g, "term", f"glossary[{i}]", errs)
        need(g, "meaning", f"glossary[{i}]", errs)
    flows = need(r, "flows", "root", errs, list) or []
    counts = {"expandable": 0, "max_depth": 0}
    ids = set()
    for i, f in enumerate(flows):
        w = f"flows[{i}]"
        fid = need(f, "id", w, errs)
        if fid in ids:
            errs.append(f"{w}: duplicate id '{fid}'")
        ids.add(fid)
        need(f, "name", w, errs)
        need(f, "summary", w, errs)
        check_steps(f.get("steps"), w, errs, 0, counts)
    if flows and counts["expandable"] == 0:
        errs.append("flows: no step has 'children'; the main flows must expand into sub-flows")
    warns = []
    if flows and not 3 <= len(flows) <= 6:
        warns.append(f"{len(flows)} flows (aim for 3-6; fewer is fine only for a very small scope)")
    for f in flows:
        n = len(f.get("steps") or [])
        if not 3 <= n <= 8:
            warns.append(f"flow '{f.get('id')}' has {n} top-level steps (aim for 3-8)")
    if caps and not 4 <= len(caps) <= 10:
        warns.append(f"{len(caps)} capabilities (aim for 4-10)")
    counts["warns"] = warns
    return errs, counts


def main():
    args = sys.argv[1:]
    root = None
    if "--root" in args:
        i = args.index("--root")
        root = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    sys.argv[1:] = args
    data = json.loads(Path(args[0]).read_text())
    errs, counts = validate(data)
    if root:
        check_citations(data, "root", repo_files(root), errs)
    if errs:
        print(f"{len(errs)} problem(s) in {sys.argv[1]}:", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        sys.exit(1)
    # "</" would close the <script> tag early; "\/" is the same string in JSON
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text().replace("__TITLE__", data["title"].replace("<", "&lt;")).replace("__DATA__", blob)
    Path(sys.argv[2]).write_text(html)
    for w in counts["warns"]:
        print("warning: " + w, file=sys.stderr)
    print(f"wrote {sys.argv[2]}: {len(data['functional_requirements'])} FR, "
          f"{len(data['non_functional_requirements'])} NFR, {len(data['components'])} components, "
          f"{len(data['flows'])} flows, {counts['expandable']} expandable steps, depth {counts['max_depth']}")


if __name__ == "__main__":
    main()
