use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct DetectedEngine {
    pub id: String,
    pub version: String,
    pub path: String,
}

#[derive(Debug, Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase")]
pub struct LinkedProjectFolder {
    pub id: String,
    pub name: String,
    pub path: String,
    pub engine_id: String,
    pub engine_label: String,
    pub engine_version: String,
    pub file_count: u64,
    pub size_mb: f64,
    pub has_git: bool,
    pub exists: bool,
    pub linked_at: String,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TailscaleInfo {
    pub installed: bool,
    pub connected: bool,
    pub ip: String,
    pub dns_name: String,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SystemSpecs {
    pub device_id: String,
    pub device_name: String,
    pub os: String,
    pub model: String,
    pub cpu: String,
    pub gpu: String,
    pub ram_gb: u64,
    pub disk_free_gb: u64,
    pub disk_total_gb: u64,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct UpdateStatus {
    pub update_available: bool,
    pub update_version: String,
    pub notes: String,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SquadLocalFile {
    pub rel_path: String,
    pub size_bytes: u64,
    pub modified_sec: u64,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct FolderCandidate {
    pub rel_path: String,
    pub engine: String,
    pub engine_version: String,
    pub entry_point: String,
    pub source_files: usize,
    pub asset_files: usize,
    pub score: i32,
    pub recommended: bool,
    pub classification: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DecipherResult {
    pub root_path: String,
    pub recommended_path: String,
    pub recommended_engine: String,
    pub recommended_cover_path: String,
    pub total_bytes: u64,
    pub bloat_bytes: u64,
    pub empty_ghost_dirs: usize,
    pub candidates: Vec<FolderCandidate>,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct WorkspaceMetadata {
    schema: String,
    workspace_path: String,
    signed_in_handle: String,
    github_repo: String,
    cloudflare_games_url: String,
}

fn workspace_dir() -> Result<PathBuf, String> {
    let home = dirs::home_dir().ok_or_else(|| "Could not resolve home directory".to_string())?;
    Ok(home.join("Games").join("ForkCraft"))
}

fn run_version_cmd(bin: &str, args: &[&str]) -> Option<String> {
    let output = Command::new(bin).args(args).output().ok()?;
    if !output.status.success() {
        return None;
    }
    let text = String::from_utf8_lossy(&output.stdout).trim().to_string();
    if text.is_empty() {
        let err = String::from_utf8_lossy(&output.stderr).trim().to_string();
        if err.is_empty() { None } else { Some(err) }
    } else {
        Some(text)
    }
}

fn extract_semver(raw: &str) -> String {
    for token in raw.split(|c: char| !c.is_ascii_digit() && c != '.') {
        let trimmed = token.trim_matches('.');
        if trimmed.contains('.')
            && trimmed
                .chars()
                .next()
                .map(|c| c.is_ascii_digit())
                .unwrap_or(false)
        {
            return trimmed.to_string();
        }
    }
    String::new()
}

fn parse_ver_tuple(v: &str) -> (u32, u32, u32) {
    let clean = v.trim().trim_start_matches('v');
    let mut parts = clean.split('.');
    let major = parts.next().and_then(|s| s.parse().ok()).unwrap_or(0);
    let minor = parts.next().and_then(|s| s.parse().ok()).unwrap_or(0);
    let patch = parts.next().and_then(|s| s.parse().ok()).unwrap_or(0);
    (major, minor, patch)
}

fn fetch_latest_release() -> Result<serde_json::Value, String> {
    let out = Command::new("curl")
        .args([
            "-fsSL",
            "-H",
            "User-Agent: ForkCraft-Desktop/1.0",
            "-H",
            "Accept: application/vnd.github+json",
            "https://api.github.com/repos/julesbuilds/forkcraft-desktop/releases/latest",
        ])
        .output()
        .map_err(|e| format!("curl failed: {}", e))?;
    if !out.status.success() {
        return Err("Could not reach GitHub Releases".to_string());
    }
    serde_json::from_slice(&out.stdout).map_err(|e| format!("Invalid release JSON: {}", e))
}

/// Automatically creates ~/Games/ForkCraft and ~/Games/ForkCraft/games on first launch.
#[tauri::command]
fn ensure_workspace_folder() -> Result<String, String> {
    let dir = workspace_dir()?;
    fs::create_dir_all(dir.join("games"))
        .map_err(|e| format!("Failed to create workspace folder: {}", e))?;
    Ok(dir.to_string_lossy().to_string())
}

/// Opens ~/Games/ForkCraft in Finder (macOS), Explorer (Windows), or xdg-open (Linux).
#[tauri::command]
fn open_workspace_folder() -> Result<(), String> {
    let dir = workspace_dir()?;
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    #[cfg(target_os = "macos")]
    Command::new("open").arg(&dir).spawn().map_err(|e| e.to_string())?;
    #[cfg(target_os = "windows")]
    Command::new("explorer").arg(&dir).spawn().map_err(|e| e.to_string())?;
    #[cfg(target_os = "linux")]
    Command::new("xdg-open").arg(&dir).spawn().map_err(|e| e.to_string())?;
    Ok(())
}

/// Opens any linked local folder in Finder (macOS), Explorer (Windows), or xdg-open (Linux).
#[tauri::command]
fn open_folder_path(path: String) -> Result<(), String> {
    let p = PathBuf::from(&path);
    if !p.exists() {
        return Err(format!("Folder no longer exists: {}", path));
    }
    #[cfg(target_os = "macos")]
    Command::new("open").arg(&p).spawn().map_err(|e| e.to_string())?;
    #[cfg(target_os = "windows")]
    Command::new("explorer").arg(&p).spawn().map_err(|e| e.to_string())?;
    #[cfg(target_os = "linux")]
    Command::new("xdg-open").arg(&p).spawn().map_err(|e| e.to_string())?;
    Ok(())
}

/// Opens an https:// or http:// URL directly in the user's default system browser.
#[tauri::command]
fn open_external_url(url: String) -> Result<(), String> {
    let trimmed = url.trim();
    if !(trimmed.starts_with("https://") || trimmed.starts_with("http://")) {
        return Err("Only http:// and https:// URLs are allowed".to_string());
    }
    #[cfg(target_os = "macos")]
    Command::new("open").arg(trimmed).spawn().map_err(|e| e.to_string())?;
    #[cfg(target_os = "windows")]
    Command::new("cmd").args(["/C", "start", "", trimmed]).spawn().map_err(|e| e.to_string())?;
    #[cfg(target_os = "linux")]
    Command::new("xdg-open").arg(trimmed).spawn().map_err(|e| e.to_string())?;
    Ok(())
}

fn find_godot_binary() -> Option<String> {
    #[cfg(target_os = "macos")]
    {
        for direct in [
            "/Applications/Godot.app/Contents/MacOS/Godot",
            "/Applications/Godot_mono.app/Contents/MacOS/Godot",
        ] {
            if Path::new(direct).is_file() {
                return Some(direct.to_string());
            }
        }

        let mut app_dirs = vec![PathBuf::from("/Applications")];
        if let Some(home) = dirs::home_dir() {
            app_dirs.push(home.join("Applications"));
        }
        for app_dir in app_dirs {
            if let Ok(entries) = fs::read_dir(&app_dir) {
                let mut apps: Vec<PathBuf> = entries
                    .flatten()
                    .map(|e| e.path())
                    .filter(|p| {
                        let name = p
                            .file_name()
                            .map(|n| n.to_string_lossy().to_lowercase())
                            .unwrap_or_default();
                        name.starts_with("godot") && name.ends_with(".app")
                    })
                    .collect();
                apps.sort();
                for app in apps {
                    let macos_dir = app.join("Contents").join("MacOS");
                    if let Ok(bins) = fs::read_dir(&macos_dir) {
                        let mut bin_paths: Vec<PathBuf> = bins
                            .flatten()
                            .map(|e| e.path())
                            .filter(|p| {
                                p.is_file()
                                    && p.file_name()
                                        .map(|n| n.to_string_lossy().to_lowercase().starts_with("godot"))
                                        .unwrap_or(false)
                            })
                            .collect();
                        bin_paths.sort();
                        if let Some(bin) = bin_paths.first() {
                            return Some(bin.to_string_lossy().to_string());
                        }
                    }
                }
            }
        }

        for cli_path in ["/opt/homebrew/bin/godot", "/usr/local/bin/godot"] {
            if Path::new(cli_path).is_file() {
                return Some(cli_path.to_string());
            }
        }
        for bin in ["godot4", "godot"] {
            if run_version_cmd(bin, &["--version"]).is_some() {
                return Some(bin.to_string());
            }
        }
        None
    }

    #[cfg(target_os = "windows")]
    {
        for bin in ["godot4.exe", "godot.exe"] {
            if run_version_cmd(bin, &["--version"]).is_some() {
                return Some(bin.to_string());
            }
        }
        None
    }

    #[cfg(target_os = "linux")]
    {
        for bin in ["godot4", "godot"] {
            if run_version_cmd(bin, &["--version"]).is_some() {
                return Some(bin.to_string());
            }
        }
        None
    }
}

fn resolve_godot_project_dir(project_path: &str) -> Result<PathBuf, String> {
    let trimmed = project_path.trim();
    if trimmed.is_empty() {
        return Err("Project path must not be empty".to_string());
    }
    let base = PathBuf::from(trimmed);
    if !base.exists() {
        return Err(format!("Project folder does not exist: {}", project_path));
    }
    if base.is_file() {
        if base.file_name().and_then(|n| n.to_str()) == Some("project.godot") {
            if let Some(parent) = base.parent() {
                return Ok(parent.to_path_buf());
            }
        }
        return Err(format!("Expected a folder or project.godot file: {}", project_path));
    }
    if base.join("project.godot").is_file() {
        return Ok(base);
    }
    for sub in ["game", "Tower/game", "scorpionfarmer", "Development"] {
        let candidate = base.join(sub);
        if candidate.join("project.godot").is_file() {
            return Ok(candidate);
        }
    }
    Err(format!(
        "No project.godot found in {} or common subfolders",
        project_path
    ))
}

/// Launches a local Godot game directly in Play mode or Editor mode.
#[tauri::command]
fn launch_godot_game(project_path: String, editor_mode: bool) -> Result<String, String> {
    let resolved_dir = resolve_godot_project_dir(&project_path)?;
    let godot_bin = find_godot_binary()
        .ok_or_else(|| "Godot Engine not found — install Godot 4 from godotengine.org".to_string())?;

    let mut cmd = Command::new(&godot_bin);
    cmd.arg("--path").arg(&resolved_dir);
    if editor_mode {
        cmd.arg("-e");
    }
    cmd.stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());

    cmd.spawn()
        .map_err(|e| format!("Failed to launch Godot ({}): {}", godot_bin, e))?;

    Ok(format!(
        "Launched {} ({})",
        resolved_dir.display(),
        if editor_mode { "Editor" } else { "Play" }
    ))
}

fn linked_folders_file() -> Result<PathBuf, String> {
    let dir = workspace_dir()?;
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir.join("linked-projects.json"))
}

fn load_linked_folders_raw() -> Vec<LinkedProjectFolder> {
    let path = match linked_folders_file() {
        Ok(p) => p,
        Err(_) => return Vec::new(),
    };
    let text = match fs::read_to_string(&path) {
        Ok(t) => t,
        Err(_) => return Vec::new(),
    };
    serde_json::from_str(&text).unwrap_or_default()
}

fn save_linked_folders_raw(list: &[LinkedProjectFolder]) -> Result<(), String> {
    let path = linked_folders_file()?;
    let json = serde_json::to_string_pretty(list).map_err(|e| e.to_string())?;
    fs::write(&path, json).map_err(|e| e.to_string())
}

fn scan_folder_stats(dir: &PathBuf, depth: u32, files: &mut u64, bytes: &mut u64) {
    if depth > 6 || *files > 25000 {
        return;
    }
    let skip = [
        ".git",
        "node_modules",
        ".godot",
        "intermediate",
        "deriveddatacache",
        "saved",
        "binaries",
        "library",
        "temp",
        "target",
        ".vs",
    ];
    if let Ok(entries) = fs::read_dir(dir) {
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().to_lowercase();
            if skip.contains(&name.as_str()) {
                continue;
            }
            if let Ok(meta) = entry.metadata() {
                if meta.is_dir() {
                    scan_folder_stats(&entry.path(), depth + 1, files, bytes);
                } else {
                    *files += 1;
                    *bytes += meta.len();
                }
            }
        }
    }
}

fn inspect_project_folder(folder: &PathBuf) -> LinkedProjectFolder {
    let name = folder
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_else(|| "Untitled Project".to_string());
    let path_str = folder.to_string_lossy().to_string();
    let has_git = folder.join(".git").exists();

    let mut engine_id = "html5".to_string();
    let mut engine_label = "HTML5 / WebGL".to_string();
    let mut engine_version = String::new();

    // 1. Godot (project.godot)
    if let Ok(txt) = fs::read_to_string(folder.join("project.godot")) {
        engine_id = "godot".to_string();
        engine_label = "Godot Engine".to_string();
        for line in txt.lines() {
            if line.contains("config/features") {
                let ver = extract_semver(line);
                if !ver.is_empty() {
                    engine_version = ver;
                    break;
                }
            }
        }
    } else if let Ok(entries) = fs::read_dir(folder) {
        // 2. Unreal (*.uproject) or Blender (*.blend) or Recoil (modinfo.lua) or Bevy (Cargo.toml)
        let mut found_ue = false;
        let mut found_blend = false;
        for entry in entries.flatten() {
            let fname = entry.file_name().to_string_lossy().to_string();
            if fname.ends_with(".uproject") {
                engine_id = "unreal".to_string();
                engine_label = "Unreal Engine".to_string();
                if let Ok(txt) = fs::read_to_string(entry.path()) {
                    if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                        if let Some(ev) = val.get("EngineAssociation").and_then(|v| v.as_str()) {
                            engine_version = ev.to_string();
                        }
                    }
                }
                found_ue = true;
                break;
            }
            if fname.ends_with(".blend") {
                found_blend = true;
            }
        }
        if !found_ue {
            if folder.join("ProjectSettings").join("ProjectVersion.txt").exists() {
                engine_id = "unity".to_string();
                engine_label = "Unity".to_string();
                if let Ok(txt) = fs::read_to_string(folder.join("ProjectSettings").join("ProjectVersion.txt")) {
                    if let Some(line) = txt.lines().next() {
                        engine_version = line.replace("m_EditorVersion:", "").trim().to_string();
                    }
                }
            } else if folder.join("modinfo.lua").exists() {
                engine_id = "recoil".to_string();
                engine_label = "Recoil Engine (BAR)".to_string();
            } else if folder.join("Cargo.toml").exists() {
                engine_id = "bevy".to_string();
                engine_label = "Bevy (Rust)".to_string();
            } else if folder.join("main.lua").exists() {
                engine_id = "love2d".to_string();
                engine_label = "LÖVE (Love2D)".to_string();
            } else if found_blend {
                engine_id = "blender".to_string();
                engine_label = "Blender 3D Project".to_string();
            }
        }
    }

    let mut file_count: u64 = 0;
    let mut total_bytes: u64 = 0;
    scan_folder_stats(folder, 0, &mut file_count, &mut total_bytes);
    let size_mb = ((total_bytes as f64) / (1024.0 * 1024.0) * 10.0).round() / 10.0;

    let id = format!(
        "proj-{}",
        name.to_lowercase()
            .chars()
            .filter(|c| c.is_ascii_alphanumeric() || *c == '-')
            .collect::<String>()
    );

    LinkedProjectFolder {
        id,
        name,
        path: path_str,
        engine_id,
        engine_label,
        engine_version,
        file_count,
        size_mb,
        has_git,
        exists: true,
        linked_at: format!("{}", std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)),
    }
}

/// Opens the native OS folder picker, scans the chosen game project folder, and links it locally.
#[tauri::command]
fn pick_and_scan_project_folder() -> Result<Option<LinkedProjectFolder>, String> {
    let chosen: Option<String>;

    #[cfg(target_os = "macos")]
    {
        let out = Command::new("osascript")
            .args([
                "-e",
                "POSIX path of (choose folder with prompt \"Select a Game Project Folder to Link with ForkCraft\")",
            ])
            .output()
            .map_err(|e| format!("Failed to open Finder picker: {}", e))?;
        if !out.status.success() {
            return Ok(None); // User cancelled
        }
        let s = String::from_utf8_lossy(&out.stdout).trim().trim_end_matches('/').to_string();
        chosen = if s.is_empty() { None } else { Some(s) };
    }

    #[cfg(target_os = "windows")]
    {
        let out = Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.FolderBrowserDialog; $f.Description = 'Select a Game Project Folder to Link with ForkCraft'; if ($f.ShowDialog() -eq 'OK') { Write-Output $f.SelectedPath }",
            ])
            .output()
            .map_err(|e| format!("Failed to open Windows folder picker: {}", e))?;
        let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
        chosen = if s.is_empty() { None } else { Some(s) };
    }

    #[cfg(target_os = "linux")]
    {
        let out = Command::new("zenity")
            .args(["--file-selection", "--directory", "--title=Select Game Project Folder"])
            .output()
            .map_err(|e| format!("Failed to open Linux folder picker: {}", e))?;
        let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
        chosen = if s.is_empty() { None } else { Some(s) };
    }

    let folder_path = match chosen {
        Some(p) => PathBuf::from(p),
        None => return Ok(None),
    };

    let item = inspect_project_folder(&folder_path);
    let mut list = load_linked_folders_raw();
    list.retain(|x| x.path != item.path);
    list.insert(0, item.clone());
    save_linked_folders_raw(&list)?;
    Ok(Some(item))
}

/// Lists all linked local project folders on this computer and checks that each still exists.
#[tauri::command]
fn list_linked_folders() -> Vec<LinkedProjectFolder> {
    let mut list = load_linked_folders_raw();
    for item in &mut list {
        item.exists = PathBuf::from(&item.path).exists();
    }
    list
}

/// Unlinks a local project folder from ForkCraft (never deletes any files on disk!).
#[tauri::command]
fn unlink_project_folder(path: String) -> Result<Vec<LinkedProjectFolder>, String> {
    let mut list = load_linked_folders_raw();
    list.retain(|x| x.path != path);
    save_linked_folders_raw(&list)?;
    Ok(list)
}

fn collect_squad_files(
    root: &PathBuf,
    dir: &PathBuf,
    depth: u32,
    out: &mut Vec<SquadLocalFile>,
) {
    const MAX_DEPTH: u32 = 3;
    const MAX_FILES: usize = 200;
    const MAX_FILE_BYTES: u64 = 2 * 1024 * 1024;
    const SKIP_DIRS: [&str; 7] = [
        ".git",
        "node_modules",
        ".godot",
        "target",
        "deriveddatacache",
        "binaries",
        "intermediate",
    ];

    if depth > MAX_DEPTH || out.len() >= MAX_FILES {
        return;
    }

    let entries = match fs::read_dir(dir) {
        Ok(e) => e,
        Err(_) => return,
    };

    let mut children: Vec<fs::DirEntry> = entries.flatten().collect();
    children.sort_by_key(|e| e.file_name());

    for entry in children {
        if out.len() >= MAX_FILES {
            break;
        }
        let name_lower = entry.file_name().to_string_lossy().to_lowercase();
        let file_type = match entry.file_type() {
            Ok(ft) => ft,
            Err(_) => continue,
        };
        if file_type.is_symlink() {
            continue;
        }
        let path = entry.path();
        if file_type.is_dir() {
            if SKIP_DIRS.contains(&name_lower.as_str()) {
                continue;
            }
            if depth < MAX_DEPTH {
                collect_squad_files(root, &path, depth + 1, out);
            }
        } else if file_type.is_file() {
            let meta = match entry.metadata() {
                Ok(m) => m,
                Err(_) => continue,
            };
            let size_bytes = meta.len();
            if size_bytes > MAX_FILE_BYTES {
                continue;
            }
            let rel_path = match path.strip_prefix(root) {
                Ok(rel) => rel.to_string_lossy().replace('\\', "/"),
                Err(_) => continue,
            };
            let modified_sec = meta
                .modified()
                .ok()
                .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                .map(|d| d.as_secs())
                .unwrap_or(0);
            out.push(SquadLocalFile {
                rel_path,
                size_bytes,
                modified_sec,
            });
        }
    }
}

/// Scans up to 3 levels deep inside `folder_path` for Squad Folder Sync metadata (max 200 files, <= 2 MB).
#[tauri::command]
fn scan_folder_files(folder_path: String) -> Result<Vec<SquadLocalFile>, String> {
    let root = PathBuf::from(&folder_path);
    if !root.is_dir() {
        return Err(format!("Folder does not exist or is not a directory: {}", folder_path));
    }
    let mut files = Vec::new();
    collect_squad_files(&root, &root, 0, &mut files);
    Ok(files)
}

/// Safely and atomically writes a relative file inside `folder_path`, rejecting any path traversal.
#[tauri::command]
fn write_squad_file(folder_path: String, rel_path: String, content: String) -> Result<String, String> {
    let trimmed_rel = rel_path.trim();
    if trimmed_rel.is_empty() {
        return Err("Relative path must not be empty".to_string());
    }
    if trimmed_rel.starts_with('/') || trimmed_rel.starts_with('\\') {
        return Err("Relative path must not start with '/' or '\\'".to_string());
    }
    if trimmed_rel.contains("..") || trimmed_rel.contains('\0') {
        return Err("Relative path must not contain '..' or null bytes".to_string());
    }

    let normalized_rel = trimmed_rel.replace('\\', "/");
    let mut clean_rel = PathBuf::new();
    for comp in std::path::Path::new(&normalized_rel).components() {
        match comp {
            std::path::Component::Normal(part) => clean_rel.push(part),
            _ => return Err("Relative path contains disallowed path components".to_string()),
        }
    }
    if clean_rel.as_os_str().is_empty() {
        return Err("Relative path resolved to empty path".to_string());
    }

    let base_dir = PathBuf::from(&folder_path);
    if !base_dir.is_dir() {
        return Err(format!("Target folder does not exist or is not a directory: {}", folder_path));
    }
    let base_canon = fs::canonicalize(&base_dir)
        .map_err(|e| format!("Failed to resolve target folder: {}", e))?;

    let target_path = base_canon.join(&clean_rel);
    let parent_dir = target_path
        .parent()
        .ok_or_else(|| "Invalid target file path".to_string())?;

    fs::create_dir_all(parent_dir)
        .map_err(|e| format!("Failed to create parent directories: {}", e))?;

    let parent_canon = fs::canonicalize(parent_dir)
        .map_err(|e| format!("Failed to resolve parent directory: {}", e))?;
    if !parent_canon.starts_with(&base_canon) {
        return Err("Resolved path escapes target folder".to_string());
    }

    let file_name = target_path
        .file_name()
        .ok_or_else(|| "Target path is missing a file name".to_string())?;
    let final_path = parent_canon.join(file_name);

    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let tmp_name = format!(".forkcraft-tmp-{}-{}", std::process::id(), stamp);
    let tmp_path = parent_canon.join(tmp_name);

    fs::write(&tmp_path, content.as_bytes())
        .map_err(|e| format!("Failed to write temporary file: {}", e))?;

    if let Err(e) = fs::rename(&tmp_path, &final_path) {
        let _ = fs::remove_file(&tmp_path);
        return Err(format!("Failed to finalize atomic write: {}", e));
    }

    let canonical_written = fs::canonicalize(&final_path).unwrap_or(final_path);
    Ok(canonical_written.to_string_lossy().to_string())
}

fn is_bloat_dir(name_lower: &str) -> bool {
    matches!(
        name_lower,
        ".git"
            | ".godot"
            | "node_modules"
            | ".import"
            | "library"
            | "temp"
            | "intermediate"
            | "deriveddatacache"
            | ".venv"
            | "__pycache__"
    )
}

fn bloat_dir_size(dir: &Path, depth: u32, visited: &mut usize) -> u64 {
    const MAX_BLOAT_DEPTH: u32 = 12;
    const MAX_BLOAT_FILES: usize = 50_000;
    if depth > MAX_BLOAT_DEPTH || *visited >= MAX_BLOAT_FILES {
        return 0;
    }
    let entries = match fs::read_dir(dir) {
        Ok(e) => e,
        Err(_) => return 0,
    };
    let mut bytes: u64 = 0;
    for entry in entries.flatten() {
        if *visited >= MAX_BLOAT_FILES {
            break;
        }
        let ft = match entry.file_type() {
            Ok(ft) => ft,
            Err(_) => continue,
        };
        if ft.is_symlink() {
            continue;
        }
        if ft.is_dir() {
            bytes += bloat_dir_size(&entry.path(), depth + 1, visited);
        } else if ft.is_file() {
            *visited += 1;
            if let Ok(meta) = entry.metadata() {
                bytes += meta.len();
            }
        }
    }
    bytes
}

fn is_source_ext(ext: &str) -> bool {
    matches!(
        ext,
        "gd" | "cs"
            | "js"
            | "mjs"
            | "cjs"
            | "ts"
            | "tsx"
            | "jsx"
            | "html"
            | "htm"
            | "css"
            | "lua"
            | "rs"
            | "cpp"
            | "cc"
            | "cxx"
            | "c"
            | "h"
            | "hpp"
            | "py"
            | "gdshader"
            | "glsl"
            | "wgsl"
            | "hlsl"
            | "tscn"
    )
}

fn is_asset_ext(ext: &str) -> bool {
    matches!(
        ext,
        "png" | "jpg"
            | "jpeg"
            | "webp"
            | "gif"
            | "svg"
            | "bmp"
            | "tga"
            | "hdr"
            | "exr"
            | "glb"
            | "gltf"
            | "fbx"
            | "obj"
            | "dae"
            | "blend"
            | "vox"
            | "wav"
            | "mp3"
            | "ogg"
            | "flac"
            | "m4a"
            | "ttf"
            | "otf"
            | "woff"
            | "woff2"
            | "mp4"
            | "webm"
            | "ogv"
            | "uasset"
            | "umap"
            | "tres"
            | "res"
    )
}

fn path_has_archive_signal(rel_path: &str) -> bool {
    if rel_path == "." {
        return false;
    }
    for seg in rel_path.split('/') {
        let low = seg.to_lowercase();
        for tok in low.split(|c: char| matches!(c, '_' | '-' | '.' | ' ')) {
            if matches!(
                tok,
                "archive"
                    | "archives"
                    | "backup"
                    | "backups"
                    | "bak"
                    | "old"
                    | "legacy"
                    | "deprecated"
                    | "unused"
                    | "trash"
                    | "junk"
                    | "copy"
                    | "prev"
                    | "previous"
                    | "obsolete"
                    | "attic"
                    | "snapshot"
                    | "snapshots"
                    | "export"
                    | "exports"
                    | "dist"
                    | "build"
            ) {
                return true;
            }
        }
    }
    false
}

fn path_has_lab_signal(rel_path: &str) -> bool {
    if rel_path == "." {
        return false;
    }
    for seg in rel_path.split('/') {
        let low = seg.to_lowercase();
        for tok in low.split(|c: char| matches!(c, '_' | '-' | '.' | ' ')) {
            if matches!(
                tok,
                "lab"
                    | "labs"
                    | "test"
                    | "tests"
                    | "testing"
                    | "bench"
                    | "benchmark"
                    | "benchmarks"
                    | "proto"
                    | "prototype"
                    | "prototypes"
                    | "sandbox"
                    | "scratch"
                    | "experiment"
                    | "experiments"
                    | "playground"
                    | "demo"
                    | "demos"
                    | "sample"
                    | "samples"
                    | "example"
                    | "examples"
                    | "spike"
                    | "poc"
                    | "wip"
            ) {
                return true;
            }
        }
    }
    false
}

fn is_pbr_or_utility_texture(stem_lower: &str) -> bool {
    for suffix in ["_n", "_r", "_m", "_d", "_s", "_ao", "_orm", "_arm"] {
        if stem_lower.ends_with(suffix) {
            return true;
        }
    }
    for tok in stem_lower.split(|c: char| matches!(c, '_' | '-' | '.' | ' ')) {
        if matches!(
            tok,
            "normal"
                | "nrm"
                | "norm"
                | "roughness"
                | "rough"
                | "metallic"
                | "metal"
                | "metalness"
                | "specular"
                | "spec"
                | "ao"
                | "occlusion"
                | "height"
                | "bump"
                | "displacement"
                | "disp"
                | "emissive"
                | "albedo"
                | "diffuse"
                | "opacity"
                | "alpha"
                | "mask"
                | "lut"
                | "noise"
                | "tilemap"
                | "tileset"
                | "spritesheet"
                | "atlas"
                | "cursor"
                | "uv"
        ) {
            return true;
        }
    }
    false
}

fn cover_keyword_score(stem_lower: &str) -> i32 {
    let mut best = 0;
    for tok in stem_lower.split(|c: char| matches!(c, '_' | '-' | '.' | ' ')) {
        let s = match tok {
            "cover" | "keyart" | "boxart" | "capsule" | "header" => 100,
            "banner" | "hero" | "poster" | "promo" | "thumbnail" | "thumb" => 85,
            "title" | "splash" => 75,
            "screenshot" | "screen" | "preview" | "gameplay" => 60,
            "logo" => 45,
            "icon" => 30,
            _ => 0,
        };
        if s > best {
            best = s;
        }
    }
    if best == 0 {
        if stem_lower.contains("cover") || stem_lower.contains("keyart") || stem_lower.contains("boxart") {
            best = 95;
        } else if stem_lower.contains("banner") || stem_lower.contains("thumbnail") {
            best = 80;
        } else if stem_lower.contains("title") || stem_lower.contains("splash") {
            best = 70;
        } else if stem_lower.contains("screenshot") {
            best = 55;
        } else if stem_lower.contains("logo") {
            best = 40;
        } else if stem_lower.contains("icon") {
            best = 25;
        }
    }
    best
}

struct RawCandidate {
    rel_path: String,
    engine: String,
    engine_version: String,
    entry_point: String,
    entry_valid: bool,
    source_files: usize,
    asset_files: usize,
    has_git: bool,
    depth: u32,
}

struct CoverCandidate {
    full_path: String,
    rel_path: String,
    base_score: i32,
    size_bytes: u64,
    depth: u32,
}

struct DecipherWalkState {
    total_bytes: u64,
    bloat_bytes: u64,
    empty_ghost_dirs: usize,
    candidates: Vec<RawCandidate>,
    covers: Vec<CoverCandidate>,
}

fn detect_dir_candidate(
    dir: &Path,
    direct_files: &[String],
) -> Option<(String, String, String, bool)> {
    // 1. Godot (project.godot)
    if direct_files.iter().any(|f| f == "project.godot") {
        let mut version = String::new();
        let mut entry = String::new();
        let mut entry_valid = false;
        if let Ok(txt) = fs::read_to_string(dir.join("project.godot")) {
            for line in txt.lines() {
                let trimmed = line.trim();
                if version.is_empty() && trimmed.contains("config/features") {
                    let ver = extract_semver(trimmed);
                    if !ver.is_empty() {
                        version = ver;
                    }
                }
                if entry.is_empty() && trimmed.starts_with("run/main_scene") {
                    if let Some((_, rhs)) = trimmed.split_once('=') {
                        let cleaned = rhs.trim().trim_matches('"').trim_matches('\'');
                        let rel_scene = cleaned.strip_prefix("res://").unwrap_or(cleaned);
                        if !rel_scene.is_empty() {
                            entry = rel_scene.to_string();
                            entry_valid = dir.join(rel_scene).is_file();
                        }
                    }
                }
            }
        }
        return Some(("godot".to_string(), version, entry, entry_valid));
    }

    // 2. Unreal (*.uproject)
    if let Some(uproj) = direct_files.iter().find(|f| f.to_lowercase().ends_with(".uproject")) {
        let mut version = String::new();
        if let Ok(txt) = fs::read_to_string(dir.join(uproj)) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                if let Some(ev) = val.get("EngineAssociation").and_then(|v| v.as_str()) {
                    version = ev.to_string();
                }
            }
        }
        return Some(("unreal".to_string(), version, uproj.clone(), true));
    }

    // 3. HTML5 / Web (index.html)
    if let Some(idx) = direct_files.iter().find(|f| f.eq_ignore_ascii_case("index.html")) {
        return Some(("html5".to_string(), String::new(), idx.clone(), true));
    }

    // 4. Node / Web package (package.json)
    if direct_files.iter().any(|f| f == "package.json") {
        let mut engine = "node".to_string();
        let mut entry = String::new();
        let mut entry_valid = false;
        if let Ok(txt) = fs::read_to_string(dir.join("package.json")) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&txt) {
                if let Some(main) = val.get("main").and_then(|v| v.as_str()) {
                    let clean = main.trim().trim_start_matches("./");
                    if !clean.is_empty() {
                        entry = clean.to_string();
                        entry_valid = dir.join(clean).is_file();
                    }
                }
                let has_web_dep = ["dependencies", "devDependencies"].iter().any(|k| {
                    val.get(*k)
                        .and_then(|d| d.as_object())
                        .map(|obj| {
                            obj.keys().any(|dep| {
                                matches!(
                                    dep.as_str(),
                                    "vite" | "phaser" | "three" | "pixi.js" | "kaplay" | "kaboom" | "react" | "svelte"
                                )
                            })
                        })
                        .unwrap_or(false)
                });
                if has_web_dep {
                    engine = "html5".to_string();
                }
            }
        }
        if !entry_valid {
            for fallback in [
                "public/index.html",
                "src/main.ts",
                "src/main.js",
                "src/index.ts",
                "src/index.js",
                "index.js",
                "main.js",
            ] {
                if dir.join(fallback).is_file() {
                    entry = fallback.to_string();
                    entry_valid = true;
                    if fallback.ends_with(".html") {
                        engine = "html5".to_string();
                    }
                    break;
                }
            }
        }
        return Some((engine, String::new(), entry, entry_valid));
    }

    None
}

/// Recursive single-pass walk returning `(source_files, asset_files, has_real_content)`.
fn walk_decipher(
    root: &Path,
    dir: &Path,
    depth: u32,
    state: &mut DecipherWalkState,
) -> (usize, usize, bool) {
    const MAX_DECIPHER_DEPTH: u32 = 8;
    if depth > MAX_DECIPHER_DEPTH {
        return (0, 0, true);
    }

    let entries = match fs::read_dir(dir) {
        Ok(e) => e,
        Err(_) => return (0, 0, false),
    };

    let mut source_files: usize = 0;
    let mut asset_files: usize = 0;
    let mut has_real_content = false;
    let mut has_git = false;
    let mut direct_files: Vec<String> = Vec::new();
    let mut subdirs: Vec<PathBuf> = Vec::new();

    for entry in entries.flatten() {
        let ft = match entry.file_type() {
            Ok(ft) => ft,
            Err(_) => continue,
        };
        if ft.is_symlink() {
            continue;
        }
        let name = entry.file_name().to_string_lossy().to_string();
        let name_lower = name.to_lowercase();
        let path = entry.path();

        if ft.is_dir() {
            if name_lower == ".git" {
                has_git = true;
            }
            if is_bloat_dir(&name_lower) {
                has_real_content = true;
                let mut visited = 0;
                let sz = bloat_dir_size(&path, 0, &mut visited);
                state.bloat_bytes += sz;
                state.total_bytes += sz;
                continue;
            }
            subdirs.push(path);
        } else if ft.is_file() {
            if name_lower == ".ds_store" || name_lower == "thumbs.db" {
                continue;
            }
            has_real_content = true;
            let size_bytes = entry.metadata().map(|m| m.len()).unwrap_or(0);
            state.total_bytes += size_bytes;
            direct_files.push(name.clone());

            let ext = path
                .extension()
                .and_then(|e| e.to_str())
                .map(|s| s.to_lowercase())
                .unwrap_or_default();
            if is_source_ext(&ext) {
                source_files += 1;
            } else if is_asset_ext(&ext) {
                asset_files += 1;
            }

            // Cover photo candidate check (.png / .jpg / .jpeg / .webp)
            if matches!(ext.as_str(), "png" | "jpg" | "jpeg" | "webp") && size_bytes >= 1024 {
                let stem_lower = path
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .map(|s| s.to_lowercase())
                    .unwrap_or_default();
                if !is_pbr_or_utility_texture(&stem_lower) {
                    let kw_score = cover_keyword_score(&stem_lower);
                    if kw_score > 0 {
                        let rel_path = path
                            .strip_prefix(root)
                            .map(|p| p.to_string_lossy().replace('\\', "/"))
                            .unwrap_or_else(|_| name.clone());
                        state.covers.push(CoverCandidate {
                            full_path: path.to_string_lossy().to_string(),
                            rel_path,
                            base_score: kw_score,
                            size_bytes,
                            depth,
                        });
                    }
                }
            }
        }
    }

    for sub in subdirs {
        let (sub_src, sub_ast, sub_has_content) = walk_decipher(root, &sub, depth + 1, state);
        source_files += sub_src;
        asset_files += sub_ast;
        if sub_has_content {
            has_real_content = true;
        } else {
            state.empty_ghost_dirs += 1;
        }
    }

    if let Some((engine, engine_version, entry_point, entry_valid)) =
        detect_dir_candidate(dir, &direct_files)
    {
        let rel_path = match dir.strip_prefix(root) {
            Ok(rel) if rel.as_os_str().is_empty() => ".".to_string(),
            Ok(rel) => rel.to_string_lossy().replace('\\', "/"),
            Err(_) => ".".to_string(),
        };
        state.candidates.push(RawCandidate {
            rel_path,
            engine,
            engine_version,
            entry_point,
            entry_valid,
            source_files,
            asset_files,
            has_git,
            depth,
        });
    }

    (source_files, asset_files, has_real_content)
}

/// Multi-signal Messy Folder Decipherer + Auto Cover-Photo Finder.
#[tauri::command]
fn decipher_game_folder(folder_path: String) -> Result<DecipherResult, String> {
    let root = PathBuf::from(&folder_path);
    if !root.is_dir() {
        return Err(format!(
            "Folder does not exist or is not a directory: {}",
            folder_path
        ));
    }

    let mut state = DecipherWalkState {
        total_bytes: 0,
        bloat_bytes: 0,
        empty_ghost_dirs: 0,
        candidates: Vec::new(),
        covers: Vec::new(),
    };

    walk_decipher(&root, &root, 0, &mut state);

    let all_rel_paths: Vec<String> = state.candidates.iter().map(|c| c.rel_path.clone()).collect();

    let mut scored: Vec<FolderCandidate> = state
        .candidates
        .into_iter()
        .map(|raw| {
            let is_archive = path_has_archive_signal(&raw.rel_path);
            let is_lab = path_has_lab_signal(&raw.rel_path);
            let is_nested = all_rel_paths.iter().any(|other| {
                if other == &raw.rel_path {
                    return false;
                }
                if other == "." {
                    true
                } else {
                    raw.rel_path.starts_with(&format!("{}/", other))
                }
            });

            let mut score: i32 = 0;
            if raw.entry_valid {
                score += 20;
            } else {
                score -= 25;
            }
            if raw.source_files >= 5 {
                score += 25;
            }
            if raw.has_git {
                score += 25;
            }
            if raw.depth <= 1 && !is_archive && !is_lab {
                score += 15;
            }
            if is_archive {
                score -= 60;
            }
            if is_lab {
                score -= 55;
            }
            if is_nested {
                score -= 40;
            }

            let classification = if is_archive {
                "archive"
            } else if is_lab {
                "lab"
            } else if is_nested {
                "nested"
            } else if score >= 20 {
                "project"
            } else {
                "stub"
            }
            .to_string();

            FolderCandidate {
                rel_path: raw.rel_path,
                engine: raw.engine,
                engine_version: raw.engine_version,
                entry_point: raw.entry_point,
                source_files: raw.source_files,
                asset_files: raw.asset_files,
                score,
                recommended: false,
                classification,
            }
        })
        .collect();

    scored.sort_by(|a, b| {
        b.score
            .cmp(&a.score)
            .then_with(|| b.source_files.cmp(&a.source_files))
            .then_with(|| a.rel_path.len().cmp(&b.rel_path.len()))
            .then_with(|| a.rel_path.cmp(&b.rel_path))
    });

    let root_path = root.to_string_lossy().to_string();
    let (recommended_rel, recommended_path, recommended_engine) =
        if let Some(top) = scored.first_mut() {
            top.recommended = true;
            if top.classification == "project" || top.classification == "stub" {
                top.classification = "primary".to_string();
            }
            let abs = if top.rel_path == "." {
                root_path.clone()
            } else {
                root.join(&top.rel_path).to_string_lossy().to_string()
            };
            (top.rel_path.clone(), abs, top.engine.clone())
        } else {
            (String::new(), root_path.clone(), String::new())
        };

    // Rank cover photo candidates
    let mut best_cover_path = String::new();
    let mut best_cover_score = i32::MIN;
    for cov in state.covers {
        let mut s = cov.base_score;
        if !recommended_rel.is_empty()
            && (recommended_rel == "."
                || cov.rel_path.starts_with(&format!("{}/", recommended_rel)))
        {
            s += 20;
        }
        if cov.depth <= 2 {
            s += 15;
        }
        if cov.size_bytes >= 50 * 1024 {
            s += 15;
        } else if cov.size_bytes >= 10 * 1024 {
            s += 5;
        }
        if path_has_archive_signal(&cov.rel_path) || path_has_lab_signal(&cov.rel_path) {
            s -= 40;
        }
        if s > best_cover_score {
            best_cover_score = s;
            best_cover_path = cov.full_path;
        }
    }

    Ok(DecipherResult {
        root_path,
        recommended_path,
        recommended_engine,
        recommended_cover_path: best_cover_path,
        total_bytes: state.total_bytes,
        bloat_bytes: state.bloat_bytes,
        empty_ghost_dirs: state.empty_ghost_dirs,
        candidates: scored,
    })
}

/// Writes workspace metadata strictly for whoever is currently signed in (zero hardcoded credentials).
#[tauri::command]
fn sync_user_context(
    handle: String,
    github_repo: String,
    cloudflare_games_url: String,
) -> Result<(), String> {
    let dir = workspace_dir()?;
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let meta = WorkspaceMetadata {
        schema: "forkcraft-desktop-workspace/v1".to_string(),
        workspace_path: dir.to_string_lossy().to_string(),
        signed_in_handle: handle,
        github_repo,
        cloudflare_games_url,
    };
    let json = serde_json::to_string_pretty(&meta).map_err(|e| e.to_string())?;
    fs::write(dir.join("forkcraft-workspace.json"), json).map_err(|e| e.to_string())?;
    Ok(())
}

/// Auto-detects REAL installed game engine applications (never fooled by old game project folders!).
#[tauri::command]
fn detect_installed_engines() -> Vec<DetectedEngine> {
    let mut found: Vec<DetectedEngine> = Vec::new();
    let home = dirs::home_dir().unwrap_or_default();

    // Helper: collect all .app bundles in /Applications and ~/Applications whose name matches a keyword
    #[cfg(target_os = "macos")]
    let find_mac_apps = |keyword: &str| -> Vec<PathBuf> {
        let mut apps = Vec::new();
        for dir in [PathBuf::from("/Applications"), home.join("Applications")] {
            if let Ok(entries) = fs::read_dir(&dir) {
                for entry in entries.flatten() {
                    let name = entry.file_name().to_string_lossy().to_lowercase();
                    if name.ends_with(".app") && name.contains(keyword) {
                        apps.push(entry.path());
                    }
                }
            }
        }
        apps
    };

    // 1. Godot (supports multiple installed Godot versions side-by-side, e.g. 4.4 and 4.6!)
    let mut godot_versions: Vec<String> = Vec::new();
    let mut godot_path = String::new();
    #[cfg(target_os = "macos")]
    {
        for app in find_mac_apps("godot") {
            let macos_dir = app.join("Contents").join("MacOS");
            if let Ok(bins) = fs::read_dir(&macos_dir) {
                for bin in bins.flatten() {
                    let p = bin.path();
                    if let Some(out) = run_version_cmd(&p.to_string_lossy(), &["--version"]) {
                        let ver = extract_semver(&out);
                        if !ver.is_empty() && !godot_versions.contains(&ver) {
                            godot_versions.push(ver);
                            if godot_path.is_empty() {
                                godot_path = app.to_string_lossy().to_string();
                            }
                        }
                        break;
                    }
                }
            }
        }
    }
    if godot_versions.is_empty() {
        for bin in ["godot", "godot4"] {
            if let Some(out) = run_version_cmd(bin, &["--version"]) {
                let ver = extract_semver(&out);
                godot_versions.push(ver);
                godot_path = bin.to_string();
                break;
            }
        }
    }
    if !godot_versions.is_empty() {
        godot_versions.sort();
        found.push(DetectedEngine {
            id: "godot".to_string(),
            version: godot_versions.join(", "),
            path: godot_path,
        });
    }

    // 2. Blender (scans all Blender*.app installs + PATH)
    let mut blender_versions: Vec<String> = Vec::new();
    let mut blender_path = String::new();
    #[cfg(target_os = "macos")]
    {
        for app in find_mac_apps("blender") {
            let bin = app.join("Contents").join("MacOS").join("Blender");
            if let Some(out) = run_version_cmd(&bin.to_string_lossy(), &["--version"]) {
                let ver = extract_semver(out.lines().next().unwrap_or(""));
                if !ver.is_empty() && !blender_versions.contains(&ver) {
                    blender_versions.push(ver);
                    if blender_path.is_empty() {
                        blender_path = app.to_string_lossy().to_string();
                    }
                }
            }
        }
    }
    if blender_versions.is_empty() {
        for bin in [
            "C:\\Program Files\\Blender Foundation\\Blender 4.3\\blender.exe",
            "C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe",
            "blender",
        ] {
            if let Some(out) = run_version_cmd(bin, &["--version"]) {
                let ver = extract_semver(out.lines().next().unwrap_or(""));
                blender_versions.push(ver);
                blender_path = bin.to_string();
                break;
            }
        }
    }
    if !blender_versions.is_empty() {
        blender_versions.sort();
        found.push(DetectedEngine {
            id: "blender".to_string(),
            version: blender_versions.join(", "),
            path: blender_path,
        });
    }

    // 3. Unreal Engine (checks Epic Games folders on main drive, user dir, and external volumes!)
    let mut ue_versions: Vec<String> = Vec::new();
    let mut ue_path = String::new();
    let mut ue_roots = vec![
        PathBuf::from("/Users/Shared/Epic Games"),
        PathBuf::from("/Applications/Epic Games"),
        home.join("Epic Games"),
        PathBuf::from("C:\\Program Files\\Epic Games"),
    ];
    #[cfg(target_os = "macos")]
    if let Ok(vols) = fs::read_dir("/Volumes") {
        for v in vols.flatten() {
            ue_roots.push(v.path().join("Epic Games"));
        }
    }
    for root in ue_roots {
        if let Ok(entries) = fs::read_dir(&root) {
            for entry in entries.flatten() {
                let name = entry.file_name().to_string_lossy().to_string();
                if let Some(ver) = name.strip_prefix("UE_") {
                    let v = ver.to_string();
                    if !ue_versions.contains(&v) {
                        ue_versions.push(v);
                        if ue_path.is_empty() {
                            ue_path = entry.path().to_string_lossy().to_string();
                        }
                    }
                }
            }
        }
    }
    if !ue_versions.is_empty() {
        ue_versions.sort();
        found.push(DetectedEngine {
            id: "unreal".to_string(),
            version: ue_versions.join(", "),
            path: ue_path,
        });
    }

    // 4. Unity
    let unity_roots = [
        PathBuf::from("/Applications/Unity/Hub/Editor"),
        PathBuf::from("C:\\Program Files\\Unity\\Hub\\Editor"),
    ];
    'unity: for root in unity_roots {
        if let Ok(entries) = fs::read_dir(&root) {
            for entry in entries.flatten() {
                let name = entry.file_name().to_string_lossy().to_string();
                if name.chars().next().map(|c| c.is_ascii_digit()).unwrap_or(false) {
                    found.push(DetectedEngine {
                        id: "unity".to_string(),
                        version: name,
                        path: entry.path().to_string_lossy().to_string(),
                    });
                    break 'unity;
                }
            }
        }
    }

    // 5. Recoil Engine / Beyond All Reason
    let bar_paths = [
        PathBuf::from("/Applications/Beyond All Reason.app"),
        home.join("Applications").join("Beyond All Reason.app"),
        PathBuf::from("C:\\Program Files\\Beyond-All-Reason"),
    ];
    for p in bar_paths {
        if p.exists() {
            found.push(DetectedEngine {
                id: "recoil".to_string(),
                version: "BAR".to_string(),
                path: p.to_string_lossy().to_string(),
            });
            break;
        }
    }

    // 6. Bevy / Rust Cargo
    if let Some(out) = run_version_cmd("cargo", &["--version"]) {
        found.push(DetectedEngine {
            id: "bevy".to_string(),
            version: format!("Rust {}", extract_semver(&out)),
            path: "cargo".to_string(),
        });
    }

    // 7. LÖVE (Love2D)
    let love_candidates = ["/Applications/love.app/Contents/MacOS/love", "love"];
    for bin in love_candidates {
        if let Some(out) = run_version_cmd(bin, &["--version"]) {
            found.push(DetectedEngine {
                id: "love2d".to_string(),
                version: extract_semver(&out),
                path: bin.to_string(),
            });
            break;
        }
    }

    found
}

/// Auto-detects Tailscale IPv4 (100.x.y.z) and MagicDNS hostname on macOS, Windows, and Linux.
#[tauri::command]
fn detect_tailscale() -> TailscaleInfo {
    let candidates = [
        "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
        "/usr/local/bin/tailscale",
        "/opt/homebrew/bin/tailscale",
        "C:\\Program Files\\Tailscale\\tailscale.exe",
        "tailscale",
    ];
    let mut installed = false;
    let mut ip = String::new();
    let mut dns_name = String::new();

    for bin in candidates {
        if let Some(out) = run_version_cmd(bin, &["ip", "-4"]) {
            installed = true;
            let first = out.lines().next().unwrap_or("").trim().to_string();
            if first.starts_with("100.") {
                ip = first;
            }
            if let Some(st_out) = run_version_cmd(bin, &["status", "--json"]) {
                if let Ok(val) = serde_json::from_str::<serde_json::Value>(&st_out) {
                    if let Some(dns) = val
                        .get("Self")
                        .and_then(|s| s.get("DNSName"))
                        .and_then(|d| d.as_str())
                    {
                        dns_name = dns.trim_end_matches('.').to_string();
                    }
                }
            }
            break;
        } else if PathBuf::from(bin).exists() {
            installed = true;
        }
    }

    TailscaleInfo {
        installed,
        connected: !ip.is_empty(),
        ip,
        dns_name,
    }
}

#[tauri::command]
fn get_app_version(app: tauri::AppHandle) -> String {
    app.package_info().version.to_string()
}

/// Auto-detects this computer's name, OS, model, CPU, GPU, RAM, and free/total disk space.
#[tauri::command]
fn get_system_specs() -> SystemSpecs {
    let os_label = if cfg!(target_os = "macos") {
        "macOS"
    } else if cfg!(target_os = "windows") {
        "Windows"
    } else {
        "Linux"
    }
    .to_string();

    let mut device_name = run_version_cmd("hostname", &[]).unwrap_or_else(|| "My Computer".to_string());
    let mut model = String::new();
    let mut cpu = String::new();
    let mut gpu = String::new();
    let mut ram_gb: u64 = 0;
    let mut disk_free_gb: u64 = 0;
    let mut disk_total_gb: u64 = 0;

    #[cfg(target_os = "macos")]
    {
        if let Some(n) = run_version_cmd("scutil", &["--get", "ComputerName"]) {
            if !n.is_empty() {
                device_name = n;
            }
        }
        model = run_version_cmd("sysctl", &["-n", "hw.model"]).unwrap_or_default();
        cpu = run_version_cmd("sysctl", &["-n", "machdep.cpu.brand_string"]).unwrap_or_default();
        if let Some(mem) = run_version_cmd("sysctl", &["-n", "hw.memsize"]) {
            if let Ok(bytes) = mem.trim().parse::<u64>() {
                ram_gb = (bytes + (1 << 29)) / (1 << 30);
            }
        }
        if let Some(sp) = run_version_cmd("system_profiler", &["SPDisplaysDataType"]) {
            for line in sp.lines() {
                let t = line.trim();
                if let Some(val) = t.strip_prefix("Chipset Model:") {
                    gpu = val.trim().to_string();
                    break;
                }
            }
        }
        if let Some(df) = run_version_cmd("df", &["-k", "/"]) {
            if let Some(line) = df.lines().nth(1) {
                let cols: Vec<&str> = line.split_whitespace().collect();
                if cols.len() >= 4 {
                    if let Ok(tot_kb) = cols[1].parse::<u64>() {
                        disk_total_gb = tot_kb / (1024 * 1024);
                    }
                    if let Ok(avail_kb) = cols[3].parse::<u64>() {
                        disk_free_gb = avail_kb / (1024 * 1024);
                    }
                }
            }
        }
    }

    #[cfg(target_os = "windows")]
    {
        if let Some(out) = run_version_cmd(
            "powershell",
            &[
                "-NoProfile",
                "-Command",
                "$cs=Get-CimInstance Win32_ComputerSystem; $cpu=(Get-CimInstance Win32_Processor | Select-Object -First 1).Name; $gpu=(Get-CimInstance Win32_VideoController | Select-Object -First 1).Name; $d=Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\"; Write-Output \"$($cs.Model)|$cpu|$gpu|$([math]::Round($cs.TotalPhysicalMemory/1GB))|$([math]::Round($d.FreeSpace/1GB))|$([math]::Round($d.Size/1GB))\"",
            ],
        ) {
            let parts: Vec<&str> = out.trim().split('|').collect();
            if parts.len() >= 6 {
                model = parts[0].trim().to_string();
                cpu = parts[1].trim().to_string();
                gpu = parts[2].trim().to_string();
                ram_gb = parts[3].trim().parse().unwrap_or(0);
                disk_free_gb = parts[4].trim().parse().unwrap_or(0);
                disk_total_gb = parts[5].trim().parse().unwrap_or(0);
            }
        }
    }

    #[cfg(target_os = "linux")]
    {
        if let Ok(cpuinfo) = fs::read_to_string("/proc/cpuinfo") {
            for line in cpuinfo.lines() {
                if let Some(v) = line.strip_prefix("model name") {
                    if let Some((_, val)) = v.split_once(':') {
                        cpu = val.trim().to_string();
                        break;
                    }
                }
            }
        }
        if let Ok(meminfo) = fs::read_to_string("/proc/meminfo") {
            for line in meminfo.lines() {
                if let Some(v) = line.strip_prefix("MemTotal:") {
                    let kb: u64 = v.split_whitespace().next().and_then(|s| s.parse().ok()).unwrap_or(0);
                    ram_gb = (kb + 524288) / (1024 * 1024);
                    break;
                }
            }
        }
        if let Some(df) = run_version_cmd("df", &["-k", "/"]) {
            if let Some(line) = df.lines().nth(1) {
                let cols: Vec<&str> = line.split_whitespace().collect();
                if cols.len() >= 4 {
                    disk_total_gb = cols[1].parse::<u64>().unwrap_or(0) / (1024 * 1024);
                    disk_free_gb = cols[3].parse::<u64>().unwrap_or(0) / (1024 * 1024);
                }
            }
        }
    }

    let device_id = format!(
        "{}-{}",
        os_label.to_lowercase(),
        device_name
            .to_lowercase()
            .chars()
            .filter(|c| c.is_ascii_alphanumeric() || *c == '-')
            .collect::<String>()
    );

    SystemSpecs {
        device_id,
        device_name,
        os: os_label,
        model,
        cpu,
        gpu,
        ram_gb,
        disk_free_gb,
        disk_total_gb,
    }
}

/// Checks GitHub Releases for a newer version of ForkCraft.
#[tauri::command]
fn check_for_update(app: tauri::AppHandle) -> Result<UpdateStatus, String> {
    let current = app.package_info().version.to_string();
    let rel = fetch_latest_release()?;
    let tag = rel
        .get("tag_name")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .trim_start_matches('v')
        .to_string();
    let notes = rel
        .get("body")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let is_newer = parse_ver_tuple(&tag) > parse_ver_tuple(&current);
    Ok(UpdateStatus {
        update_available: is_newer,
        update_version: if is_newer { tag } else { String::new() },
        notes,
    })
}

/// Downloads and installs the latest GitHub Release in-place and relaunches ForkCraft.
#[tauri::command]
fn install_update(app: tauri::AppHandle) -> Result<(), String> {
    let rel = fetch_latest_release()?;
    let assets = rel
        .get("assets")
        .and_then(|v| v.as_array())
        .ok_or_else(|| "No release assets found".to_string())?;

    #[cfg(target_os = "macos")]
    {
        let tar_url = assets
            .iter()
            .filter_map(|a| {
                let name = a.get("name")?.as_str()?;
                let url = a.get("browser_download_url")?.as_str()?;
                if name.ends_with(".app.tar.gz") {
                    Some(url.to_string())
                } else {
                    None
                }
            })
            .next();

        if let Some(url) = tar_url {
            // Locate current .app bundle (or default to /Applications/ForkCraft.app)
            let mut app_bundle = PathBuf::from("/Applications/ForkCraft.app");
            if let Ok(exe) = std::env::current_exe() {
                for ancestor in exe.ancestors() {
                    if ancestor.extension().and_then(|s| s.to_str()) == Some("app") {
                        app_bundle = ancestor.to_path_buf();
                        break;
                    }
                }
            }
            let target = app_bundle.to_string_lossy().to_string();
            let script = format!(
                "sleep 1 && rm -rf /tmp/forkcraft-upd && mkdir -p /tmp/forkcraft-upd && \
                 curl -fsSL '{url}' -o /tmp/forkcraft-upd/app.tar.gz && \
                 tar -xzf /tmp/forkcraft-upd/app.tar.gz -C /tmp/forkcraft-upd && \
                 NEW_APP=$(find /tmp/forkcraft-upd -maxdepth 2 -name '*.app' | head -n 1) && \
                 if [ -n \"$NEW_APP\" ]; then rm -rf '{target}' && mv \"$NEW_APP\" '{target}' && open -n '{target}'; fi"
            );
            Command::new("/bin/sh")
                .args(["-c", &script])
                .spawn()
                .map_err(|e| format!("Failed to start updater: {}", e))?;
            app.exit(0);
            return Ok(());
        }
        // Fallback: open the latest .dmg directly
        let _ = Command::new("open")
            .arg("https://forkcraft.julesphamilton.com/api/desktop/download/mac")
            .spawn();
        return Ok(());
    }

    #[cfg(target_os = "windows")]
    {
        let exe_url = assets
            .iter()
            .filter_map(|a| {
                let name = a.get("name")?.as_str()?;
                let url = a.get("browser_download_url")?.as_str()?;
                if name.ends_with(".exe") {
                    Some(url.to_string())
                } else {
                    None
                }
            })
            .next()
            .ok_or_else(|| "No Windows .exe found in latest release".to_string())?;
        let tmp = std::env::temp_dir().join("ForkCraft-setup.exe");
        let tmp_str = tmp.to_string_lossy().to_string();
        let status = Command::new("curl")
            .args(["-fsSL", &exe_url, "-o", &tmp_str])
            .status()
            .map_err(|e| e.to_string())?;
        if !status.success() {
            return Err("Failed to download Windows update".to_string());
        }
        Command::new(&tmp).spawn().map_err(|e| e.to_string())?;
        app.exit(0);
        return Ok(());
    }

    #[cfg(target_os = "linux")]
    {
        let _ = Command::new("xdg-open")
            .arg("https://forkcraft.julesphamilton.com/api/desktop/download/linux")
            .spawn();
        let _ = app;
        return Ok(());
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|_app| {
            let _ = ensure_workspace_folder();
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            ensure_workspace_folder,
            open_workspace_folder,
            open_folder_path,
            open_external_url,
            launch_godot_game,
            sync_user_context,
            detect_installed_engines,
            detect_tailscale,
            get_system_specs,
            pick_and_scan_project_folder,
            list_linked_folders,
            unlink_project_folder,
            scan_folder_files,
            write_squad_file,
            decipher_game_folder,
            get_app_version,
            check_for_update,
            install_update
        ])
        .run(tauri::generate_context!())
        .expect("error while running ForkCraft");
}
