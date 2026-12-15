# Install Kinema Link with Kinema and the catalog

You need two Blender extensions and a local checkout of the catalog. Keep the Link checkout too. It contains the bridge and probe you run outside Blender.

| Component | Role |
| --- | --- |
| [Kinema](https://github.com/ebgenius/kinema) | Imports the robot, builds the armature and provides the joint API. |
| [Kinema Link](../README.md) | Reads the rig through that API and sends joint positions over Zenoh. |
| [Kinema Catalog](https://github.com/ebgenius/kinema_catalog) | Supplies the descriptions, meshes and Docker viewers. |

## Requirements

- Blender **5.2 or newer**. The extension builds target Windows x64, Linux x64 and macOS ARM64. The desktop viewer instructions below cover Windows and Linux.
- Git and [uv](https://docs.astral.sh/uv/getting-started/installation/) on the machine running the bridge. Both build projects use Python 3.13.
- For the viewers, follow the [catalog setup](https://github.com/ebgenius/kinema_catalog#setup). On Windows, use Docker Desktop with WSL 2 integration enabled for an Ubuntu distribution with WSLg. On Linux, use Docker Engine with an X11 or XWayland display. The launcher's Linux environment needs Git and Python 3. ROS runs inside Docker.

## Get compatible builds

**Kinema Link requires Kinema public API major version 1 for rig channels.** The [Kinema v0.6.0 tag](https://github.com/ebgenius/kinema/tree/v0.6.0/src/kinema) predates the public API. The [official source at 4fd2b78](https://github.com/ebgenius/kinema/blob/4fd2b78d1b1229098831a3e8bbf8b97d864bfc61/src/kinema/api.py) includes it. The version labels can look the same. If you have the tagged release, [update your checkout before building](#build-kinema).

If you already have both compatible extension ZIPs, skip the two builds. Clone only the repositories you still need, starting from a common parent directory. On Windows, use PowerShell in a folder that Blender and WSL can both access, such as `$HOME\workspaces`.

```sh
git clone https://github.com/ebgenius/kinema.git
git clone https://github.com/ebgenius/kinema_link.git
git clone https://github.com/ebgenius/kinema_catalog.git
```

If the build tools cannot find Blender, set `KINEMA_BLENDER` for Kinema and `BLENDER` for Link to the full executable path. For example, in PowerShell, replace the path with your installation.

```powershell
$env:BLENDER = 'C:\path\to\blender.exe'
$env:KINEMA_BLENDER = $env:BLENDER
```

### Build Kinema

**Reusing a Kinema checkout at `v0.6.0` or another older revision?** Commit or stash any local changes first. From the common parent directory, fetch and check out the current commit from Kinema's official `main` branch. Skip this step for a fresh clone of `main`.

```sh
git -C kinema fetch https://github.com/ebgenius/kinema.git refs/heads/main
git -C kinema switch --detach FETCH_HEAD
```

This leaves Git in detached HEAD mode for the build and keeps your local branches unchanged. Stop if either command fails.

Before building, run this check from the common parent directory. The first number in `VERSION` must be `1`, as in `VERSION = (1, 0)`. If there is no output or the major version differs, check your Kinema revision before continuing.

```sh
git -C kinema grep "^VERSION =" -- src/kinema/api.py
```

Build from the same parent directory. Kinema's [build instructions](https://github.com/ebgenius/kinema#building) explain the bundled solver and wheel downloads.

```sh
cd kinema
uv sync --group dev
uv run python tools/vendor.py
uv run python tools/fetch_wheels.py
uv run python tools/dev.py validate
uv run python tools/dev.py build
cd ..
```

### Build Kinema Link

```sh
cd kinema_link
uv sync
uv run python tools/fetch_wheels.py
uv run python tools/dev.py validate
uv run python tools/dev.py build
cd ..
```

## Enable both extensions

1. Open **Edit → Preferences → Add-ons** in Blender. Use the menu at the top right and choose **Install from Disk**.
2. Select the ZIP for your platform from `kinema/dist/`. Repeat for `kinema_link/dist/`. Keep both ZIPs intact and enable both add-ons.
3. Under **Preferences → System**, enable **Allow Online Access**. Link checks this even for a loopback connection.
4. In **Preferences → Add-ons**, expand **Kinema**. Under **Catalog**, set **Catalog Folder** to the root of `kinema_catalog`, the folder containing `catalog.json` and `src/`. Windows Blender needs the Windows path, for example `C:\Users\you\workspaces\kinema_catalog`.
5. Check that Kinema reports an entry count. In the 3D Viewport, press **N** and look for the **Kinema** and **Kinema Link** tabs.

The catalog index lists robots before their packages are present. Launching the viewer fetches the chosen package on demand. Point Blender and the launcher at the same checkout so they use the same files.

[Next — move the IRB 1200 in RViz or Gazebo](README.md) · [Troubleshooting](verification.md#troubleshooting)
