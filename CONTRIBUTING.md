# Contributing to MK8-online

**English** · [Português (Brasil)](docs/pt-BR/CONTRIBUTING.md) · [Español](docs/es/CONTRIBUTING.md)

[Just want to play? Download the launcher.](README.md#download)

You can report a bug, improve a translation or test the launcher interface without building the game. For code changes, start with the [roadmap](docs/en/ROADMAP.md) and [open issues](https://github.com/Vnnc1/MK8-online/issues).

- [Report a bug](#report-a-bug)
- [Edit the docs](#edit-the-docs)
- [Run the launcher](#run-the-launcher)
- [Find the right files](#find-the-right-files)
- [Test your change](#test-your-change)
- [Open a pull request](#open-a-pull-request)

> **Keep game data private.** Never commit or attach game files, console keys, saves, assets or generated game code. This includes test fixtures. Use a separate copy of your data for tests that write to it.

## Report a bug

1. [Search for the problem](https://github.com/Vnnc1/MK8-online/issues) first. Include the launcher version, OS, CPU, GPU and driver.
2. List the steps, what you expected and what happened. Name the mode, course, player count and any active mods.
3. **If the game freezes, leave it open.** Select **Support → Create report**. Check the ZIP for private information and screenshots before attaching it. For multiplayer, collect a report from each PC.

[Capture a recurring problem with F10](docs/en/GUIDE.md#reporting-a-problem) · [Open an issue](https://github.com/Vnnc1/MK8-online/issues/new)

## Edit the docs

You can edit Markdown directly on GitHub. Start on [`fix-chore`](https://github.com/Vnnc1/MK8-online/tree/fix-chore), preview the page and check its links. No compiler needed.

- Update the README and contribution guides in English, Brazilian Portuguese and Spanish together. Keep [English](docs/en) and [Portuguese](docs/pt-BR) technical guides in sync.
- Replace outdated information in [STATUS](docs/en/STATUS.md). Put dated findings in the [technical log](docs/en/log/README.md), one section per topic, newest first. Use [release notes](docs/releases) for version history.
- Keep `docs/STATUS.md` and `docs/THIRD_PARTY.md` as redirects. Code comments link to them.

## Run the launcher

Fork and clone the repository. From the root of your clone, start a branch from the latest `fix-chore`. Replace `my-change` with a short name.

```sh
git fetch https://github.com/Vnnc1/MK8-online.git fix-chore
git switch -c my-change FETCH_HEAD
```

Use stable Rust with `rustfmt` and Clippy, and 64-bit Python 3.12. On Linux, use `python3.12` wherever a command says `python` unless you have activated a 3.12 virtual environment. The importer needs the .NET 10 SDK.

<details>
<summary><strong>Windows x64 · PowerShell 7</strong></summary>

Install the Visual Studio C++ build tools, Windows SDK and WebView2 runtime. Run this from the repository root.

```powershell
.\scripts\start-launcher.ps1
```

The script downloads and verifies pinned sources, builds the release launcher and opens it.

</details>

<details>
<summary><strong>Linux amd64 · Ubuntu 24.04</strong></summary>

Install the [Ubuntu packages](docs/en/LINUX.md#ubuntu-2404-packages). Run these commands from the repository root.

```sh
python3.12 scripts/fetch-upstream.py
cargo build --release --locked -p mk8-online
./target/release/Launcher --data-dir "$PWD/local/launcher-test"
```

</details>

<details>
<summary><strong>Preview the interface with sample data</strong></summary>

With the build tools for your OS installed, run this from the repository root.

```sh
python scripts/preview-launcher.py
```

The preview builds a debug launcher and opens your browser. Edit [the web files](apps/launcher/web) and reload. The script sets `MK8_WEB_ROOT` and keeps data in `local/design-preview`. Press **Ctrl+C** to stop.

- Append `/?storyboard=1#install` to the server address to simulate installation without running it.
- Use `--no-build` to reuse a debug build or `--target-dir PATH` to select a Cargo folder.

Release builds embed the interface. Rebuild them before testing a change.

</details>

## Find the right files

| Area | Where to start |
| --- | --- |
| Launcher | [Interface and translations](apps/launcher/web) · [Rust backend](apps/launcher/src) |
| Installation and Miis | [Installer](crates/installer) · [Validation](crates/manifest) · [Build progress](crates/build-manager) |
| Online play | [Rooms and Steam](crates/session) · [Transport](crates/transport) |
| Game | [Profiles and symbols](games/mk8d) · [Recompiler](toolchain) · [Runtime](runtime/mk8) |
| Automation | [Scripts](scripts) · [Tests](tests) · [Source manifests](upstream/manifests) |

Keep MK8 changes in `toolchain` or `runtime/mk8`. Leave downloaded snapshots and generated files untouched. `local/`, `target/` and `prebuilt/` hold private or generated files.

The internal LAN, relay and P2P transports and the static Mii head converter are API-only tools. See the [technical log](docs/en/log/README.md). Coding agents should read [AGENTS.md](AGENTS.md).

## Test your change

Choose the checks that cover your change. The [Windows](.github/workflows/ci.yml) and [Linux](.github/workflows/linux.yml) workflows list the dependencies and tests for each system.

<details>
<summary><strong>Rust</strong></summary>

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
```

</details>

<details>
<summary><strong>Launcher interface and translations</strong></summary>

Use a Python 3.12 virtual environment. The tests expect `target/release/Launcher.exe` on Windows. On Linux, run `export MK8_LAUNCHER_EXE="$PWD/target/release/Launcher"` first. Set the same variable for a custom build path.

Mod import tests also need the project's own Python environment under `local/python`. Fetch the pinned sources with `python scripts/fetch-upstream.py` first, then run `.\scripts\setup-tools.ps1` on Windows or `python3.12 scripts/setup-linux.py` on Linux. Run the browser commands below from a separate development environment.

```sh
cargo build --release --locked -p mk8-online
python -m pip install playwright
python -m playwright install chromium
python -m unittest discover -s tests -p test_launcher_languages.py
python -m unittest discover -s tests -p test_launcher_e2e.py
```

Set `MK8_TEST_RELAY_EXE` to the relay executable to include the relay test.

</details>

<details>
<summary><strong>Game builds and regression tests</strong></summary>

After fetching the pinned sources, run `.\scripts\setup-tools.ps1` on Windows or `python3.12 scripts/setup-linux.py` on Linux for the private Python environment. Follow the workflow for your OS to set up native dependencies.

- **Host only** — Reuse a prepared copy if its guest code is still valid. Replace the example folder with your test copy.
- **Guest or generator** — Regenerate and compile the affected units.
- **Shared structures or ABI** — Rebuild every consumer.

```powershell
.\local\python\Scripts\python.exe toolchain/build.py --config 'E:\MK8-TEST\config.json' --local 'E:\MK8-TEST' --runtime-only
```

Wait for the build to finish and exercise the changed behavior in that build. Run the relevant Python tests. Full discovery (`python -m unittest discover -s tests`) also needs the browser and platform dependencies above.

For a DLC import test, use your own files and an isolated folder.

```powershell
.\local\python\Scripts\python.exe toolchain/import_dlc.py --package 'D:\Switch\BoosterCoursePass.nsp' --keys 'D:\Switch\prod.keys' --local 'E:\MK8-TEST'
```

</details>

<details>
<summary><strong>Four-player performance</strong></summary>

Use a prepared 4.0.1 build with the view counter. Substitute the exact device name from `[vk] using` in the game log.

```sh
python scripts/test-race.py four-player --expect-gpu "Intel(R) Graphics"
```

This muted test copies your save, INI and Mii profile from `local/`. It measures the start of Mario Kart Stadium at native 1080p and checks the GPU, course, seats, batch size and full-rate views.

Compare `benchmark` in each `run.json`. Use the same `--cache-from PATH`, alternate run order and pass `--env MK8_SUBMIT_DRAWS=0` for the unbatched baseline. [Measurement details](docs/en/log/performance.md#local-split-screen)

</details>

<details>
<summary><strong>Windows packages</strong></summary>

- `python scripts/package-launcher.py` creates `target/portable/Launcher.exe`.
- `python scripts/release.py` builds the test installer in the Cargo target’s `dist/` folder. Install same-version builds manually. The updater only offers newer versions.

See the [release guide](docs/en/RELEASING.md) for prerequisites and packaging checks.

</details>

## Open a pull request

- Target [`Vnnc1/MK8-online`](https://github.com/Vnnc1/MK8-online) → **`fix-chore`**. Keep each change focused. Review the staged diff and run `git diff --cached --check` before committing locally.
- Explain the problem and the fix. Include test results, anything you couldn’t check and before/after screenshots for visible changes.
- Credit outside work in [THIRD_PARTY](docs/en/THIRD_PARTY.md) and its Portuguese counterpart. Preserve license notices.
