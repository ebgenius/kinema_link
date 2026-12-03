"""Import a catalog rig in Blender and publish a repeatable joint sweep."""

import argparse
import importlib
import json
import math
import shlex
import sys
import time
from pathlib import Path

import bpy


def addon_module(short_name):
    for name in bpy.context.preferences.addons.keys():
        if name.rpartition(".")[2] == short_name:
            return name
    raise RuntimeError(f"Enable the {short_name} add-on in Blender first")


def load_rig(api, root, robot):
    manifest = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    entry = next((entry for entry in manifest["entries"] if entry["id"] == robot), None)
    if entry is None:
        raise ValueError(f"{robot!r} is absent from {root / 'catalog.json'}")
    before = set(api.rigs())
    args = shlex.join([f"{key}:={value}" for key, value in (entry["args"] or {}).items()])
    status = bpy.ops.kinema.build_robot(
        filepath=str(root / entry["entry"]),
        xacro_args=args,
        import_visuals=True,
        create_tcp=False,
    )
    if status != {"FINISHED"}:
        raise RuntimeError(f"Kinema failed to import {entry['entry']}")
    rig, = set(api.rigs()) - before
    return rig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--robot", default="ur5e")
    parser.add_argument("--endpoint", default="tcp/127.0.0.1:17447")
    parser.add_argument("--key", default="kinema_link/benchmark/joint_states")
    parser.add_argument("--hz", type=float, default=30)
    parser.add_argument("--seconds", type=float, default=0, help="0 runs until disconnected")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not 1 <= args.hz <= 120 or args.seconds < 0:
        parser.error("--hz must be 1–120 and --seconds cannot be negative")
    if bpy.app.background and args.seconds <= 0:
        parser.error("background Blender requires a positive --seconds")
    if not bpy.app.online_access:
        raise RuntimeError("Enable Blender's Allow Online Access before starting")

    api = importlib.import_module(addon_module("kinema") + ".api")
    runtime = importlib.import_module(addon_module("kinema_link") + ".runtime")
    scene = bpy.context.scene
    settings = scene.kinema_link
    if runtime.active or settings.channels:
        raise RuntimeError("Use an empty scene with no existing Kinema Link channels")

    rig = load_rig(api, args.catalog.resolve(), args.robot)
    descriptions = api.joints(rig)
    baseline = api.joint_values(rig)
    channel = settings.channels.add()
    channel.name = "Catalog benchmark"
    channel.key = args.key
    channel.object = rig
    channel.rate = args.hz
    settings.endpoint = args.endpoint
    runtime.start(scene)
    link = runtime.active
    print(
        f"Streaming {args.robot}: {[joint.name for joint in descriptions]} to {args.endpoint}",
        flush=True,
    )

    # Keep unrelated joints at their imported pose. Sweep the first four through
    # their permitted range, using amplitudes in radians or metres.
    amplitudes = [0.35 if joint.type != "prismatic" else 0.02 for joint in descriptions]
    values = baseline.copy()
    started = time.monotonic()

    def tick():
        elapsed = time.monotonic() - started
        if runtime.active is not link:
            return None
        if args.seconds and elapsed >= args.seconds:
            if error := link.outgoing[0].error:
                runtime.stop()
                raise RuntimeError(error)
            runtime.stop()
            return None
        for index, joint in enumerate(descriptions[:4]):
            value = baseline[index] + amplitudes[index] * math.sin(elapsed * 1.8 + index * 0.8)
            if joint.lower is not None:
                value = max(value, joint.lower)
            if joint.upper is not None:
                value = min(value, joint.upper)
            values[index] = value
        api.set_joint_values(rig, values)
        # Flush a capped publication in background mode, which has no timer loop.
        if bpy.app.background:
            runtime.poll()
        return 1 / args.hz

    if bpy.app.background:
        try:
            while (interval := tick()) is not None:
                time.sleep(interval)
        finally:
            runtime.stop()
    else:
        for area in bpy.context.screen.areas:
            if area.type == "VIEW_3D":
                region = next(region for region in area.regions if region.type == "WINDOW")
                with bpy.context.temp_override(area=area, region=region):
                    bpy.ops.view3d.view_selected()
        bpy.app.timers.register(tick, first_interval=0.1)


if __name__ == "__main__":
    main()
