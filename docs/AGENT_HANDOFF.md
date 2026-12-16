# ForkCraft — Live Agent Handoff Log

> Append a short entry at the end of every coding session so your co-founder's agent immediately knows what changed, what branch is active, and what to test next.

## 2026-12-16 — Architecture Hardening & Code Audit (`v56` / Desktop `v0.2.5`)
- **Live Production:** `https://forkcraft.julesphamilton.com` (`v56`)
- **Desktop Latest:** `v0.2.5` (all 5 OS assets verified; broken partial `v0.2.6`/`v0.2.7` releases removed; `.github/workflows/release.yml` locked to `releaseDraft: true` + all-OS asset gate; `check_for_update()` now verifies OS asset exists before advertising updates).
- **Guardrails Added:**
  - `PROJECT_BIBLE.md` (source of truth for state keys, API routes, Tauri ACL 3-file rule, deleted features).
  - `COFOUNDER_HANDOFF.md` (2-founder GitHub branch/PR + Cloudflare Preview URL + dual-agent workflow).
  - `preflight.py` (auto-runs inside `deploy_cloudflare.py` to block broken JS imports, undefined helpers, or state-key typos).
- **Next Suggested Features:**
  - Test live gameplay broadcast (`▶ Play in Godot` → `📡 Broadcast in Browser ↗` → `📡 Pick Godot Window & Go Live`).
  - Optional: Publish `American Venom`'s existing `v0.12.1 - Web Build` to Cloudflare Pages for instant in-browser play.
