# Drive a Kinema Catalog robot from Blender

Move the first joint of an ABB IRB 1200 in Blender and watch the same arm turn in RViz or Gazebo. The catalog ID for this model is `irb1200`. Use that ID throughout, even if you rename the armature in Blender.

**First time here?** [Install Kinema and Kinema Link and set the Catalog Folder](installation.md). If a viewer is already open, [attach the bridge](#2-attach-kinema-link) and use the ID it reports.

## 1. Open one viewer

From the root of `kinema_catalog`, run **one** command. Start with RViz to check the meshes and joint axes. Choose Gazebo to watch the simulated joints follow the same motion.

| Viewer | Windows PowerShell | Linux or WSL |
| --- | --- | --- |
| RViz | `.\kinema_catalog.ps1 irb1200 -v rviz` | `./kinema_catalog.sh irb1200 -v rviz` |
| Gazebo | `.\kinema_catalog.ps1 irb1200 -v gz` | `./kinema_catalog.sh irb1200 -v gz` |

On first launch the catalog fetches the robot's description package and builds its Docker image. Wait for the robot to appear. Move a catalog slider to check the viewer, then leave the window and terminal open. For Gazebo, wait for the launcher to report that the model spawned.

## 2. Attach Kinema Link

In a **second terminal**, change to the root of `kinema_link`. On Windows you can use PowerShell with Docker Desktop. Both terminals must see the same Docker daemon.

```sh
uv run python tools/catalog_bridge.py --list
```

Each row shows the container ID, container name, catalog ID and viewer. For example, a row could read `abc123def456 my_viewer irb1200 rviz`. Replace `NAME` below with the name or ID from **your** row. Keep this terminal running.

```sh
uv run python tools/catalog_bridge.py --robot irb1200 --container NAME
```

With only one viewer, `uv run python tools/catalog_bridge.py` selects it automatically. Wait for **Ready for 6 actuated joints**. The IRB 1200 has `joint_1` through `joint_6`.

Use one viewer per ROS domain. Containers on the same Docker network can discover each other even when you select a specific container.

The bridge listens on host loopback and runs a temporary ROS publisher inside the existing container. It uses the loaded description and the viewer's ROS middleware. You can skip the separate Zenoh router, DDS bridge, Compose stack and URDF export for this workflow.

## 3. Import the same arm in Blender

If your scene already contains the matching Kinema armature, select it and go to step 4.

1. In the 3D Viewport press **N**. Open **Kinema → Kinema Settings → Import**.
2. Under **Import Options**, enable **Import Meshes** and leave **glTF Up Axis** at **Z (RViz on Jazzy, Gazebo)** for catalog GLBs.
3. Expand **Find a Robot**. Check that the **Catalog Folder** entry count appears, then choose **Search Catalog…** and select **ABB IRB 1200-5/0.9**. Selecting the entry imports it with the catalog's xacro arguments.
4. Select the new armature in the Outliner. Open **Kinema → Joints (FK)** and drag a slider. The arm should move locally. Use **Rest Pose** to return it to its starting pose.

## 4. Publish the joints

With the armature active, open the **Kinema Link** sidebar tab. Click **+ → JointState**. This creates a channel named **Rig Joints** and fills in **Object** from the active selection.

| Field | Value |
| --- | --- |
| Connect Endpoint | `tcp/127.0.0.1:7447` |
| Direction | **Publish** |
| Zenoh Key | `joint_states` without a leading slash |
| Object | The Kinema armature |
| Max Rate (Hz) | Leave at **60** for this example |

Click **Connect**. Return to **Kinema → Joints (FK)** and move the first joint slowly. On the first matching pose, the bridge prints **Blender controls /joint_states** and pauses the catalog slider window. Blender now drives the arm. In Gazebo, press **Play** if physics is paused.

For a short animation, return to **Rest Pose**. Go to frame 1 and click **Key All** in **Joints (FK)**. At frame 60, rotate the first joint about 17° and click **Key All** again. Scrub between those frames or play the timeline. Watch the base turn in the viewer.

Link reads the actuated joints through Kinema's public API. The bridge matches URDF joint names, expands mimic joints and publishes positions in radians or metres. Moving the entire armature object changes its placement in Blender only.

## 5. Verify and disconnect

For a measurable check, [run the motion probe or an automatic sweep](verification.md). For a visual check, look for the same direction of rotation in Blender and the viewer. Gazebo's controllers may take time to reach a target.

1. Click **Disconnect** in Kinema Link. The catalog sliders resume at their previous values once the last client disconnects. The robot can move back to that pose.
2. Press **Ctrl+C** in the bridge terminal to detach. Keep the viewer open for another session or close it to stop the catalog container.
3. Save the Blender file to keep the channel settings. Reconnect after loading the file, undoing or redoing an edit.

To try a different robot, launch its catalog ID and select the corresponding entry in Blender. For example, use `ur5e` with **Universal Robots UR5e**. Check the ID even when two models have identical joint names.

[Installation](installation.md) · [Verification and troubleshooting](verification.md) · [Other Link channels](../README.md#channels)
