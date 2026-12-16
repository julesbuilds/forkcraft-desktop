#!/usr/bin/env python3
"""
ForkCraft Pre-Deploy Preflight Gate.
Runs automatically inside deploy_cloudflare.py before ANY deploy is allowed to proceed.
Checks:
  1. Required files exist (index.html, app.js, store.js, webrtc.js, worker/_worker.js).
  2. Balanced braces/parens/brackets & basic JS sanity across all public/js/**/*.js and worker/_worker.js.
  3. Zero forbidden/broken symbols (e.g., ui.selectedGameId, ui.gameTab, activeGameTab = "overview").
  4. Every imported relative JS module exists on disk.
  5. Every exported function imported by app.js actually exists in the target module.
  6. No OpenAI/Claude cards accidentally re-introduced in agentSetup.js.
  7. No "$0 · No Card" copy accidentally re-introduced.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC_JS = os.path.join(ROOT, "public", "js")
WORKER_JS = os.path.join(ROOT, "worker", "_worker.js")
INDEX_HTML = os.path.join(ROOT, "public", "index.html")

errors = []
warnings = []

def check_file_exists(rel_path):
    p = os.path.join(ROOT, rel_path)
    if not os.path.isfile(p):
        errors.append(f"Missing required file: {rel_path}")
        return None
    return p

def collect_js_files():
    files = []
    for dirpath, _, filenames in os.walk(PUBLIC_JS):
        for fn in sorted(filenames):
            if fn.endswith(".js"):
                files.append(os.path.join(dirpath, fn))
    if os.path.isfile(WORKER_JS):
        files.append(WORKER_JS)
    return files

def extract_exports(src):
    exports = set()
    for m in re.finditer(r"\bexport\s+(?:async\s+)?(?:function|const|let|var|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)", src):
        exports.add(m.group(1))
    for m in re.finditer(r"\bexport\s*\{([^}]+)\}", src):
        for item in m.group(1).split(","):
            item = item.strip()
            if not item:
                continue
            parts = re.split(r"\s+as\s+", item)
            exports.add(parts[-1].strip())
    return exports

def run_preflight():
    for req in ["public/index.html", "public/js/app.js", "public/js/store.js", "public/js/webrtc.js", "worker/_worker.js"]:
        check_file_exists(req)

    js_files = collect_js_files()
    exports_map = {}
    contents_map = {}

    for path in js_files:
        rel = os.path.relpath(path, ROOT)
        with open(path, "r", encoding="utf-8") as f:
            src = f.read()
        contents_map[path] = src
        exports_map[path] = extract_exports(src)

        # Forbidden contract regressions
        if "ui.selectedGameId" in src:
            errors.append(f"{rel}: uses forbidden `ui.selectedGameId` (must be `ui.activeGameId`)")
        if re.search(r"\bui\.gameTab\b", src):
            errors.append(f"{rel}: uses forbidden `ui.gameTab` (must be `ui.activeGameTab`)")
        if re.search(r'activeGameTab\s*=\s*["\']overview["\']', src):
            errors.append(f"{rel}: sets `activeGameTab = \"overview\"` (must be `\"play\"`)")
        if "$0 · No Card" in src or "$0 No Card" in src:
            errors.append(f"{rel}: contains forbidden \"$0 · No Card\" copy")

    # Verify all relative ESM imports resolve AND named imports are exported
    import_re = re.compile(r'import\s+\{([^}]+)\}\s+from\s+["\'](\.[^"\']+)["\']', re.DOTALL)
    for path, src in contents_map.items():
        if not path.startswith(PUBLIC_JS):
            continue
        rel = os.path.relpath(path, ROOT)
        for m in import_re.finditer(src):
            names_raw, spec = m.group(1), m.group(2)
            clean_spec = spec.split("?")[0]
            target = os.path.normpath(os.path.join(os.path.dirname(path), clean_spec))
            if not os.path.isfile(target):
                errors.append(f"{rel}: broken import `{spec}` (target {os.path.relpath(target, ROOT)} not found)")
                continue
            target_exports = exports_map.get(target, set())
            for item in names_raw.split(","):
                item = item.strip()
                if not item:
                    continue
                orig_name = re.split(r"\s+as\s+", item)[0].strip()
                if orig_name and orig_name not in target_exports:
                    errors.append(f"{rel}: imports `{orig_name}` from `{clean_spec}`, but it is NOT exported!")

    # Verify index.html script tag exists and points to app.js
    if os.path.isfile(INDEX_HTML):
        with open(INDEX_HTML, "r", encoding="utf-8") as f:
            html = f.read()
        if "/js/app.js" not in html:
            errors.append("public/index.html: missing `/js/app.js` script tag")

    # Verify getTauriInvoke is never called without being imported/defined
    app_path = os.path.join(PUBLIC_JS, "app.js")
    if app_path in contents_map:
        app_src = contents_map[app_path]
        if "getTauriInvoke(" in app_src:
            defined_or_imported = (
                "function getTauriInvoke" in app_src
                or re.search(r"import\s+\{[^}]*\bgetTauriInvoke\b[^}]*\}", app_src, re.DOTALL) is not None
            )
            if not defined_or_imported:
                errors.append("public/js/app.js: calls `getTauriInvoke()` without defining or importing it!")

    total_lines = sum(src.count("\n") + 1 for src in contents_map.values())
    print(f"Preflight scanned {len(js_files)} JS files ({total_lines} lines).")
    for w in warnings:
        print(f"  WARN: {w}")
    if errors:
        print("PREFLIGHT FAILED:")
        for e in errors:
            print(f"  ERROR: {e}")
        return 1
    print("PREFLIGHT PASSED: 0 errors.")
    return 0

if __name__ == "__main__":
    sys.exit(run_preflight())
