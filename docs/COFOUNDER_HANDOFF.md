# ForkCraft — Co-Founder & Dual-Agent Handoff Guide

This guide explains how **two co-founders** (and **two AI agents**) can build ForkCraft simultaneously without ever losing work, breaking production, or stepping on each other's toes.

---

## 1. How GitHub Works & Why You Never Have to Worry About Losing Work
- **Nothing in Git is ever truly lost:** Every commit is a permanent snapshot with a unique ID. Even if someone makes 10 messy versions, deletes files, and pushes a broken experiment, returning to the exact state before they touched anything is **one command** (`git revert` or `git checkout <tag>`).
- **Safe Checkpoint Tags:** Before handing off to your co-founder, tag a golden checkpoint:
  ```bash
  git tag stable-before-handoff && git push origin stable-before-handoff
  ```
  You can jump back to `stable-before-handoff` anytime in 2 seconds.
- **How AI Agents Push to GitHub:** Agents don't need your GitHub password or browser login. They use a **repo-scoped Fine-Grained Personal Access Token** stored in a gitignored `.env.local` file (never committed to GitHub). You can revoke or rotate that token in 1 click on GitHub anytime.

## 2. How Two Co-Founders Work Simultaneously Without Breaking Anything

### Rule A: Protect `main` (Production) — Work on Feature Branches
Never code directly on `main`. Each founder (and their agent) creates a named branch for every experiment or feature:
```bash
# Jules working on OBS overlays:
git checkout -b jules/obs-overlays

# Co-founder working on creator tipping:
git checkout -b cofounder/creator-tipping
```
- **Love the experiment?** Open a **Pull Request (PR)** on GitHub → review the diff + live Preview URL → click **Merge into `main`**.
- **Hate the experiment?** Click **Close PR & Delete Branch**. `main` was never touched!

### Rule B: Cloudflare Access (Preview URLs vs. Production)
You have two clean options for Cloudflare:
1. **Recommended (Safest & Zero Risk):** Connect the GitHub repo directly to **Cloudflare Pages** (in your Cloudflare Dashboard → Pages → `forkcraft` → Settings → Git).
   - Every time your co-founder pushes a branch (`cofounder/creator-tipping`), Cloudflare **automatically builds a private Preview URL** (`https://cofounder-creator-tipping.forkcraft.pages.dev`) so you can both click around and test it live **without touching `forkcraft.julesphamilton.com`**!
   - Only merging into `main` updates production (`forkcraft.julesphamilton.com`).
   - Your co-founder **does NOT even need Cloudflare admin credentials** to get live preview deployments!
2. **Optional (If they need D1 / Worker logs):** Invite them as a **Cloudflare Account Member** (scoped to the ForkCraft account only — never your personal account).

## 3. How Your Two AI Agents Communicate & Stay in Sync
Agents shouldn't rely on chat memory — they should share **3 lightweight Markdown files** committed right inside the repo:

1. **`PROJECT_BIBLE.md`** (The Laws & Contracts)
   - Exact state keys (`ui.activeGameId`, `ui.activeGameTab`), API routes, Tauri ACL rules, and deleted features.
   - Both agents read this at the start of every task so neither breaks the other's contracts.
2. **`AGENT_HANDOFF.md`** (Live Scratchpad / Baton Pass)
   - Whenever you finish a session, your agent appends a 5-line entry:
     - What branch was merged / is open
     - What files were touched
     - Any new API routes or D1 columns added
     - What to test next
   - When your co-founder starts their agent, they simply say: *"Pull `main`, read `PROJECT_BIBLE.md` and `AGENT_HANDOFF.md`, and branch off for `<feature>`."*
3. **`preflight.py`** (Automated Gatekeeper)
   - Runs before every deploy and PR merge to catch JS syntax errors, undefined functions, broken `?v=` cache busters, and mismatched state keys automatically.

## 4. 5-Minute Onboarding Checklist for Your Co-Founder
1. **GitHub:** Add your co-founder as a **Collaborator** on the repo(s) (`Settings → Collaborators → Add people`).
2. **Branch Protection:** In GitHub `Settings → Branches → Add branch protection rule` for `main` → check **"Require a pull request before merging"**.
3. **Clone Locally:**
   ```bash
   git clone https://github.com/julesbuilds/<repo>.git
   cd <repo>
   ```
4. **First Prompt to Their Agent:**
   > *"Read `PROJECT_BIBLE.md` and `COFOUNDER_HANDOFF.md`. Create a new branch `cofounder/<feature-name>` from `main`, run `python3 preflight.py` before every commit, and never push directly to `main`."*
