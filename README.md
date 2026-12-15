# ForkCraft Desktop (Tauri v2)

Lightweight (~8 MB) macOS & Windows companion app for **ForkCraft** (`https://forkcraft.julesphamilton.com`).

## Security & Per-User Isolation
- Ships with **zero hardcoded user credentials, tokens, or sessions**.
- Every user signs in with **their own GitHub account** via `https://forkcraft.julesphamilton.com/api/github/login`.
- Founder/admin privileges are enforced 100% server-side in Cloudflare D1 — downloading ForkCraft Desktop never grants another user's admin access.

## What It Does Automatically
- **Auto-creates `~/Games/ForkCraft`** on first launch and writes `forkcraft-workspace.json` strictly for the signed-in user.
- **Auto-detects installed engines & exact versions**: Godot, Blender, Unreal Engine, Unity, Recoil Engine (Beyond All Reason), Bevy (Rust), and LÖVE.
- **Auto-updates via GitHub Releases**: Checks `releases/latest/download/latest.json` on launch and prompts for 1-click signed updates.

## Publishing a Release (Mac + Windows automatically in the cloud)
1. Push this folder to `https://github.com/julesbuilds/forkcraft-desktop`.
2. Generate a Tauri updater keypair once (`npx @tauri-apps/cli signer generate -w ~/.tauri/forkcraft.key`):
   - Paste the **public key** into `src-tauri/tauri.conf.json` → `plugins.updater.pubkey`.
   - Save the **private key** as a GitHub Actions secret named `TAURI_SIGNING_PRIVATE_KEY` (and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` if set).
3. Tag & push a release:
   ```bash
   git tag v0.1.0
   git push origin v0.1.0
   ```
   GitHub Actions compiles macOS (Apple Silicon + Intel) and Windows installers and publishes `latest.json` automatically!
