use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use std::process::Command;
use tauri_plugin_updater::UpdaterExt;

#[derive(Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct DetectedEngine {
    pub id: String,
    pub version: String,
    pub path: String,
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
        if err.is_empty() {
            None
        } else {
            Some(err)
        }
    } else {
        Some(text)
    }
}

fn extract_semver(raw: &str) -> String {
    let mut best = String::new();
    for token in raw.split(|c: char| !c.is_ascii_digit() && c != '.') {
        let trimmed = token.trim_matches('.');
        if trimmed.contains('.') && trimmed.chars().next().map(|c| c.is_ascii_digit()).unwrap_or(false) {
            best = trimmed.to_string();
            break;
        }
    }
    best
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

/// Auto-detects installed game engines and their exact versions on macOS, Windows, and Linux.
#[tauri::command]
fn detect_installed_engines() -> Vec<DetectedEngine> {
    let mut found = Vec::new();

    // 1. Godot
    let godot_candidates = [
        "/Applications/Godot.app/Contents/MacOS/Godot",
        "/Applications/Godot_mono.app/Contents/MacOS/Godot",
        "godot",
        "godot4",
    ];
    for bin in godot_candidates {
        if let Some(out) = run_version_cmd(bin, &["--version"]) {
            found.push(DetectedEngine {
                id: "godot".to_string(),
                version: extract_semver(&out),
                path: bin.to_string(),
            });
            break;
        }
    }

    // 2. Blender
    let blender_candidates = [
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "C:\\Program Files\\Blender Foundation\\Blender 4.3\\blender.exe",
        "C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe",
        "blender",
    ];
    for bin in blender_candidates {
        if let Some(out) = run_version_cmd(bin, &["--version"]) {
            let first_line = out.lines().next().unwrap_or("");
            found.push(DetectedEngine {
                id: "blender".to_string(),
                version: extract_semver(first_line),
                path: bin.to_string(),
            });
            break;
        }
    }

    // 3. Unreal Engine (scan Epic Games install folder for UE_5.x)
    let ue_roots = [
        PathBuf::from("/Users/Shared/Epic Games"),
        PathBuf::from("C:\\Program Files\\Epic Games"),
    ];
    'ue: for root in ue_roots {
        if let Ok(entries) = fs::read_dir(&root) {
            for entry in entries.flatten() {
                let name = entry.file_name().to_string_lossy().to_string();
                if let Some(ver) = name.strip_prefix("UE_") {
                    found.push(DetectedEngine {
                        id: "unreal".to_string(),
                        version: ver.to_string(),
                        path: entry.path().to_string_lossy().to_string(),
                    });
                    break 'ue;
                }
            }
        }
    }

    // 4. Unity (scan Unity Hub Editor directory)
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
        dirs::home_dir()
            .unwrap_or_default()
            .join("Applications")
            .join("Beyond All Reason.app"),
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

#[tauri::command]
fn get_app_version(app: tauri::AppHandle) -> String {
    app.package_info().version.to_string()
}

/// Checks GitHub Releases latest.json for a newer signed version of ForkCraft Desktop.
#[tauri::command]
async fn check_for_update(app: tauri::AppHandle) -> Result<UpdateStatus, String> {
    let updater = app.updater().map_err(|e| e.to_string())?;
    match updater.check().await {
        Ok(Some(update)) => Ok(UpdateStatus {
            update_available: true,
            update_version: update.version,
            notes: update.body.unwrap_or_default(),
        }),
        Ok(None) => Ok(UpdateStatus {
            update_available: false,
            update_version: String::new(),
            notes: String::new(),
        }),
        Err(e) => Err(e.to_string()),
    }
}

/// Downloads and installs the latest signed GitHub Release, then restarts ForkCraft Desktop.
#[tauri::command]
async fn install_update(app: tauri::AppHandle) -> Result<(), String> {
    let updater = app.updater().map_err(|e| e.to_string())?;
    if let Some(update) = updater.check().await.map_err(|e| e.to_string())? {
        update
            .download_and_install(|_, _| {}, || {})
            .await
            .map_err(|e| e.to_string())?;
        app.restart();
    }
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|_app| {
            let _ = ensure_workspace_folder();
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            ensure_workspace_folder,
            open_workspace_folder,
            sync_user_context,
            detect_installed_engines,
            get_app_version,
            check_for_update,
            install_update
        ])
        .run(tauri::generate_context!())
        .expect("error while running ForkCraft Desktop");
}
