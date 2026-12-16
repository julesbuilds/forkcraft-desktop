#!/usr/bin/env python3
"""Deletes broken partial GitHub Releases (v0.2.6, v0.2.7) so v0.2.5 (all 5 assets) is latest again."""
import json, os, sys, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(ROOT, ".env.local")
cfg = {}
with open(env_path) as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()

repo = cfg.get("GITHUB_REPO", "julesbuilds/forkcraft-desktop")
token = cfg.get("GITHUB_PUSH_TOKEN", "")
if not token:
    sys.exit("Missing GITHUB_PUSH_TOKEN")

headers = {
    "Authorization": f"Bearer {token}",
    "Accept": "application/vnd.github+json",
    "User-Agent": "forkcraft-release-cleaner",
}

def gh(method, path):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}{path}", method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read().decode("utf-8", errors="replace")
            return r.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        return e.code, {}

for tag in ["v0.2.6", "v0.2.7"]:
    st, rel = gh("GET", f"/releases/tags/{tag}")
    if st == 200 and rel.get("id"):
        assets = [a["name"] for a in rel.get("assets", [])]
        has_mac = any(n.endswith(".app.tar.gz") for n in assets)
        if not has_mac:
            dst, _ = gh("DELETE", f"/releases/{rel['id']}")
            print(f"Deleted incomplete release {tag} (id={rel['id']}, status={dst}, assets={assets})")
        else:
            print(f"Kept {tag} (has macOS asset)")
    else:
        print(f"Release {tag} not found (status={st})")

st, latest = gh("GET", "/releases/latest")
print("Current /releases/latest:", latest.get("tag_name"), "assets:", [a["name"] for a in latest.get("assets", [])])
