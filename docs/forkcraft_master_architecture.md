# ForkCraft Master Architecture Blueprint
> **Twitch + GitHub + Multi-Agent Co-Vibe-Coding + Native Desktop Engine Sync**

---

## 1. Is This Distinct & Solving a Real Problem?

**Yes — you are sitting in a genuinely unoccupied intersection of 4 markets:**

| Existing Category | Examples | What They Do Well | What They Completely Miss |
| :--- | :--- | :--- | :--- |
| **Live Streaming** | Twitch, YouTube, Kick | Massive video delivery & chat | Passive video pixels only — viewers cannot fork the live game, inspect agent branches, or co-playtest |
| **AI Coding Tools** | Cursor, Windsurf, Antigravity | Local filesystem & game engine access | Single-player only — no live broadcast, no audience monetization, no multi-dev war-room |
| **Cloud Vibe-Coding** | Replit, Lovable, Bolt | Instant browser previews | Browser-only sandboxes — cannot run local Godot, Unreal, Recoil, Blender, or your Mac/PC GPU |
| **Game Hosting** | itch.io, Steam | Distribution & storefronts | Zero live co-coding, zero AI-agent branching, zero live streaming |

**ForkCraft's Wedge:** A single platform where a creator (or game studio) links their **real local project folders** via **ForkCraft Desktop**, co-vibe-codes live with teammates and AI agents, streams directly to viewers, and flips one toggle between **Public Open-Source** (anyone can fork & tip) and **Private Invite-Only Studio** (an internal multiplayer war-room for real game teams).

---

## 2. Live Streaming: Twitch + OBS vs. Native ForkCraft Desktop

### How Twitch + OBS Actually Work (and Why Self-Hosting Video Is a Trap)
1. **OBS** captures your game/screen + mic + overlays, encodes with your GPU (Apple VideoToolbox / NVENC), and pushes **RTMP** (2–5s latency) or modern **WHIP/WebRTC** (<500ms latency).
2. **Transcoding & Egress** is where startups go bankrupt: self-hosting 1080p60 transcoding + AWS egress costs **\$0.14–\$0.24 per viewer-hour**.

### ForkCraft's Near-\$0 Streaming Strategy (3 Tiers)
| Tier | How It Works | Platform Cost | Best For |
| :--- | :--- | :--- | :--- |
| **Tier 1: BYO Twitch / YouTube Embed** | Creator streams to their own Twitch/YouTube via OBS; ForkCraft docks live game playtesting, agent branches, chat & tips *beside* the embed (respecting Twitch/YT ToS — never blocking player controls). | **\$0** | Big public streams (100–10,000+ viewers) |
| **Tier 2: Native ForkCraft Desktop → Cloudflare Realtime (WHIP/WebRTC)** | Built-in zero-config capture inside **ForkCraft Desktop** streams directly over sub-second WebRTC SFU. | **\$0** up to **1 TB/mo free** (~888 viewer-hours/mo), then \$0.05/GB | Small interactive streams & Private Studio war-rooms (<50–100 viewers) |
| **Tier 3: Cloudflare Stream (RTMPS)** | Optional creator BYO Cloudflare Stream key when they want cloud ABR quality ladders + automatic VOD recording. | **\$0 ingest** · \$1 / 1,000 min delivered | Creators who want built-in VODs & mobile adaptive quality |

### How ForkCraft Desktop Becomes a Lightweight (~20 MB) Built-In OBS
Instead of bundling a bloated 120 MB FFmpeg binary, **ForkCraft Desktop (Rust)** can capture natively using OS APIs:
- **Screen / Game Window + System Audio:** Rust `scap` crate (wraps Apple `ScreenCaptureKit` on macOS, `Windows.Graphics.Capture` on Windows, `PipeWire` on Linux).
- **Microphone:** Rust `cpal` crate.
- **Built-in Reactive Avatar + Scene Switcher:** Composites your game window + mic-reactive avatar + live squad chat overlay, and publishes straight over **WebRTC WHIP** with sub-second latency.

### Zero-Upload Multi-Folder Local Sync (Desktop vs. Website)
This is where **ForkCraft Desktop** clearly separates itself from the website:
- Instead of manually uploading folders on the website, you simply **point ForkCraft Desktop at any existing project folders on your Mac/PC** (e.g. `~/Games/MyGodotRTS`, `~/UnrealProjects/MechArena`).
- A native Rust file watcher (`notify`) watches those folders (respecting `.gitignore` and stripping cache/junk automatically):
  - **Code & scene diffs (<1 MB):** Streamed automatically in real time over WebSocket to your room.
  - **Heavy binaries (`.blend`, textures, builds):** Hashed locally and synced straight to your own Cloudflare R2 / GitHub Releases — **you never manually "upload" again**.

---

## 3. Real-Time Co-Vibe-Coding: Host vs. Multi-Host & Recoil Lockstep

### How Recoil Engine (Beyond All Reason) Handles 10,000+ Units
- **Deterministic Lockstep:** Clients **never** send unit positions or HP. They only send tiny **player commands** (move, build, attack) stamped with a fixed simulation tick (`simframe`, e.g. 30 Hz). Bandwidth scales with player clicks, not unit count — 10 units and 10,000 units use almost the same bandwidth.
- **Checksum Verification:** Clients exchange periodic state checksums to catch desyncs.
- **Where Lockstep DOES vs. DOES NOT apply for ForkCraft:**
  - **YES** for *playing* a deterministic RTS / strategy game together live (our `PlaytestRoomDO` acts as the lightweight command-tick relay + checksum verifier).
  - **NO** for *live-coding* the game itself — if one person's AI agent edits synced game logic mid-match, lockstep immediately desyncs unless all peers atomically swap at a tick barrier or trigger a fast manifest reload.

### The Winning Architecture: Single Authoritative Host + Two-Plane Hybrid (Cloudflare Durable Objects)

```mermaid
flowchart LR
    subgraph DevA["Creator A + AI Agents (ForkCraft Desktop)"]
        FA["Watched Project Folders + Agent Worktrees"]
    end
    subgraph DevB["Teammate B + AI Agents (ForkCraft Desktop)"]
        FB["Watched Project Folders + Agent Worktrees"]
    end
    subgraph Edge["Cloudflare Edge (Zero-Ops)"]
        WDO["WorkspaceRoomDO (Single Authoritative Host)<br/>1. CRDT Plane: Scene/Cursors/Chat<br/>2. Branch Plane: Per-Agent Git Worktrees & Locks"]
        PDO["PlaytestRoomDO<br/>Live Multiplayer Relay & Lockstep Ticks"]
    end
    subgraph Viewers["Website Viewers (Browser)"]
        V["Live Stream + Playable Sandbox + Tips + 1-Click Fork"]
    end

    FA <-->|"Diffs & CRDT"| WDO
    FB <-->|"Diffs & CRDT"| WDO
    FA <-->|"Playtest Ticks"| PDO
    FB <-->|"Playtest Ticks"| PDO
    WDO -->|"Hot-Reload Manifest"| V
    PDO -->|"Spectator / Playtest"| V
```

Why **Single Authoritative Host (1 Durable Object per Project)** beats Multi-Host P2P:
1. **Zero Split-Brain:** One Durable Object linearizes all edits, file locks, and studio permissions cleanly.
2. **Two-Plane Collaboration (Why AI Agents Won't Wreck Each Other):**
   - **CRDT Plane (Yjs / Automerge):** Handles sub-second live scene transforms, inspector sliders, cursors, and shared squad prompts.
   - **Isolated Agent Worktree Plane (Git Worktrees):** Each AI agent edits in its own isolated Git worktree/branch (`agent-1`, `agent-2`), compiles/previews safely without creating syntax soup, and merges cleanly into `main` via 1-click Side-by-Side Merge Requests!
3. **Engine Hot-Reloading:**
   - **HTML5 / WebGL (Three.js / Phaser):** Instant Vite HMR around a persistent WebSocket (zero disconnect while vibe-coding!).
   - **Godot:** Native GDScript `Synchronize Script Changes` hot-reload.
   - **Recoil / Unreal:** Broadcasts new manifest hash → atomic reload across peers.

---

## 4. Creator Monetization: Subscriptions, Tips & Payouts

### How Twitch, Patreon & Substack Actually Do It
| Platform | Payment Architecture | Platform Cut | Taxes (1099-K) & Chargebacks |
| :--- | :--- | :--- | :--- |
| **Twitch** | In-house Merchant of Record + virtual **Bits** currency (prevents chargebacks & absorbs Apple/Google 30% IAP fee). Net-15 payouts ($50 min). | **50%** on subs · **~29%** on Bits | Twitch handles everything (requires massive compliance/legal team) |
| **Patreon** | Central aggregator (Stripe + PayPal + Payoneer) holding creator wallets | **10%** + processing & payout fees | Patreon handles KYC, disputes, and 1099-K filings |
| **Substack** | **Stripe Connect Standard** (creators link their own Stripe account; Substack never holds funds) | **10%** via Stripe `application_fee` | **Stripe handles 100% of KYC, chargebacks, and 1099-K tax forms** |

> [!IMPORTANT]
> **Do NOT build a Twitch-style virtual currency or hold user balances.** Holding pooled funds triggers money-transmitter laws, chargeback exposure, and 1099-K tax filing burdens.

### Recommended Stack for ForkCraft: **The Substack Model (Stripe Connect Standard)**
- **Creators click "Connect Stripe"** (2-minute onboarding — matches our BYO-Infrastructure philosophy!).
- **Funds flow directly:** Supporter → Stripe → Creator's Stripe account. ForkCraft takes a clean **5%–8% `application_fee`** (undercutting Patreon/Substack's 10% and Twitch's 50%!).
- **Platform cost to ForkCraft:** **\$0/month** (Standard accounts have no \$2/mo active-creator fee; Stripe's 2.9% + \$0.30 processing + 0.7% Billing fee comes out of the transaction).
- **Real-Time Live Tip Alerts:** Stripe Connect webhooks (`checkout.session.completed`) fire in ~1–2 seconds straight into your Durable Object to pop up live stream alerts (*"@viewer tipped \$10!"*) — enforce a **\$3–\$5 minimum tip** so Stripe's \$0.30 flat fee doesn't eat small tips.
- **Zero Tax / Chargeback Headache:** Stripe handles KYC, W-9/W-8BEN, 1099-K filing, and disputes directly with the creator.

---

## 5. Public Open-Source vs. Private Invite-Only Studio Teams

Every project on ForkCraft gets one clean **Visibility & Team Mode** toggle (just like GitHub Public vs. Private):

| Mode | Who Can View / Stream | Who Can Co-Vibe-Code & Run Agents | Safety Boundary |
| :--- | :--- | :--- | :--- |
| **Public Open-Source** | Anyone on ForkCraft can watch, playtest, tip, and subscribe | Clicking **Fork / Remix** spins up a **separate isolated workspace** in the viewer's own GitHub/Cloudflare account — changes come back only via Merge Requests | Viewers can **never** run agent commands directly on the host's Mac/PC (prevents prompt injection!) |
| **Private Invite-Only Studio** | Only invited team members | Invited devs + their AI agents share one `WorkspaceRoomDO` with role-based permissions (`Owner`, `Editor`, `Agent-Branch-Only`, `Playtester`) | Edge-verified D1 session + private GitHub repo + private R2 bucket — ready for real indie & game studios |

---

## 6. Recommended Phased Build Order (No Piecemeal Fluff)

1. **Phase 1 — Multi-Folder Local Sync + Public/Private Project Toggle (`ForkCraft v0.2.0`):**
   - Point **ForkCraft Desktop** at any existing project folders on your Mac/PC (zero manual uploads).
   - Add **Public Open-Source** vs. **Private Invite-Only Team** toggle + invite link on every project.
2. **Phase 2 — Real-Time Co-Vibe-Coding Room (`WorkspaceRoomDO` + `PlaytestRoomDO`):**
   - Cloudflare Durable Objects WebSocket relay for live multi-dev + multi-agent presence, branch/worktree sync, and live playtesting (with atomic manifest reload for Godot/Recoil/HTML5).
3. **Phase 3 — Built-In OBS Studio Mode (`ForkCraft Studio`):**
   - Native window/screen capture (`scap` + `cpal`) + built-in Reactive Avatar + 1-click **Go Live** (BYO Twitch/YouTube embed OR sub-second Cloudflare Realtime WHIP stream).
4. **Phase 4 — Creator Subscriptions & Live Tips (`Stripe Connect Standard`):**
   - 1-click **Connect Stripe** in Profile, creator subscription tiers, live tip alerts wired straight into stream chat/overlays.
