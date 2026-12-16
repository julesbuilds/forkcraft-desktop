# ForkCraft — Project Bible (Source of Truth)

> **Read this file FIRST before editing any code in `forkcraft` or `forkcraft-desktop`.**
> Backed up to GitHub (`julesbuilds/forkcraft-desktop/docs/PROJECT_BIBLE.md`).

## 1. Live Production URLs & Repos
- **Production Website:** `https://forkcraft.julesphamilton.com` (Cloudflare Pages project `forkcraft` → `https://forkcraft.pages.dev`)
- **Production D1 Database:** `forkcraft-db`
- **Desktop App Repo & Releases:** `https://github.com/julesbuilds/forkcraft-desktop`
- **Local Project Roots:**
  - Website + Worker: `/Users/juleshamilton/.gemini/antigravity/scratch/forkcraft`
  - Native Desktop App (Tauri v2): `/Users/juleshamilton/.gemini/antigravity/scratch/forkcraft-desktop`
  - User's Real Local Games (**STRICTLY READ-ONLY — NEVER MODIFY OR DELETE**): `/Users/juleshamilton/Documents/Projects/Agentic/Games`

## 2. Hard Non-Negotiable Rules (NEVER VIOLATE)
1. **Never publish a partial Desktop release:** `.github/workflows/release.yml` MUST use `releaseDraft: true` + `publish-release` gate verifying `.app.tar.gz`, `.exe`, AND `.AppImage` all exist before publishing. `check_for_update()` in `lib.rs` MUST verify the current OS's asset exists before returning `update_available: true`.
2. **Never deploy website without `preflight.py` passing:** `deploy_cloudflare.py` automatically runs `preflight.py` before uploading. Never bypass it.
3. **Tauri v2 Remote URL ACL (3-File Rule):** Every new `#[tauri::command]` MUST be added to ALL THREE:
   - `src-tauri/src/lib.rs` (`tauri::generate_handler![...]`)
   - `src-tauri/build.rs` (`AppManifest::new().commands(&[...])`)
   - `src-tauri/capabilities/default.json` (`"allow-<kebab-case>"`)
4. **Never touch user's main Cloudflare account:** Only operate on the dedicated ForkCraft Pages project (`forkcraft`) or the user's siloed `ForkCraft Studio` account.
5. **Coding Agents & Creative Tools roster:**
   - **AI Coding Agents (`INBOUND → Studio`):** `Antigravity (Neon)`, `Grok (xAI)`, `Amazon Ergo`. **Do NOT re-add OpenAI or Claude.**
   - **Creative Tools (`OUTBOUND ↗ Optional`):** `Tripo 3D`, `ElevenLabs`, `Suno`.
6. **Zero Fake Data:** Never seed fake users, fake streams, or fake green `Connected` badges.
7. **Copy & UI invariants:**
   - Step 3 (`Siloed Cloudflare Account`): Keep Option A (`↳ Cloudflare Resources ▾` dropdown with quiet gray `✓ Deployed`, `✓ Live`, `✓ Synced`).
   - Never display `"$0 · No Card"` copy.
   - Never delete a game without the Danger Zone confirmation modal (`confirm-delete-game`).
   - Never call a stitched screenshot slideshow a "video demo".

## 3. Exact Frontend State Contract (`public/js/app.js`)
> **Do NOT invent property names — use these exact keys:**
- `ui.view`: `"home"` | `"games"` | `"game-detail"` | `"branches"` | `"agents"` | `"live-studio"` | `"avatar"` | `"spaces"` | `"profile"` | `"admin"` | `"creator-profile"` | `"history"` | `"following"` | `"my-projects"`
- `ui.activeGameId`: string (the currently selected game's `id` — **NEVER** `ui.selectedGameId`)
- `ui.activeGameTab`: `"play"` | `"cocode"` | `"files"` | `"branches"` | `"mrs"` | `"versions"` (**NEVER** `"overview"` — the Overview & Fork tab's internal key is `"play"`)
- `ui.activeBranchId`: string | null
- `ui.modal`: string | null (`"smart-upload"`, `"cloudflare-connect"`, `"confirm-delete-game"`, `"agent-connect"`, `"tool-connect"`, `"command-palette"`, etc.)
- **Tauri Invoke Helper:** Always import `getTauriInvoke()` from `public/js/store.js` (returns `window.__TAURI__?.core?.invoke || window.__TAURI_INTERNALS__?.invoke || null`). Never call an undefined helper.
- **Cache Busting:** Whenever JS files change, bump `?v=<N>` in `public/index.html` and matching imports in `public/js/app.js`.

## 4. Intentionally Removed Features (Keep Deleted Unless Requested)
- `Modpacks`, `Mod Jams`, `Collab Board` (removed from sidebar & active UI)
- `Create Starter Sandbox` button/flow (removed from Home, Games, Profile)
- `OpenAI` and `Claude` cards (removed from Agent API)
- `ForkCraft Desktop` duplicate nav item under `Studio & Agents`

## 5. Core API Routes (`worker/_worker.js`)
- `GET /api/state` · `POST /api/state` — User/global app state & 5 real games
- `GET /api/live-now` · `POST /api/v1/live-now/heartbeat` — Twitch-style live directory
- `POST /api/squad/room/:code/(join|signal|poll)` — WebRTC signaling (squad chat + 1-to-many gameplay broadcast `LIVE-<slug>`)
- `GET /api/users/public` — Public creator directory for `⌘K` search & Follow
- `GET /api/v1/openapi.json` · `POST /api/v1/handshake` · `GET /api/v1/recipes` — Agent API & verified 3-state handshake
- `POST /api/v1/collab/:gameId/(lock|unlock|commit|files)` — Live Co-Coding Zone Locks (`423`) & Atomic Revisions (`409`)
- `POST /api/v1/stream/events` — Optional live agent/Tripo prompt feed
- `POST /api/cloudflare/provision-relay` · `GET /api/cloudflare/health` — User Cloudflare Pages + `/api/relay` provisioning

## 6. Deployment & Release Commands
- **Website (runs `preflight.py` automatically):**
  `python3 /Users/juleshamilton/.gemini/antigravity/scratch/forkcraft/deploy_cloudflare.py deploy`
- **Desktop App (only tag when macOS + Windows + Linux are ready to build):**
  `python3 /Users/juleshamilton/.gemini/antigravity/scratch/forkcraft-desktop/push_release.py vX.Y.Z`
