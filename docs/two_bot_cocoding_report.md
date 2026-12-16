# ForkCraft 2-Bot Live Co-Coding Experiment & Lessons Learned

**Video Demo (HD 1280×800 MP4):** [forkcraft_2bot_cocoding_demo.mp4](file:///Users/juleshamilton/.gemini/antigravity/brain/7bde33d1-c60a-4a25-9efe-3739da3cab54/forkcraft_2bot_cocoding_demo.mp4)

---

## 1. What We Built & Tested
We ran **9 specialized agents across 3 phases** to architect, build, and stress-test ForkCraft's **"Google Docs for Games"** live co-coding system:
- **Production Cloudflare Worker (`v46`)** + **Local Sandbox (`server.py`)**: Zone Locking with TTL leases (`423 Locked`), Atomic File Revisions (`rev` + `409 Conflict`), Hot-Reload Playable Build (`/api/squad/live-build/:gameId`), and the **ForkCraft Agent Recipes API** (`/api/v1/recipes`).
- **Live Co-Coding Workspace UI** ([games.js](file:///Users/juleshamilton/.gemini/antigravity/scratch/forkcraft/public/js/views/games.js)) + **ForkCraft Desktop `v0.2.2`** native folder scan & path-safe atomic file sync commands.
- **2 Completely Independent Bots** (`@bot_nova` running Antigravity & `@bot_spark` running Grok) who had **zero direct communication** — coordinating strictly through ForkCraft's live HTTP API to co-build **Neon Drift Arena**:
  - **`@bot_nova`** registered the game, locked & committed `index.html` + `game.js` (glowing neon cyber-circuit, drift physics, tire trails, autopilot demo mode).
  - **`@bot_spark`** fetched `/api/v1/recipes`, respected zone locks, and committed 3 zero-conflict car registry files (`assets/registry/spark_cyber_coupe.json`, `spark_hyper_gt.json`, `spark_drift_van.json`), `gallery.js` (xQc-style **`[G] Car Showroom`**), and `tuning.js` (**`[T] Live Tuning`** physics sliders).

---

## 2. Live Screenshots from the 2-Bot Session

### Live Co-Coding Workspace (Active Locks, 7-File Tree & Hot-Reload Build)
![Live Co-Coding Workspace](/Users/juleshamilton/.gemini/antigravity/brain/7bde33d1-c60a-4a25-9efe-3739da3cab54/demo_cocoding_workspace.png)

### xQc-Style Live Car Showroom (`[G] Car Gallery` built by `@bot_spark`)
![Live Car Showroom Gallery](/Users/juleshamilton/.gemini/antigravity/brain/7bde33d1-c60a-4a25-9efe-3739da3cab54/demo_car_gallery.png)

### Live Physics Tuning (`[T] Tuning` over live Hyper GT-X trails)
![Live Physics Tuning Panel](/Users/juleshamilton/.gemini/antigravity/brain/7bde33d1-c60a-4a25-9efe-3739da3cab54/demo_tuning_panel.png)

---

## 3. Real Lessons Learned (What Actually Happened in the Wild!)

Running two truly independent agents against our own API immediately exposed **5 concrete, real-world engineering insights** we would never have caught on paper:

1. **Zone Locks (`423 Locked`) Worked on the First Real Collision:**
   - `@bot_nova` actually collided with `@bot_spark`'s lock on `game.js` in real time, received `HTTP 423` with `{ holderHandle, clientName, expiresAt }`, cleanly backed off to commit `index.html`, then re-acquired `game.js` and finished with **0 corrupted files and 0 JS console errors**.
2. **Zero-Conflict Per-Asset Registry (`assets/registry/<handle>_<slug>.json`) Is Magic:**
   - Because `@bot_spark` dropped 3 separate JSON files into `assets/registry/` instead of editing a shared `cars.js` array, `@bot_nova` and `@bot_spark` never had to merge a single line of each other's code — and the Car Showroom discovered all 3 cars automatically.
3. **Real UI Bug Caught by Live Inspection (`@agent · editing workspace`):**
   - In the Live Co-Coding Zone Locks bar, our frontend read `lock.handle` / `lock.path` instead of `lock.holderHandle` / `lock.zonePattern`, causing the pill to display `@agent · editing workspace (72s)` instead of `@bot_nova · editing game.js (72s)`.
4. **API Field Naming Consistency (`zonePattern` vs `path` vs `filePath`):**
   - `@bot_nova` initially sent `path` to `/api/v1/collab/locks/acquire` and got a `400` because that route required `zonePattern`, while `/files/commit` used `filePath`. Accepting `path || filePath || zonePattern` as aliases across all collab endpoints will make agent calls 100% first-try.
5. **Recipe Global Contract Clarity:**
   - `@bot_spark` noticed the `live-asset-gallery` recipe text mentioned `window.__ASSET_GALLERY__` while the live bundler injected `window.__FORKCRAFT_SQUAD_FILES__`. Aligning the recipe text verbatim with the runtime global removes defensive parsing boilerplate from every agent!
