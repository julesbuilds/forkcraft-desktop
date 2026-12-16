fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new().app_manifest(
            tauri_build::AppManifest::new().commands(&[
                "ensure_workspace_folder",
                "open_workspace_folder",
                "open_folder_path",
                "open_external_url",
                "launch_godot_game",
                "sync_user_context",
                "detect_installed_engines",
                "detect_tailscale",
                "get_system_specs",
                "pick_and_scan_project_folder",
                "list_linked_folders",
                "unlink_project_folder",
                "scan_folder_files",
                "write_squad_file",
                "decipher_game_folder",
                "get_app_version",
                "check_for_update",
                "install_update",
            ]),
        ),
    )
    .expect("failed to run tauri-build");
}
