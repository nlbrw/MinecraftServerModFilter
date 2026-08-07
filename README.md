# MinecraftServerModFilter

Simple GUI tool to filter Minecraft mods for server-side compatibility using Modrinth.

## What it does

- Select a folder containing mod `.jar` files.
- Click **Start filtering**.
- The tool checks each file by SHA1 against Modrinth.
- It copies server-compatible mods to `server-side-modpack/mods`.
- It also writes:
  - `modrinth-server-audit.csv`
  - `server-modpack-report.txt`

Rule used:

- Include a mod when Modrinth indicates server support (`server_side = required` or `optional`).

## Run from source

### Windows

```powershell
python modrinth_server_filter_gui.py
```

### Linux/macOS

```bash
python3 modrinth_server_filter_gui.py
```

## Build single-file binaries locally

- Windows: `build_windows_onefile.ps1`
- Linux: `build_linux_onefile.sh`
- macOS: `build_macos_onefile.sh`

## CI builds

GitHub Actions workflow `.github/workflows/build-onefile.yml` builds one-file binaries on:

- Windows
- Linux
- macOS

Artifacts are uploaded for each run.

_Last CI trigger commit: 2026-08-07_
