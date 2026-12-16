#!/usr/bin/env python3
"""
ForkCraft Game Folder Decipherer (Read-Only)

Scans any messy game project folder, discovers all engine projects, versions,
backups, exported builds, and empty ghost shells, scores candidates to identify
the true latest active project, flags pruneable bloat, and writes a crisp JSON
report (`forkcraft-scan.json`).

Strictly READ-ONLY on the target folder: never modifies, moves, or deletes any
file inside the scanned directory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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

BUILD_ARTIFACT_EXTS = {".pck", ".exe", ".dmg", ".msi", ".apk", ".ipa", ".wasm"}

ARCHIVE_PATH_RE = re.compile(
    r"(^|/)("
    r"archive|archives|backup|backups|bak|old|legacy|deprecated|pre[_-]|code_pre|versions|snapshots"
    r")($|/|_|-)",
    re.IGNORECASE,
)

LAB_PATH_RE = re.compile(
    r"(^|/)("
    r"lab|labs|bench|benchmark|test|tests|sandbox|scratch|proto|prototype|prototypes|template|templates|example|examples|demo"
    r")($|/|_|-)",
    re.IGNORECASE,
)

VERSION_DIR_RE = re.compile(r"^(v?\d+(\.\d+)*(\b|[_-].*))$", re.IGNORECASE)
CANONICAL_ACTIVE_NAMES = {"game", "src", "app", "development", "dev", "project", "client"}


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


def parse_godot_project(filepath: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "engine": "Godot",
        "app_name": None,
        "engine_version": None,
        "renderer": None,
        "main_scene": None,
        "is_marked_not_game": False,
    }
    try:
        text = filepath.read_text(encoding="utf-8", errors="replace")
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


def parse_web_project(dirpath: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "engine": "Web/HTML5",
        "app_name": dirpath.name,
        "engine_version": None,
        "renderer": None,
        "main_scene": None,
        "is_marked_not_game": False,
    }
    pkg = dirpath / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="replace"))
            info["app_name"] = data.get("name") or dirpath.name
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            frameworks = [k for k in ("phaser", "three", "pixi.js", "babylonjs", "kaboom", "vite", "next", "react") if k in deps]
            if frameworks:
                info["engine"] = "Web/HTML5 (" + ", ".join(frameworks[:3]) + ")"
        except Exception:
            pass
    idx = dirpath / "index.html"
    if idx.is_file():
        info["main_scene"] = "index.html"
    return info


def get_git_info(dirpath: Path) -> dict[str, Any] | None:
    if not (dirpath / ".git").exists():
        return None
    try:
        out = subprocess.check_output(
            ["git", "-C", str(dirpath), "log", "-1", "--format=%H|%ct|%s"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if not out:
            return None
        commit_hash, ts_str, subject = out.split("|", 2)
        ts = int(ts_str)
        return {
            "has_git": True,
            "head_commit": commit_hash[:8],
            "head_timestamp": ts,
            "head_date": fmt_ts(ts),
            "head_subject": subject,
        }
    except Exception:
        return {"has_git": True, "head_commit": None, "head_timestamp": None, "head_date": None, "head_subject": None}


def scan_candidate_metrics(cand_dir: Path, nested_cand_dirs: list[Path]) -> dict[str, Any]:
    """Scan a project candidate directory, excluding bloat dirs and nested sub-candidates."""
    total_bytes = 0
    clean_bytes = 0
    file_count = 0
    script_count = 0
    asset_count = 0
    latest_src_mtime = 0.0
    latest_any_mtime = 0.0
    ext_counts: Counter[str] = Counter()

    nested_resolved = {p.resolve() for p in nested_cand_dirs if p.resolve() != cand_dir.resolve()}

    for root, dirs, files in os.walk(cand_dir, topdown=True):
        root_path = Path(root)
        # Skip nested project candidates so parent stats reflect its own code
        dirs[:] = [
            d for d in dirs
            if (root_path / d).resolve() not in nested_resolved
        ]

        rel_root = os.path.relpath(root, cand_dir)
        parts = [] if rel_root == "." else rel_root.split(os.sep)
        in_bloat = any(p in BLOAT_DIRS for p in parts)

        for fname in files:
            fp = os.path.join(root, fname)
            if os.path.islink(fp):
                continue
            try:
                st = os.stat(fp)
            except OSError:
                continue
            total_bytes += st.st_size
            file_count += 1
            if in_bloat or fname == ".DS_Store":
                continue
            clean_bytes += st.st_size
            if st.st_mtime > latest_any_mtime:
                latest_any_mtime = st.st_mtime
            ext = os.path.splitext(fname)[1].lower()
            ext_counts[ext or "(no ext)"] += 1
            if ext in SOURCE_EXTS:
                script_count += 1
                if st.st_mtime > latest_src_mtime:
                    latest_src_mtime = st.st_mtime
            elif ext in ASSET_EXTS:
                asset_count += 1

    return {
        "total_bytes": total_bytes,
        "total_human": fmt_bytes(total_bytes),
        "clean_bytes": clean_bytes,
        "clean_human": fmt_bytes(clean_bytes),
        "file_count": file_count,
        "script_count": script_count,
        "asset_count": asset_count,
        "latest_src_mtime": latest_src_mtime or None,
        "latest_src_date": fmt_ts(latest_src_mtime) if latest_src_mtime else None,
        "latest_any_date": fmt_ts(latest_any_mtime) if latest_any_mtime else None,
        "top_extensions": ext_counts.most_common(6),
    }


def decipher_folder(target_dir: Path, large_file_mb: float = 25.0) -> dict[str, Any]:
    target_dir = target_dir.resolve()
    large_threshold_bytes = int(large_file_mb * 1024 * 1024)

    total_bytes = 0
    total_files = 0
    bloat_dirs_found: list[dict[str, Any]] = []
    large_files: list[dict[str, Any]] = []
    build_archives: list[dict[str, Any]] = []
    duplicate_tracker: dict[tuple[str, int], list[str]] = defaultdict(list)
    empty_version_dirs: list[str] = []

    raw_candidates: list[dict[str, Any]] = []
    seen_cand_dirs: set[Path] = set()

    # Pass 1: Walk entire tree to discover project candidates, bloat dirs, large files, builds
    for root, dirs, files in os.walk(target_dir, topdown=True):
        root_path = Path(root)
        rel_root = "." if root_path == target_dir else str(root_path.relative_to(target_dir))

        # Check for bloat directories at this level
        bloat_here = [d for d in dirs if d in BLOAT_DIRS]
        for bd in bloat_here:
            bd_path = root_path / bd
            b_size = 0
            b_files = 0
            for br, _, bfiles in os.walk(bd_path):
                for bf in bfiles:
                    bfp = os.path.join(br, bf)
                    if os.path.islink(bfp):
                        continue
                    try:
                        st = os.stat(bfp)
                        b_size += st.st_size
                        b_files += 1
                        if st.st_size >= large_threshold_bytes:
                            large_files.append({
                                "path": str(Path(bfp).relative_to(target_dir)),
                                "bytes": st.st_size,
                                "human": fmt_bytes(st.st_size),
                                "in_bloat_dir": bd,
                            })
                    except OSError:
                        pass
            total_bytes += b_size
            total_files += b_files
            bloat_dirs_found.append({
                "path": str(bd_path.relative_to(target_dir)),
                "type": bd,
                "bytes": b_size,
                "human": fmt_bytes(b_size),
                "file_count": b_files,
                "safe_to_prune": bd in PRUNEABLE_CACHE_DIRS,
                "note": "Regenerable engine/package cache" if bd in PRUNEABLE_CACHE_DIRS else "VCS history / build output (review before pruning)",
            })

        # Prune bloat dirs from further normal recursion
        dirs[:] = [d for d in dirs if d not in BLOAT_DIRS]

        # Detect macOS .app bundles as compiled builds and avoid descending as source
        app_bundles = [d for d in dirs if d.endswith(".app")]
        for app_d in app_bundles:
            app_path = root_path / app_d
            a_size = 0
            a_files = 0
            for ar, _, afiles in os.walk(app_path):
                for af in afiles:
                    afp = os.path.join(ar, af)
                    if os.path.islink(afp):
                        continue
                    try:
                        st = os.stat(afp)
                        a_size += st.st_size
                        a_files += 1
                        if st.st_size >= large_threshold_bytes:
                            large_files.append({
                                "path": str(Path(afp).relative_to(target_dir)),
                                "bytes": st.st_size,
                                "human": fmt_bytes(st.st_size),
                                "in_bloat_dir": None,
                            })
                    except OSError:
                        pass
            total_bytes += a_size
            total_files += a_files
            build_archives.append({
                "path": str(app_path.relative_to(target_dir)),
                "kind": "macos_app_bundle",
                "bytes": a_size,
                "human": fmt_bytes(a_size),
            })
        dirs[:] = [d for d in dirs if not d.endswith(".app")]

        # Detect engine project markers
        file_set = set(files)
        if "project.godot" in file_set and root_path not in seen_cand_dirs:
            seen_cand_dirs.add(root_path)
            meta = parse_godot_project(root_path / "project.godot")
            raw_candidates.append({"path": root_path, "rel_path": rel_root, "marker": "project.godot", **meta})
        elif any(f.endswith(".uproject") for f in files) and root_path not in seen_cand_dirs:
            seen_cand_dirs.add(root_path)
            uproj = next(f for f in files if f.endswith(".uproject"))
            raw_candidates.append({
                "path": root_path, "rel_path": rel_root, "marker": uproj,
                "engine": "Unreal Engine", "app_name": Path(uproj).stem,
                "engine_version": None, "renderer": None, "main_scene": uproj, "is_marked_not_game": False,
            })
        elif "Assets" in dirs and (root_path / "ProjectSettings" / "ProjectVersion.txt").is_file() and root_path not in seen_cand_dirs:
            seen_cand_dirs.add(root_path)
            raw_candidates.append({
                "path": root_path, "rel_path": rel_root, "marker": "ProjectSettings/ProjectVersion.txt",
                "engine": "Unity", "app_name": root_path.name,
                "engine_version": None, "renderer": None, "main_scene": "Assets", "is_marked_not_game": False,
            })
        elif ("index.html" in file_set or "package.json" in file_set) and root_path not in seen_cand_dirs:
            # Only treat as a web game candidate if it has html or web game deps/scripts
            if "index.html" in file_set or any(f.endswith((".js", ".ts")) for f in files):
                seen_cand_dirs.add(root_path)
                meta = parse_web_project(root_path)
                raw_candidates.append({
                    "path": root_path, "rel_path": rel_root,
                    "marker": "index.html" if "index.html" in file_set else "package.json",
                    **meta,
                })

        # Accounting for normal files
        for fname in files:
            fp = os.path.join(root, fname)
            if os.path.islink(fp):
                continue
            try:
                st = os.stat(fp)
            except OSError:
                continue
            total_bytes += st.st_size
            total_files += 1
            rel_fp = str(Path(fp).relative_to(target_dir))
            ext = os.path.splitext(fname)[1].lower()

            if st.st_size >= large_threshold_bytes:
                large_files.append({
                    "path": rel_fp,
                    "bytes": st.st_size,
                    "human": fmt_bytes(st.st_size),
                    "in_bloat_dir": None,
                })

            if ext in BUILD_ARTIFACT_EXTS or (ext in {".zip", ".tgz", ".tar"} and st.st_size >= 5 * 1024 * 1024):
                build_archives.append({
                    "path": rel_fp,
                    "kind": f"build_{ext.lstrip('.')}",
                    "bytes": st.st_size,
                    "human": fmt_bytes(st.st_size),
                })
                duplicate_tracker[(fname, st.st_size)].append(rel_fp)

    # Pass 2: Score every discovered project candidate
    all_cand_paths = [c["path"] for c in raw_candidates]
    scored_candidates: list[dict[str, Any]] = []

    # Determine max engine version & max mtime among candidates for relative scoring
    for c in raw_candidates:
        cpath: Path = c["path"]
        nested = [p for p in all_cand_paths if p != cpath and cpath in p.parents]
        metrics = scan_candidate_metrics(cpath, nested)
        git_info = get_git_info(cpath)
        c["metrics"] = metrics
        c["git"] = git_info
        c["nested_inside"] = [
            str(p.relative_to(target_dir)) if p != target_dir else "."
            for p in all_cand_paths if p != cpath and p in cpath.parents
        ]

    max_src_mtime = max((c["metrics"]["latest_src_mtime"] or 0.0 for c in raw_candidates), default=0.0)
    max_eng_ver = max((parse_version_tuple(c["engine_version"]) for c in raw_candidates), default=())

    for c in raw_candidates:
        score = 0
        reasons: list[str] = []
        rel = c["rel_path"]
        m = c["metrics"]
        git_info = c["git"]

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

        # 3. Git repository root
        if git_info and git_info.get("has_git"):
            score += 25
            reasons.append(f"+25 active git repo root (HEAD {git_info.get('head_commit')}, {git_info.get('head_date')})")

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

        # 6. Canonical active folder name & shallow depth
        parts = [] if rel == "." else rel.split(os.sep)
        if rel == "." or (len(parts) == 1 and parts[0].lower() in CANONICAL_ACTIVE_NAMES):
            score += 15
            reasons.append(f"+15 canonical active path ('{rel}')")

        # 7. Penalties for archive/backup/lab/nested paths
        norm_rel = rel.replace("\\", "/")
        is_archive = bool(ARCHIVE_PATH_RE.search(norm_rel))
        is_lab = bool(LAB_PATH_RE.search(norm_rel)) or c["is_marked_not_game"]
        is_nested = bool(c["nested_inside"])

        if is_archive:
            score -= 60
            reasons.append("-60 archive/backup path pattern")
        if is_lab:
            score -= 55
            reasons.append("-55 lab/test/prototype/not-the-game marker")
        if is_nested:
            score -= 40
            reasons.append(f"-40 nested inside parent project ({c['nested_inside'][0]})")

        if is_archive:
            classification = "nested_archive_backup" if is_nested else "old_version_archive"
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
            "main_scene": c["main_scene"],
            "score": score,
            "classification": classification,
            "reasons": reasons,
            "git": git_info,
            "metrics": m,
        })

    scored_candidates.sort(key=lambda x: x["score"], reverse=True)
    active_project = None
    if scored_candidates:
        scored_candidates[0]["classification"] = "active_project"
        active_project = scored_candidates[0]
        for other in scored_candidates[1:]:
            if other["classification"] == "candidate":
                other["classification"] = "old_version_or_secondary"

    # Pass 3: Top-level subfolder archaeological inventory
    top_level_folders: list[dict[str, Any]] = []
    for entry in sorted(target_dir.iterdir(), key=lambda p: p.name.lower()):
        if entry.name == ".DS_Store" or entry.is_symlink():
            continue
        if not entry.is_dir():
            st = entry.stat()
            top_level_folders.append({
                "name": entry.name,
                "kind": "file",
                "bytes": st.st_size,
                "human": fmt_bytes(st.st_size),
                "last_modified": fmt_ts(st.st_mtime),
            })
            continue

        sz = 0
        fc = 0
        non_ds_files = 0
        latest_mt = 0.0
        child_dirs = []
        empty_child_dirs = []
        for child in sorted(entry.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir() and not child.is_symlink():
                child_dirs.append(child.name)
                has_real_file = False
                for _, _, cfs in os.walk(child):
                    if any(f != ".DS_Store" for f in cfs):
                        has_real_file = True
                        break
                if not has_real_file:
                    empty_child_dirs.append(child.name)

        for r, _, fs in os.walk(entry):
            for f in fs:
                fp = os.path.join(r, f)
                if os.path.islink(fp):
                    continue
                try:
                    st = os.stat(fp)
                except OSError:
                    continue
                sz += st.st_size
                fc += 1
                if f != ".DS_Store":
                    non_ds_files += 1
                    if st.st_mtime > latest_mt:
                        latest_mt = st.st_mtime

        # Classify top-level folder role
        ename = entry.name
        if non_ds_files == 0:
            role = "empty_version_shell" if VERSION_DIR_RE.match(ename) else "empty_dir"
            if role == "empty_version_shell":
                empty_version_dirs.append(ename)
        elif active_project and (active_project["rel_path"] == ename or active_project["rel_path"].startswith(ename + os.sep)):
            role = "active_source_project"
        elif any(c["rel_path"] == ename or c["rel_path"].startswith(ename + os.sep) for c in scored_candidates if c["classification"] == "lab_or_prototype"):
            role = "lab_or_prototype"
        elif any(c["rel_path"] == ename or c["rel_path"].startswith(ename + os.sep) for c in scored_candidates):
            role = "old_source_prototype"
        elif ename.lower() in {"builds", "build", "exports", "releases"}:
            role = "compiled_builds"
        elif VERSION_DIR_RE.match(ename):
            role = "version_releases_and_empty_shells" if empty_child_dirs else "version_archive"
            for ecd in empty_child_dirs:
                empty_version_dirs.append(f"{ename}/{ecd}")
        elif ename.lower() in {"reports", "docs", "documentation"}:
            role = "docs_and_reports"
        elif LAB_PATH_RE.search(ename):
            role = "tests_or_lab_logs"
        else:
            role = "auxiliary"

        top_level_folders.append({
            "name": ename,
            "kind": "directory",
            "role": role,
            "bytes": sz,
            "human": fmt_bytes(sz),
            "file_count": fc,
            "non_ds_file_count": non_ds_files,
            "subdir_count": len(child_dirs),
            "empty_subdir_count": len(empty_child_dirs),
            "last_modified": fmt_ts(latest_mt) if latest_mt else None,
        })

    # Compute pruneable bloat summary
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

    # Detect archive/backup subdirectories inside the active project
    nested_archive_dirs: list[dict[str, Any]] = []
    if active_project:
        ap_path = target_dir if active_project["rel_path"] == "." else target_dir / active_project["rel_path"]
        for child in sorted(ap_path.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir() and not child.is_symlink() and ARCHIVE_PATH_RE.search(child.name):
                a_sz = 0
                a_cnt = 0
                for r, _, fs in os.walk(child):
                    for f in fs:
                        fp = os.path.join(r, f)
                        if os.path.islink(fp):
                            continue
                        try:
                            a_sz += os.stat(fp).st_size
                            a_cnt += 1
                        except OSError:
                            pass
                nested_archive_dirs.append({
                    "path": str(child.relative_to(target_dir)),
                    "bytes": a_sz,
                    "human": fmt_bytes(a_sz),
                    "file_count": a_cnt,
                })

    nested_archive_bytes = sum(d["bytes"] for d in nested_archive_dirs)

    return {
        "schema_version": "1.0",
        "scanned_at": fmt_ts(datetime.now(timezone.utc).timestamp()),
        "target_path": str(target_dir),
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
        },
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
        description="Read-only archaeological scanner for messy game project folders."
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
        help="Also print a concise summary to stdout.",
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
    print(f"Wrote report: {output_path}")
    print(f"Target: {report['target_path']} ({s['total_human']}, {s['total_files']} files)")
    print(
        f"Active Project: {s['active_project_path']} "
        f"[{s['active_project_engine']} {s['active_project_engine_version'] or ''}] "
        f"(clean source: {s['active_project_clean_human']})"
    )
    print(
        f"Bloat Breakdown: caches={b['regenerable_cache_human']}, "
        f"vcs={b['vcs_history_human']}, builds={b['compiled_builds_human']}, "
        f"old_backups={b['old_or_nested_backup_source_human']}, "
        f"empty_shells={b['empty_version_shells_count']}, "
        f"files>{args.large_mb:g}MB={len(b['large_files'])}"
    )

    if args.stdout:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
