fn main() {
    println!("cargo:rerun-if-env-changed=MK8_RELAY_URL");
    println!("cargo:rerun-if-env-changed=MK8_UPDATE_REPO");
    println!("cargo:rerun-if-env-changed=MK8_DISCORD_APP_ID");
    println!("cargo:rerun-if-env-changed=MK8_LAUNCHER_PAYLOAD");
    println!("cargo:rerun-if-env-changed=MK8_LAUNCHER_PAYLOAD_ID");
    println!("cargo:rerun-if-env-changed=MK8_BUILD_COMMIT");
    println!("cargo:rustc-check-cfg=cfg(mk8_portable)");
    // CI builds that are not a release tag report "<version>-<short commit>" (.github/workflows/ci.yml).
    let mut version = std::env::var("CARGO_PKG_VERSION").unwrap_or_default();
    let commit: String = std::env::var("MK8_BUILD_COMMIT")
        .unwrap_or_default()
        .trim()
        .chars()
        .filter(char::is_ascii_alphanumeric)
        .take(7)
        .collect();
    if !commit.is_empty() {
        version = format!("{version}-{commit}");
    }
    println!("cargo:rustc-env=MK8_LAUNCHER_VERSION={version}");
    if let Ok(path) = std::env::var("MK8_LAUNCHER_PAYLOAD") {
        println!("cargo:rerun-if-changed={path}");
        println!("cargo:rustc-cfg=mk8_portable");
    }
    tauri_build::build();
}
