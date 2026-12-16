#!/usr/bin/env python3
"""Push main and an optional release tag to julesbuilds/forkcraft-desktop using .env.local."""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(ROOT, ".env.local")
cfg = {}
if os.path.exists(env_path):
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()

repo = cfg.get("GITHUB_REPO", "julesbuilds/forkcraft-desktop")
token = cfg.get("GITHUB_PUSH_TOKEN", "")
if not token:
    sys.exit("Missing GITHUB_PUSH_TOKEN in .env.local")

refs = sys.argv[1:] or ["main"]
url = f"https://julesbuilds:{token}@github.com/{repo}.git"
res = subprocess.run(["git", "-C", ROOT, "push", url] + refs)
sys.exit(res.returncode)
