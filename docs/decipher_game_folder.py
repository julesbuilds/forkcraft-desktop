#!/usr/bin/env python3
"""
ForkCraft Game Folder Decipherer v2.0 (Strictly Read-Only)

Single-pass `os.scandir` archaeological scanner for messy game project folders:
- Prunes bloat directories (.git, .godot, node_modules, .import, Library, Temp,
  Intermediate, DerivedDataCache, .venv, __pycache__, etc.) early with a fast
  size-only walk so even 6.8 GB / 57,000+ file folders scan in <2 seconds.
- Discovers all engine projects, multi-version folders (Versions/, v0.x, v15/*,
  Tower/game, Development/, World/, etc.), backups, exported builds, and empty
  ghost shells.
- Scores and ranks candidates into a clean `candidates[]` list (`recommended: true`
  on #1 + smart runner-up versions with human-friendly labels for UI selection).
- Automatically finds the best cover photo (`recommendedCoverImage`) inside the
  winning active project, skipping tiny <10KB icons and PBR texture maps.

Strictly READ-ONLY on the target folder: never modifies, moves, or deletes any
file inside the scanned directory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "2.0"

BLOAT_DIRS = {
    ".godot",
    "node_modules",
    ".git",
    ".import",
    "__pycache__",
    ".venv",
    "venv",
    "target",
    "Library",
    "Temp",
    "Obj",
    "Intermediate",
    "Saved",
    "Binaries",
    "DerivedDataCache",
    ".next",
    ".nuxt",
    "dist",
}

PRUNEABLE_CACHE_DIRS = {
    ".godot",
    "node_modules",
    ".import",
    "__pycache__",
    ".venv",
    "venv",
    "Library",
    "Temp",
    "Obj",
    "Intermediate",
    "Saved",
    "DerivedDataCache",
}

SOURCE_EXTS = {
    ".gd", ".tscn", ".tres", ".gdshader",
    ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".html", ".css",
    ".cs", ".cpp", ".c", ".h", ".hpp", ".rs", ".lua", ".py",
}

ASSET_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".bmp",
    ".glb", ".gltf", ".fbx", ".obj", ".blend", ".dae",
    ".wav", ".ogg", ".mp3", ".m4a", ".flac",
    ".ttf", ".otf", ".woff", ".woff2",
}

COVER_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

BUILD_ARTIFACT_EXTS = {".pck", ".exe", ".dmg", ".msi", ".apk", ".ipa", ".wasm"}

ARCHIVE_PATH_RE = re.compile(
    r"(^|/|[\s_-])("
    r"archive|archives|backup|backups|bak|old|legacy|deprecated|pre[_-]|code_pre|versions|snapshots|_backup|_archive|_to_delete"
    r")($|/|[\s_-])",
    re.IGNORECASE,
)

BUILD_PATH_RE = re.compile(
    r"(^|/)("
    r"builds|build|exports|export|releases|release|dist"
    r")($|/)",
    re.IGNORECASE,
)

LAB_PATH_RE = re.compile(
    r"(^|/|[\s_-])("
    r"lab|labs|bench|benchmark|test|tests\d*|sandbox|scratch|proto|prototype|prototypes|template|templates|example|examples|demo|minigame"
    r")($|/|[\s_-])",
    re.IGNORECASE,
)

VERSION_DIR_RE = re.compile(r"^(v?\d+(\.\d+)*(\b|[\s_-].*))$", re.IGNORECASE)
VERSION_TOKEN_RE = re.compile(r"\bv?(\d+(?:\.\d+){1,3})\b", re.IGNORECASE)
CANONICAL_ACTIVE_NAMES = {"game", "src", "app", "development", "dev", "project", "client"}

# Cover-photo scoring patterns
PBR_TEXTURE_RE = re.compile(
    r"(^|[_\-\s./])("
    r"normal|nrm|norm|roughness|rough|metallic|metalness|metal|mask|diffuse|albedo|"
    r"bump|specular|spec|emissive|ao|occlusion|height|displacement|disp|orm|lightmap|"
    r"opacity|alpha_mask|uv|wireframe"
    r")([_\-\s.]|$)",
    re.IGNORECASE,
)
TEXTURE_DIR_RE = re.compile(
    r"(^|/)(textures|tex|materials|mats|models|meshes|shaders|normal_maps)(/|$)",
    re.IGNORECASE,
)
SHEET_RE = re.compile(
    r"(^|[_\-\s])(sheet|spritesheet|sprite_sheet|icon_sheet|atlas|tileset|tilemap|font)([_\-\s.]|$)",
    re.IGNORECASE,
)
COVER_TIER1_RE = re.compile(r"(^|[_\-\s/])(cover|banner|capsule|keyart|key_art|hero|boxart)([_\-\s/.]|$)", re.IGNORECASE)
COVER_TIER2_RE = re.compile(r"(^|[_\-\s/])(title|splash|poster|header|promo)([_\-\s/.]|$)", re.IGNORECASE)
COVER_TIER3_RE = re.compile(r"(^|[_\-\s/])(screenshot|screenshots|gameplay|preview)([_\-\s/.]|$)", re.IGNORECASE)
COVER_TIER4_RE = re.compile(r"(^|[_\-\s/])(logo|brand|emblem)([_\-\s/.]|$)", re.IGNORECASE)
COVER_TIER5_RE = re.compile(r"(^|[_\-\s/])(portrait|concept|illustration|artwork)([_\-\s/.]|$)", re.IGNORECASE)
STANDALONE_ICON_RE = re.compile(r"^(app[_-]?icon|game[_-]?icon|icon|favicon)(\.[^.]+)$", re.IGNORECASE)


def fmt_ts(ts: float | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_bytes(num: int) -> str:
    val = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0:
            return f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} PB"


def parse_version_tuple(ver_str: str | None) -> tuple[int, ...]:
    if not ver_str:
        return ()
    nums = re.findall(r"\d+", ver_str)
    return tuple(int(n) for n in nums[:4])


def extract_version_tag(text: str | None) -> tuple[str | None, tuple[int, ...]]:
    if not text:
        return None, ()
    matches = VERSION_TOKEN_RE.findall(text)
    if not matches:
        return None, ()
    best_str = matches[-1]
    return f"v{best_str}", parse_version_tuple(best_str)


SF_DATALESS = 0x40000000  # macOS iCloud evicted/cloud-only file flag


def is_icloud_dataless(filepath: str) -> bool:
    """Return True if a file on macOS is an evicted iCloud placeholder (opening it blocks on network)."""
    try:
        st = os.lstat(filepath)
        return bool(getattr(st, "st_flags", 0) & SF_DATALESS)
    except OSError:
        return False


def parse_godot_project(filepath: str) -> dict[str, Any]:
    info: dict[str, Any] = {
        "engine": "Godot",
        "app_name": None,
        "engine_version": None,
        "renderer": None,
        "main_scene": None,
        "is_marked_not_game": False,
    }
    if is_icloud_dataless(filepath):
        info["app_name"] = os.path.basename(os.path.dirname(filepath))
        info["icloud_dataless"] = True
        return info
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(32768)
    except OSError:
        return info

    if re.search(r"not the game|lab project|benchmark", text, re.IGNORECASE):
        info["is_marked_not_game"] = True

    m_name = re.search(r'^\s*config/name\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if m_name:
        info["app_name"] = m_name.group(1)

    m_scene = re.search(r'^\s*run/main_scene\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if m_scene:
        info["main_scene"] = m_scene.group(1)

    m_feat = re.search(r"^\s*config/features\s*=\s*PackedStringArray\(([^)]+)\)", text, re.MULTILINE)
    if m_feat:
        items = re.findall(r'"([^"]+)"', m_feat.group(1))
        for item in items:
            if re.match(r"^\d+\.\d+", item):
                info["engine_version"] = item
            else:
                info["renderer"] = item

    m_rend = re.search(r'^\s*renderer/rendering_method\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if m_rend and not info["renderer"]:
        info["renderer"] = m_rend.group(1)

    return info


def parse_unity_version(dirpath: str) -> str | None:
    pv = os.path.join(dirpath, "ProjectSettings", "ProjectVersion.txt")
    try:
        with open(pv, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(1024)
        m = re.search(r"m_EditorVersion:\s*([^\s]+)", text)
        return m.group(1) if m else None
    except OSError:
        return None


def parse_web_project(dirpath: str) -> dict[str, Any]:
    info: dict[str, Any] = {
        "engine": "Web/HTML5",
        "app_name": os.path.basename(dirpath),
        "engine_version": None,
        "renderer": None,
        "main_scene": None,
        "is_marked_not_game": False,
    }
    pkg = os.path.join(dirpath, "package.json")
    if os.path.isfile(pkg) and not is_icloud_dataless(pkg):
        try:
            with open(pkg, "r", encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
            info["app_name"] = data.get("name") or os.path.basename(dirpath)
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            frameworks = [
                k for k in ("phaser", "three", "pixi.js", "babylonjs", "kaboom", "vite", "next", "react")
                if k in deps
            ]
            if frameworks:
                info["engine"] = "Web/HTML5 (" + ", ".join(frameworks[:3]) + ")"
        except Exception:
            pass
    if os.path.isfile(os.path.join(dirpath, "index.html")):
        info["main_scene"] = "index.html"
    return info


def get_git_info(dirpath: str) -> dict[str, Any] | None:
    if not os.path.exists(os.path.join(dirpath, ".git")):
        return None
    try:
        out = subprocess.check_output(
            ["git", "-C", dirpath, "log", "-1", "--format=%H|%ct|%s"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        if not out:
            return {
                "has_git": True,
                "has_commits": False,
                "head_commit": None,
                "head_timestamp": None,
                "head_date": None,
                "head_subject": None,
            }
        commit_hash, ts_str, subject = out.split("|", 2)
        ts = int(ts_str)
        return {
            "has_git": True,
            "has_commits": True,
            "head_commit": commit_hash[:8],
            "head_timestamp": ts,
            "head_date": fmt_ts(ts),
            "head_subject": subject,
        }
    except Exception:
        return {
            "has_git": True,
            "has_commits": False,
            "head_commit": None,
            "head_timestamp": None,
            "head_date": None,
            "head_subject": None,
        }


def fast_dir_size(
    start_path: str,
    target_root: str,
    large_threshold: int,
    large_files_out: list[dict[str, Any]],
    bloat_type: str | None,
) -> tuple[int, int, int, float]:
    """Iterative C-speed os.scandir size/count walk for pruned bloat dirs & .app bundles."""
    total_bytes = 0
    total_files = 0
    non_ds_files = 0
    latest_mtime = 0.0
    stack = [start_path]

    s_isreg = stat.S_ISREG
    while stack:
        cur = stack.pop()
        try:
            it = os.scandir(cur)
        except OSError:
            continue
        with it:
            for entry in it:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                    else:
                        st = entry.stat(follow_symlinks=False)
                        if not s_isreg(st.st_mode):
                            continue
                        sz = st.st_size
                        total_bytes += sz
                        total_files += 1
                        if entry.name != ".DS_Store":
                            non_ds_files += 1
                            if st.st_mtime > latest_mtime:
                                latest_mtime = st.st_mtime
                        if sz >= large_threshold:
                            large_files_out.append({
                                "path": os.path.relpath(entry.path, target_root),
                                "bytes": sz,
                                "human": fmt_bytes(sz),
                                "in_bloat_dir": bloat_type,
                            })
                except OSError:
                    continue
    return total_bytes, total_files, non_ds_files, latest_mtime


def score_cover_images(
    images: list[tuple[str, int]],
    cand_rel_path: str,
    target_dir: str,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """
    Score candidate cover images (.png, .jpg, .jpeg, .webp) inside the winning project.
    `images` is a list of `(project_rel_path, size_bytes)`.
    """
    if not images:
        return None, []

    has_large = any(sz >= 10_240 for _, sz in images)
    scored: list[dict[str, Any]] = []

    for proj_rel, sz in images:
        norm = proj_rel.replace("\\", "/")
        fname = os.path.basename(norm)
        stem = os.path.splitext(fname)[0]
        score = 0
        reasons: list[str] = []

        # Skip tiny <10KB icons when larger images exist
        if sz < 10_240:
            if has_large:
                continue
            score -= 40
            reasons.append("-40 tiny image (<10 KB)")

        # Skip PBR / 3D texture maps
        if PBR_TEXTURE_RE.search(stem) or PBR_TEXTURE_RE.search(fname):
            continue

        # Penalize 3D texture/model directories heavily
        if TEXTURE_DIR_RE.search(norm):
            score -= 45
            reasons.append("-45 inside 3D textures/models directory")

        # Penalize sprite/icon sheets & atlases
        if SHEET_RE.search(stem):
            score -= 35
            reasons.append("-35 sprite/icon sheet or atlas")

        # Penalize archive/staging/backup paths
        if ARCHIVE_PATH_RE.search(norm) or "staging" in norm.lower():
            score -= 30
            reasons.append("-30 archive/staging path")

        # Keyword tiers (check filename first, then full relative path)
        if COVER_TIER1_RE.search(fname):
            score += 65
            reasons.append("+65 primary cover/banner/keyart filename")
        elif COVER_TIER1_RE.search(norm):
            score += 45
            reasons.append("+45 cover/banner/keyart path")
        elif COVER_TIER2_RE.search(fname):
            score += 55
            reasons.append("+55 title/splash/poster filename")
        elif COVER_TIER2_RE.search(norm):
            score += 35
            reasons.append("+35 title/splash/poster path")
        elif COVER_TIER3_RE.search(fname) or COVER_TIER3_RE.search(norm):
            score += 45
            reasons.append("+45 gameplay screenshot")
        elif COVER_TIER4_RE.search(fname):
            score += 35
            reasons.append("+35 logo filename")
        elif COVER_TIER5_RE.search(fname):
            score += 22
            reasons.append("+22 portrait/concept artwork")
        elif STANDALONE_ICON_RE.match(fname):
            score += 15
            reasons.append("+15 app/game icon")

        # Penalize generic item/UI icons inside an icons/ folder (unless they matched a stronger keyword above)
        if re.search(r"(^|/)icons(/|$)", norm, re.IGNORECASE) and score < 20:
            score -= 10
            reasons.append("-10 generic icons/ subfolder asset")

        # Size sweet spot bonus
        if 50_000 <= sz <= 4_000_000:
            score += 20
            reasons.append("+20 ideal cover image size (50 KB - 4 MB)")
        elif 10_240 <= sz < 50_000:
            score += 10
            reasons.append("+10 usable image size (10-50 KB)")
        elif sz > 4_000_000:
            score += 10
            reasons.append("+10 high-res image (>4 MB)")

        # Mild tiebreaker favoring larger rich artwork (0..8 pts)
        score += min(8, int(sz / 250_000))

        full_rel = proj_rel if cand_rel_path == "." else os.path.join(cand_rel_path, proj_rel)
        abs_path = os.path.join(target_dir, full_rel)
        scored.append({
            "rel_path": full_rel.replace("\\", "/"),
            "project_rel_path": norm,
            "abs_path": abs_path,
            "bytes": sz,
            "human": fmt_bytes(sz),
            "score": score,
            "reasons": reasons,
        })

    if not scored:
        # Fallback if every image was filtered out: pick largest image
        best_rel, best_sz = max(images, key=lambda x: x[1])
        full_rel = best_rel if cand_rel_path == "." else os.path.join(cand_rel_path, best_rel)
        fb = {
            "rel_path": full_rel.replace("\\", "/"),
            "project_rel_path": best_rel.replace("\\", "/"),
            "abs_path": os.path.join(target_dir, full_rel),
            "bytes": best_sz,
            "human": fmt_bytes(best_sz),
            "score": 0,
            "reasons": ["fallback largest image"],
        }
        return fb, [fb]

    scored.sort(key=lambda x: (x["score"], x["bytes"]), reverse=True)
    return scored[0], scored[:5]


def make_candidate_label(c: dict[str, Any]) -> str:
    rel = c["rel_path"]
    app = c.get("app_name")
    eng = c["engine"]
    ver = c.get("engine_version")
    eng_tag = f"{eng} {ver}" if ver else eng
    if app and app.lower() not in rel.lower():
        return f"{rel} — {app} ({eng_tag})"
    return f"{rel} ({eng_tag})"


def build_ui_candidates(scored_candidates: list[dict[str, Any]], max_items: int = 12) -> list[dict[str, Any]]:
    """
    Build a clean, UI-friendly ranked `candidates[]` list:
    - Always includes #1 (`recommended: True`)
    - Includes all distinct non-archive runner-ups
    - For bulky multi-version archive folders (e.g. 200+ dirs under `Versions/` or `World/`),
      collapses by series prefix (e.g., `slot-machine`, `crossroads`, `tower`, `v0.x`)
      keeping the latest/highest-scoring version of each series so the user picker stays crisp.
    """
    if not scored_candidates:
        return []

    ui_list: list[dict[str, Any]] = []
    seen_series: dict[str, int] = {}

    for idx, c in enumerate(scored_candidates):
        is_rec = idx == 0
        rel = c["rel_path"].replace("\\", "/")
        parts = rel.split("/")

        # Determine grouping key for archive/version series
        series_key: str | None = None
        if not is_rec and len(parts) >= 2:
            parent = parts[0]
            leaf = parts[-1]
            # Extract series prefix before version number (e.g., "slot-machine v3.9.11" -> "Versions/slot-machine")
            m = re.match(r"^([A-Za-z][A-Za-z0-9_\-\s]{1,30}?)\s+v?\d+", leaf)
            if m:
                series_key = f"{parent}/{m.group(1).strip().lower()}"
            elif VERSION_DIR_RE.match(leaf):
                series_key = f"{parent}/_versions_"

        if series_key is not None:
            seen_series[series_key] = seen_series.get(series_key, 0) + 1
            # Keep top 2 per series in archive folders, or top 1 if already many items
            cap = 1 if len(ui_list) >= 6 else 2
            if seen_series[series_key] > cap:
                continue

        ui_list.append({
            "recommended": is_rec,
            "label": make_candidate_label(c),
            "rel_path": c["rel_path"],
            "engine": c["engine"],
            "engine_version": c["engine_version"],
            "app_name": c["app_name"],
            "version_tag": c.get("version_tag"),
            "classification": c["classification"],
            "score": c["score"],
            "clean_human": c["metrics"]["clean_human"],
            "clean_bytes": c["metrics"]["clean_bytes"],
            "script_count": c["metrics"]["script_count"],
            "asset_count": c["metrics"]["asset_count"],
            "latest_src_date": c["metrics"]["latest_src_date"],
            "has_git": bool(c["git"] and c["git"].get("has_commits")),
        })
        if len(ui_list) >= max_items:
            break

    return ui_list


def decipher_folder(target_dir: Path, large_file_mb: float = 25.0) -> dict[str, Any]:
    t0 = time.perf_counter()
    target_str = str(target_dir.resolve())
    large_threshold = int(large_file_mb * 1024 * 1024)

    bloat_dirs_found: list[dict[str, Any]] = []
    large_files: list[dict[str, Any]] = []
    build_archives: list[dict[str, Any]] = []
    duplicate_tracker: dict[tuple[str, int], list[str]] = defaultdict(list)
    empty_version_dirs: list[str] = []
    raw_candidates: list[dict[str, Any]] = []
    top_level_raw: list[dict[str, Any]] = []

    # Check once if target root itself has a git repo
    root_git_info = get_git_info(target_str)

    # Single-pass bottom-up recursive scanner
    def scan_dir(
        dir_path: str,
        rel_path: str,
        depth: int,
        ancestor_cand_rels: tuple[str, ...],
    ) -> dict[str, Any]:
        total_bytes = 0
        total_files = 0
        non_ds_files = 0
        latest_any_mtime = 0.0

        # Own (unclaimed by nested sub-candidates) metrics
        own_total_bytes = 0
        own_clean_bytes = 0
        own_file_count = 0
        own_script_count = 0
        own_asset_count = 0
        own_latest_src_mtime = 0.0
        own_latest_any_mtime = 0.0
        own_ext_counts: Counter[str] = Counter()
        own_images: list[tuple[str, int]] = []  # (rel_from_target, bytes)

        try:
            entries = list(os.scandir(dir_path))
        except OSError:
            return {
                "total_bytes": 0, "total_files": 0, "non_ds_files": 0,
                "latest_any_mtime": 0.0,
                "own_total_bytes": 0, "own_clean_bytes": 0, "own_file_count": 0,
                "own_script_count": 0, "own_asset_count": 0,
                "own_latest_src_mtime": 0.0, "own_latest_any_mtime": 0.0,
                "own_ext_counts": own_ext_counts, "own_images": own_images,
                "child_dirs": [], "empty_child_dirs": [],
            }

        file_names: set[str] = set()
        dir_entries: list[os.DirEntry[str]] = []
        file_entries: list[os.DirEntry[str]] = []

        for e in entries:
            try:
                if e.is_symlink():
                    continue
                if e.is_dir(follow_symlinks=False):
                    dir_entries.append(e)
                else:
                    file_entries.append(e)
                    file_names.add(e.name)
            except OSError:
                continue

        dir_names = {d.name for d in dir_entries}

        # Detect engine project marker at this directory BEFORE recursing
        cand_meta: dict[str, Any] | None = None
        if "project.godot" in file_names:
            meta = parse_godot_project(os.path.join(dir_path, "project.godot"))
            cand_meta = {"path": dir_path, "rel_path": rel_path, "marker": "project.godot", **meta}
        elif any(fn.endswith(".uproject") for fn in file_names):
            uproj = next(fn for fn in file_names if fn.endswith(".uproject"))
            cand_meta = {
                "path": dir_path, "rel_path": rel_path, "marker": uproj,
                "engine": "Unreal Engine", "app_name": os.path.splitext(uproj)[0],
                "engine_version": None, "renderer": None, "main_scene": uproj,
                "is_marked_not_game": False,
            }
        elif "Assets" in dir_names and os.path.isfile(os.path.join(dir_path, "ProjectSettings", "ProjectVersion.txt")):
            cand_meta = {
                "path": dir_path, "rel_path": rel_path, "marker": "ProjectSettings/ProjectVersion.txt",
                "engine": "Unity", "app_name": os.path.basename(dir_path),
                "engine_version": parse_unity_version(dir_path), "renderer": None,
                "main_scene": "Assets", "is_marked_not_game": False,
            }
        elif "index.html" in file_names or (
            "package.json" in file_names and any(fn.endswith((".js", ".ts", ".mjs")) for fn in file_names)
        ):
            meta = parse_web_project(dir_path)
            cand_meta = {
                "path": dir_path, "rel_path": rel_path,
                "marker": "index.html" if "index.html" in file_names else "package.json",
                **meta,
            }

        is_candidate = cand_meta is not None
        next_ancestors = ancestor_cand_rels + ((rel_path,) if is_candidate else ())

        # Process files at this directory
        for fe in file_entries:
            fname = fe.name
            try:
                st = fe.stat(follow_symlinks=False)
            except OSError:
                continue
            sz = st.st_size
            mt = st.st_mtime
            total_bytes += sz
            total_files += 1
            own_total_bytes += sz
            own_file_count += 1

            rel_fp = fname if rel_path == "." else f"{rel_path}/{fname}"
            dot = fname.rfind(".")
            ext = fname[dot:].lower() if dot > 0 else ""

            if fname != ".DS_Store":
                non_ds_files += 1
                if mt > latest_any_mtime:
                    latest_any_mtime = mt
                own_clean_bytes += sz
                if mt > own_latest_any_mtime:
                    own_latest_any_mtime = mt
                own_ext_counts[ext or "(no ext)"] += 1
                if ext in SOURCE_EXTS:
                    own_script_count += 1
                    if mt > own_latest_src_mtime:
                        own_latest_src_mtime = mt
                elif ext in ASSET_EXTS:
                    own_asset_count += 1
                    if ext in COVER_IMAGE_EXTS:
                        own_images.append((rel_fp, sz))

            if sz >= large_threshold:
                large_files.append({
                    "path": rel_fp,
                    "bytes": sz,
                    "human": fmt_bytes(sz),
                    "in_bloat_dir": None,
                })

            if ext in BUILD_ARTIFACT_EXTS or (ext in {".zip", ".tgz", ".tar"} and sz >= 5 * 1024 * 1024):
                build_archives.append({
                    "path": rel_fp,
                    "kind": f"build_{ext.lstrip('.')}",
                    "bytes": sz,
                    "human": fmt_bytes(sz),
                })
                duplicate_tracker[(fname, sz)].append(rel_fp)

            if depth == 0 and fname != ".DS_Store":
                top_level_raw.append({
                    "name": fname,
                    "kind": "file",
                    "bytes": sz,
                    "human": fmt_bytes(sz),
                    "last_modified": fmt_ts(mt),
                })

        # Process subdirectories
        child_dirs: list[str] = []
        empty_child_dirs: list[str] = []

        for de in sorted(dir_entries, key=lambda d: d.name.lower()):
            dname = de.name
            d_rel = dname if rel_path == "." else f"{rel_path}/{dname}"
            child_dirs.append(dname)

            # Prune BLOAT_DIRS immediately
            if dname in BLOAT_DIRS:
                b_sz, b_fc, b_nds, b_mt = fast_dir_size(de.path, target_str, large_threshold, large_files, dname)
                total_bytes += b_sz
                total_files += b_fc
                non_ds_files += b_nds
                if b_mt > latest_any_mtime:
                    latest_any_mtime = b_mt
                own_total_bytes += b_sz
                own_file_count += b_fc
                bloat_dirs_found.append({
                    "path": d_rel,
                    "type": dname,
                    "bytes": b_sz,
                    "human": fmt_bytes(b_sz),
                    "file_count": b_fc,
                    "safe_to_prune": dname in PRUNEABLE_CACHE_DIRS,
                    "note": (
                        "Regenerable engine/package cache"
                        if dname in PRUNEABLE_CACHE_DIRS
                        else "VCS history / build output (review before pruning)"
                    ),
                })
                if b_nds == 0:
                    empty_child_dirs.append(dname)
                if depth == 0:
                    top_level_raw.append({
                        "name": dname,
                        "kind": "directory",
                        "bytes": b_sz,
                        "file_count": b_fc,
                        "non_ds_file_count": b_nds,
                        "subdir_count": 0,
                        "empty_child_dirs": [],
                        "last_modified": fmt_ts(b_mt) if b_mt else None,
                        "is_bloat_dir": True,
                    })
                continue

            # Prune macOS .app bundles immediately
            if dname.endswith(".app"):
                a_sz, a_fc, a_nds, a_mt = fast_dir_size(de.path, target_str, large_threshold, large_files, None)
                total_bytes += a_sz
                total_files += a_fc
                non_ds_files += a_nds
                if a_mt > latest_any_mtime:
                    latest_any_mtime = a_mt
                own_total_bytes += a_sz
                own_file_count += a_fc
                build_archives.append({
                    "path": d_rel,
                    "kind": "macos_app_bundle",
                    "bytes": a_sz,
                    "human": fmt_bytes(a_sz),
                })
                if a_nds == 0:
                    empty_child_dirs.append(dname)
                if depth == 0:
                    top_level_raw.append({
                        "name": dname,
                        "kind": "directory",
                        "bytes": a_sz,
                        "file_count": a_fc,
                        "non_ds_file_count": a_nds,
                        "subdir_count": 0,
                        "empty_child_dirs": [],
                        "last_modified": fmt_ts(a_mt) if a_mt else None,
                        "is_app_bundle": True,
                    })
                continue

            # Recurse into normal subdirectory
            sub = scan_dir(de.path, d_rel, depth + 1, next_ancestors)
            total_bytes += sub["total_bytes"]
            total_files += sub["total_files"]
            non_ds_files += sub["non_ds_files"]
            if sub["latest_any_mtime"] > latest_any_mtime:
                latest_any_mtime = sub["latest_any_mtime"]
            if sub["non_ds_files"] == 0:
                empty_child_dirs.append(dname)

            # Merge unclaimed metrics from child
            own_total_bytes += sub["own_total_bytes"]
            own_clean_bytes += sub["own_clean_bytes"]
            own_file_count += sub["own_file_count"]
            own_script_count += sub["own_script_count"]
            own_asset_count += sub["own_asset_count"]
            if sub["own_latest_src_mtime"] > own_latest_src_mtime:
                own_latest_src_mtime = sub["own_latest_src_mtime"]
            if sub["own_latest_any_mtime"] > own_latest_any_mtime:
                own_latest_any_mtime = sub["own_latest_any_mtime"]
            if sub["own_ext_counts"]:
                own_ext_counts.update(sub["own_ext_counts"])
            if sub["own_images"]:
                own_images.extend(sub["own_images"])

            if depth == 0:
                top_level_raw.append({
                    "name": dname,
                    "kind": "directory",
                    "bytes": sub["total_bytes"],
                    "file_count": sub["total_files"],
                    "non_ds_file_count": sub["non_ds_files"],
                    "subdir_count": len(sub["child_dirs"]),
                    "empty_child_dirs": sub["empty_child_dirs"],
                    "last_modified": fmt_ts(sub["latest_any_mtime"]) if sub["latest_any_mtime"] else None,
                })

        # If this directory is a project candidate, claim its own metrics & clear for parent
        if is_candidate and cand_meta is not None:
            cand_prefix = "" if rel_path == "." else rel_path + "/"
            cand_images = [
                (p[len(cand_prefix):] if cand_prefix and p.startswith(cand_prefix) else p, sz)
                for p, sz in own_images
            ]
            cand_meta["metrics"] = {
                "total_bytes": own_total_bytes,
                "total_human": fmt_bytes(own_total_bytes),
                "clean_bytes": own_clean_bytes,
                "clean_human": fmt_bytes(own_clean_bytes),
                "file_count": own_file_count,
                "script_count": own_script_count,
                "asset_count": own_asset_count,
                "latest_src_mtime": own_latest_src_mtime or None,
                "latest_src_date": fmt_ts(own_latest_src_mtime) if own_latest_src_mtime else None,
                "latest_any_date": fmt_ts(own_latest_any_mtime) if own_latest_any_mtime else None,
                "top_extensions": own_ext_counts.most_common(6),
            }
            cand_meta["images"] = cand_images
            cand_meta["nested_inside"] = list(ancestor_cand_rels)
            cand_meta["has_local_git_dir"] = ".git" in dir_names
            raw_candidates.append(cand_meta)

            # Return zeroed own_* metrics so parent candidate excludes this sub-candidate
            return {
                "total_bytes": total_bytes,
                "total_files": total_files,
                "non_ds_files": non_ds_files,
                "latest_any_mtime": latest_any_mtime,
                "own_total_bytes": 0,
                "own_clean_bytes": 0,
                "own_file_count": 0,
                "own_script_count": 0,
                "own_asset_count": 0,
                "own_latest_src_mtime": 0.0,
                "own_latest_any_mtime": 0.0,
                "own_ext_counts": Counter(),
                "own_images": [],
                "child_dirs": child_dirs,
                "empty_child_dirs": empty_child_dirs,
            }

        return {
            "total_bytes": total_bytes,
            "total_files": total_files,
            "non_ds_files": non_ds_files,
            "latest_any_mtime": latest_any_mtime,
            "own_total_bytes": own_total_bytes,
            "own_clean_bytes": own_clean_bytes,
            "own_file_count": own_file_count,
            "own_script_count": own_script_count,
            "own_asset_count": own_asset_count,
            "own_latest_src_mtime": own_latest_src_mtime,
            "own_latest_any_mtime": own_latest_any_mtime,
            "own_ext_counts": own_ext_counts,
            "own_images": own_images,
            "child_dirs": child_dirs,
            "empty_child_dirs": empty_child_dirs,
        }

    root_stats = scan_dir(target_str, ".", 0, ())
    total_bytes = root_stats["total_bytes"]
    total_files = root_stats["total_files"]

    # Score every discovered project candidate (no filesystem re-walk!)
    max_src_mtime = max((c["metrics"]["latest_src_mtime"] or 0.0 for c in raw_candidates), default=0.0)
    max_eng_ver = max((parse_version_tuple(c["engine_version"]) for c in raw_candidates), default=())

    scored_candidates: list[dict[str, Any]] = []
    cand_images_by_rel: dict[str, list[tuple[str, int]]] = {}

    for c in raw_candidates:
        rel = c["rel_path"]
        norm_rel = rel.replace("\\", "/")
        m = c["metrics"]
        cand_images_by_rel[rel] = c.pop("images", [])

        # Only invoke `git` if candidate actually has a `.git` folder
        git_info = get_git_info(c["path"]) if c.get("has_local_git_dir") else None
        inherited_root_git = False
        if git_info is None and root_git_info and root_git_info.get("has_commits") and rel != ".":
            inherited_root_git = True

        ver_tag, ver_tuple = extract_version_tag(c.get("app_name"))
        if not ver_tuple:
            ver_tag, ver_tuple = extract_version_tag(norm_rel)

        score = 0
        reasons: list[str] = []

        # 1. Entry point / main scene
        if c["main_scene"]:
            score += 20
            reasons.append(f"+20 has entry point ({c['main_scene']})")
        else:
            score -= 25
            reasons.append("-25 missing main_scene / entry point")

        # 2. Script & asset richness
        if m["script_count"] >= 20:
            score += 25
            reasons.append(f"+25 rich codebase ({m['script_count']} source files)")
        elif m["script_count"] >= 5:
            score += 10
            reasons.append(f"+10 moderate codebase ({m['script_count']} source files)")
        else:
            score -= 10
            reasons.append(f"-10 minimal codebase ({m['script_count']} source files)")

        if m["asset_count"] >= 20:
            score += 15
            reasons.append(f"+15 rich assets ({m['asset_count']} asset files)")

        # 3. Git repository root (require real commits — unborn/empty .git gets 0)
        if git_info and git_info.get("has_commits"):
            score += 25
            reasons.append(f"+25 active git repo root (HEAD {git_info.get('head_commit')}, {git_info.get('head_date')})")
        elif git_info and git_info.get("has_git"):
            reasons.append("+0 empty/unborn .git directory (no commits)")
        elif inherited_root_git and not ARCHIVE_PATH_RE.search(norm_rel) and not BUILD_PATH_RE.search(norm_rel):
            score += 10
            reasons.append(f"+10 tracked under root git repo (HEAD {root_git_info.get('head_commit')})")

        # 4. Recency (source mtime relative to freshest candidate)
        if m["latest_src_mtime"] and max_src_mtime > 0:
            age_days = (max_src_mtime - m["latest_src_mtime"]) / 86400.0
            if age_days <= 1.0:
                score += 20
                reasons.append("+20 freshest source mtime")
            elif age_days <= 14.0:
                score += 10
                reasons.append(f"+10 recent source mtime ({age_days:.1f}d behind latest)")
            else:
                score -= 15
                reasons.append(f"-15 stale source mtime ({age_days:.0f}d behind latest)")

        # 5. Engine version recency
        ev = parse_version_tuple(c["engine_version"])
        if ev and max_eng_ver:
            if ev == max_eng_ver:
                score += 15
                reasons.append(f"+15 latest engine version ({c['engine_version']})")
            else:
                score -= 15
                reasons.append(f"-15 older engine version ({c['engine_version']} vs {'.'.join(map(str, max_eng_ver))})")

        # 6. Path classification penalties
        is_archive = bool(ARCHIVE_PATH_RE.search(norm_rel))
        is_build = bool(BUILD_PATH_RE.search(norm_rel))
        is_lab = bool(LAB_PATH_RE.search(norm_rel)) or c["is_marked_not_game"]
        is_nested = bool(c["nested_inside"])

        # 7. Canonical active folder name (depth 0, 1, or 2 like `Tower/game`)
        parts = [] if norm_rel == "." else norm_rel.split("/")
        if not is_archive and not is_build and not is_lab and not is_nested:
            if norm_rel == "." or (len(parts) <= 2 and parts[-1].lower() in CANONICAL_ACTIVE_NAMES):
                score += 15
                reasons.append(f"+15 canonical active path ('{rel}')")

        if is_archive:
            score -= 60
            reasons.append("-60 archive/backup/versions path pattern")
        if is_build:
            score -= 45
            reasons.append("-45 inside builds/exports/releases directory")
        if is_lab:
            score -= 55
            reasons.append("-55 lab/test/prototype/not-the-game marker")
        if is_nested:
            score -= 40
            reasons.append(f"-40 nested inside parent project ({c['nested_inside'][0]})")

        if is_archive:
            classification = "nested_archive_backup" if is_nested else "old_version_archive"
        elif is_build:
            classification = "build_export_copy"
        elif is_lab:
            classification = "lab_or_prototype"
        else:
            classification = "candidate"

        scored_candidates.append({
            "rel_path": rel,
            "engine": c["engine"],
            "engine_version": c["engine_version"],
            "renderer": c["renderer"],
            "app_name": c["app_name"],
            "version_tag": ver_tag,
            "_ver_tuple": ver_tuple,
            "main_scene": c["main_scene"],
            "score": score,
            "classification": classification,
            "reasons": reasons,
            "git": git_info if git_info else (root_git_info if inherited_root_git else None),
            "metrics": m,
        })

    # Sort with deterministic tiebreakers: score -> semantic version -> src mtime -> script count
    scored_candidates.sort(
        key=lambda x: (
            x["score"],
            x["_ver_tuple"],
            x["metrics"]["latest_src_mtime"] or 0.0,
            x["metrics"]["script_count"],
        ),
        reverse=True,
    )
    for sc in scored_candidates:
        sc.pop("_ver_tuple", None)

    active_project = None
    if scored_candidates:
        scored_candidates[0]["classification"] = "active_project"
        scored_candidates[0]["recommended"] = True
        active_project = scored_candidates[0]
        for other in scored_candidates[1:]:
            other["recommended"] = False
            if other["classification"] == "candidate":
                other["classification"] = "old_version_or_secondary"

    ui_candidates = build_ui_candidates(scored_candidates, max_items=12)

    # Auto Cover-Photo Finder on winning active project
    recommended_cover_image = None
    cover_image_candidates: list[dict[str, Any]] = []
    if active_project:
        ap_images = cand_images_by_rel.get(active_project["rel_path"], [])
        recommended_cover_image, cover_image_candidates = score_cover_images(
            ap_images, active_project["rel_path"], target_str
        )

    # Classify top-level folder inventory (from single-pass data — zero extra walks!)
    top_level_folders: list[dict[str, Any]] = []
    for item in top_level_raw:
        if item["kind"] == "file":
            top_level_folders.append(item)
            continue
        ename = item["name"]
        non_ds = item["non_ds_file_count"]
        empty_subs = item["empty_child_dirs"]
        if item.get("is_bloat_dir"):
            role = "vcs_metadata" if ename == ".git" else "cache_or_bloat"
        elif item.get("is_app_bundle"):
            role = "compiled_builds"
        elif non_ds == 0:
            role = "empty_version_shell" if VERSION_DIR_RE.match(ename) else "empty_dir"
            if role == "empty_version_shell":
                empty_version_dirs.append(ename)
        elif active_project and (active_project["rel_path"] == ename or active_project["rel_path"].startswith(ename + "/")):
            role = "active_source_project"
        elif any(
            (c["rel_path"] == ename or c["rel_path"].startswith(ename + "/")) and c["classification"] == "lab_or_prototype"
            for c in scored_candidates
        ):
            role = "lab_or_prototype"
        elif any(c["rel_path"] == ename or c["rel_path"].startswith(ename + "/") for c in scored_candidates):
            role = "version_archives_source" if ARCHIVE_PATH_RE.search(ename) else "old_source_prototype"
        elif BUILD_PATH_RE.search(ename):
            role = "compiled_builds"
        elif VERSION_DIR_RE.match(ename):
            role = "version_releases_and_empty_shells" if empty_subs else "version_archive"
            for ecd in empty_subs:
                empty_version_dirs.append(f"{ename}/{ecd}")
        elif ename.lower() in {"versions", "archives", "archive", "backups", "_backup"}:
            role = "version_archives_and_builds"
        elif ename.lower() in {"reports", "docs", "documentation", "design notes"}:
            role = "docs_and_reports"
        elif LAB_PATH_RE.search(ename):
            role = "lab_or_prototype"
        else:
            role = "auxiliary"

        top_level_folders.append({
            "name": ename,
            "kind": "directory",
            "role": role,
            "bytes": item["bytes"],
            "human": fmt_bytes(item["bytes"]),
            "file_count": item["file_count"],
            "non_ds_file_count": non_ds,
            "subdir_count": item["subdir_count"],
            "empty_subdir_count": len(empty_subs),
            "last_modified": item["last_modified"],
        })

    # Bloat & pruning summary
    duplicate_builds = [
        {"filename": fname, "bytes": sz, "human": fmt_bytes(sz), "locations": locs}
        for (fname, sz), locs in duplicate_tracker.items()
        if len(locs) > 1
    ]

    cache_bloat_bytes = sum(b["bytes"] for b in bloat_dirs_found if b["safe_to_prune"])
    vcs_bytes = sum(b["bytes"] for b in bloat_dirs_found if b["type"] == ".git")
    build_bytes = sum(b["bytes"] for b in build_archives)
    old_candidate_bytes = sum(
        c["metrics"]["clean_bytes"]
        for c in scored_candidates
        if c["classification"] != "active_project"
    )

    large_files.sort(key=lambda x: x["bytes"], reverse=True)
    build_archives.sort(key=lambda x: x["bytes"], reverse=True)
    bloat_dirs_found.sort(key=lambda x: x["bytes"], reverse=True)

    # Detect archive/backup subdirectories inside the active project (lightweight single-level check)
    nested_archive_dirs: list[dict[str, Any]] = []
    if active_project:
        ap_path = target_str if active_project["rel_path"] == "." else os.path.join(target_str, active_project["rel_path"])
        try:
            with os.scandir(ap_path) as it:
                for ch in sorted(it, key=lambda e: e.name.lower()):
                    if ch.is_dir(follow_symlinks=False) and not ch.is_symlink() and ARCHIVE_PATH_RE.search(ch.name):
                        a_sz, a_cnt, _, _ = fast_dir_size(ch.path, target_str, 1 << 60, [], None)
                        nested_archive_dirs.append({
                            "path": os.path.relpath(ch.path, target_str),
                            "bytes": a_sz,
                            "human": fmt_bytes(a_sz),
                            "file_count": a_cnt,
                        })
        except OSError:
            pass

    nested_archive_bytes = sum(d["bytes"] for d in nested_archive_dirs)
    scan_runtime_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    return {
        "schema_version": SCHEMA_VERSION,
        "scanned_at": fmt_ts(datetime.now(timezone.utc).timestamp()),
        "scan_runtime_ms": scan_runtime_ms,
        "target_path": target_str,
        "summary": {
            "total_bytes": total_bytes,
            "total_human": fmt_bytes(total_bytes),
            "total_files": total_files,
            "detected_engines": sorted({c["engine"] for c in scored_candidates}),
            "active_project_path": active_project["rel_path"] if active_project else None,
            "active_project_engine": active_project["engine"] if active_project else None,
            "active_project_engine_version": active_project["engine_version"] if active_project else None,
            "active_project_clean_bytes": active_project["metrics"]["clean_bytes"] if active_project else 0,
            "active_project_clean_human": active_project["metrics"]["clean_human"] if active_project else "0.0 B",
            "candidate_count": len(scored_candidates),
            "ui_candidate_count": len(ui_candidates),
            "recommended_cover_image": recommended_cover_image["rel_path"] if recommended_cover_image else None,
            "scan_runtime_ms": scan_runtime_ms,
        },
        "recommendedCoverImage": recommended_cover_image,
        "cover_image_candidates": cover_image_candidates,
        "candidates": ui_candidates,
        "active_project": active_project,
        "all_project_candidates": scored_candidates,
        "top_level_inventory": top_level_folders,
        "bloat_and_pruning": {
            "large_file_threshold_mb": large_file_mb,
            "regenerable_cache_bytes": cache_bloat_bytes,
            "regenerable_cache_human": fmt_bytes(cache_bloat_bytes),
            "vcs_history_bytes": vcs_bytes,
            "vcs_history_human": fmt_bytes(vcs_bytes),
            "compiled_builds_bytes": build_bytes,
            "compiled_builds_human": fmt_bytes(build_bytes),
            "nested_archive_bytes": nested_archive_bytes,
            "nested_archive_human": fmt_bytes(nested_archive_bytes),
            "old_or_nested_backup_source_bytes": old_candidate_bytes,
            "old_or_nested_backup_source_human": fmt_bytes(old_candidate_bytes),
            "bloat_directories": bloat_dirs_found,
            "nested_archive_directories": nested_archive_dirs,
            "compiled_builds_and_zips": build_archives,
            "duplicate_build_archives": duplicate_builds,
            "empty_version_shells_count": len(empty_version_dirs),
            "empty_version_shells": empty_version_dirs,
            "large_files": large_files,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only archaeological scanner v2.0 for messy game project folders."
    )
    parser.add_argument("folder", help="Path to the game folder to inspect (read-only).")
    parser.add_argument(
        "-o", "--output",
        default="forkcraft-scan.json",
        help="Path to write the JSON report (default: ./forkcraft-scan.json).",
    )
    parser.add_argument(
        "--large-mb",
        type=float,
        default=25.0,
        help="Flag files larger than this threshold in MB (default: 25.0).",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Also print the full JSON report to stdout.",
    )
    args = parser.parse_args()

    target = Path(args.folder).expanduser().resolve()
    if not target.is_dir():
        print(f"Error: '{target}' is not a readable directory.", file=sys.stderr)
        return 1

    output_path = Path(args.output).expanduser().resolve()
    # Safety guard: refuse to write report inside the scanned target folder
    if target in output_path.parents or output_path == target:
        print(
            f"Safety error: refusing to write output inside read-only target '{target}'. "
            "Pass -o pointing outside the target folder.",
            file=sys.stderr,
        )
        return 2

    report = decipher_folder(target, large_file_mb=args.large_mb)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    s = report["summary"]
    b = report["bloat_and_pruning"]
    print(f"Wrote report: {output_path} ({s['scan_runtime_ms']} ms)")
    print(f"Target: {report['target_path']} ({s['total_human']}, {s['total_files']} files)")
    print(
        f"Active Project: {s['active_project_path']} "
        f"[{s['active_project_engine']} {s['active_project_engine_version'] or ''}] "
        f"(clean source: {s['active_project_clean_human']})"
    )
    print(f"Cover Image: {s['recommended_cover_image']}")
    print(
        f"Candidates: {s['candidate_count']} total ({s['ui_candidate_count']} in UI picker) | "
        f"Bloat: caches={b['regenerable_cache_human']}, vcs={b['vcs_history_human']}, "
        f"builds={b['compiled_builds_human']}, empty_shells={b['empty_version_shells_count']}"
    )

    if args.stdout:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
