# Verify motion and troubleshoot the catalog bridge

[Start the catalog viewer and attach the bridge](README.md) first. Leave them running while you test. The commands below run from the root of `kinema_link`.

## Check the live stream

Move a joint continuously or play an animation in Blender. In another terminal, replace `NAME` with the same container ID or name you used to attach.

```sh
uv run python tools/catalog_bridge.py --probe --robot irb1200 --container NAME
```

The probe listens for up to eight seconds. It compares joint positions and TF transforms at matching timestamps. Move the first joint through several degrees so the change is large enough to detect.

- **PASS** means at least one joint changed by more than 0.02 radians or metres and at least one TF frame moved between matched samples. Check that the bridge reports **Blender controls /joint_states** to confirm Blender has taken over from the sliders.
- **FAIL** reports how many joint states, TF timestamps and matches arrived. If there are matches but the model is stationary, start moving the arm and run the probe again.

RViz follows the robot state publisher's transforms. Gazebo also needs its controller relay and running physics. The probe can pass while physics is paused. Watch the arm in Gazebo to confirm simulated motion.

## Run a repeatable sweep

Use this in place of manually posing a rig. Disconnect any other publisher first. The command starts a fresh Blender session. Save your extension preferences first and use a startup scene with no Link channels. The script imports the model from the catalog and connects automatically.

**Windows PowerShell** — set `$Blender` to your executable and adjust the catalog path if needed.

```powershell
$Blender = 'C:\path\to\blender.exe'
$Catalog = "$HOME\workspaces\kinema_catalog"
& $Blender --online-mode --python tools/zenoh-benchmark/blender.py -- --catalog "$Catalog" --robot irb1200 --endpoint tcp/127.0.0.1:7447 --key joint_states --seconds 30
```

**Linux** — with Blender on your path and the two checkouts side by side.

```sh
blender --online-mode --python tools/zenoh-benchmark/blender.py -- \
  --catalog ../kinema_catalog --robot irb1200 \
  --endpoint tcp/127.0.0.1:7447 --key joint_states --seconds 30
```

The driver calls Kinema's `api.set_joint_values()` to sweep the first four joints at a requested 30 Hz. Link reads the joint names and evaluated positions through `api.joints()` and `api.joint_values()`. Run the probe during the sweep. After 30 seconds the driver disconnects and leaves Blender open.

Keep the explicit `--endpoint` and `--key` above. The same script also serves the [standalone browser benchmark](../tools/zenoh-benchmark/README.md), which defaults to port `17447` and key `kinema_link/benchmark/joint_states`. The catalog bridge defaults to port `7447` and key `joint_states`.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Kinema copies a clone command instead of importing | Check the **Catalog Folder** entry count. If Kinema reports a missing package, launch that robot in the catalog first. For a missing dependency, review the copied Git command, run it from the catalog root and click **Import** under the selected entry. |
| Link asks for public API version 1 | Check that the enabled Kinema build contains the public API. Follow the [build steps](installation.md#get-compatible-builds) if needed. |
| `--list` is empty | Run `docker ps` in the bridge terminal. Look for a running `kinema-catalog:<distro>` viewer launched by the catalog script. On Windows, check that PowerShell and WSL use the same Docker daemon. |
| Multiple viewers match or ROS publishers compete | Use `--container NAME` for both attach and probe. Container selection does not isolate ROS topics. Close extra viewers in the same ROS domain or run them in isolated domains. |
| Port 7447 is busy | Start the bridge with `--port 7448` and set **Connect Endpoint** to `tcp/127.0.0.1:7448`. Use the same endpoint for the sweep. |
| Connected, but the catalog sliders still work | Check **Publish**, **JointState**, the armature and the exact Zenoh key. If you used `--key`, copy that key into Blender. Change a joint to send a fresh pose. |
| The bridge reports missing or unexpected joints | Compare the catalog ID shown by `--list` with the model imported into Blender. Use the same checkout and xacro arguments. Disconnect before editing the channel. |
| Meshes appear rotated by 90 degrees | For catalog GLBs, check **Import Options → glTF Up Axis** in Kinema before importing again. Use **Z**. The official launcher applies its own RViz correction on Lyrical. |
| Gazebo stays still | Wait for spawn, press **Play**, and use a catalog image with joint controllers. The default Lyrical image and Jazzy support them. The Fortress pairing on Humble and Iron lacks these controllers. |
| The stream stopped after undo, redo or a file change | Select the right scene and click **Connect** again. If the viewer restarted, run `--list` again and attach to its new container ID. |

[Back to the walkthrough](README.md) · [Installation](installation.md)
