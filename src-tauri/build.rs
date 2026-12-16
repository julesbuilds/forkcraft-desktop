fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new().app_manifest(
            tauri_build::AppManifest::new().commands(&[
                "ensure_workspace_folder",
                "open_workspace_folder",
                "sync_user_context",
                "detect_installed_engines",
                "get_system_specs",
                "get_app_version",
                "check_for_update",
                "install_update",
            ]),
        ),
    )
    .expect("failed to run tauri-build");
}
