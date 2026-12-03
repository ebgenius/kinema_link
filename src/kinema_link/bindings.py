"""Translate between ROS values and Blender data on the main thread."""

import math
import time
from dataclasses import dataclass
from functools import partial

import bpy
import numpy as np

from . import cdr, kinema_api
from .properties import is_subscriber


def fps(scene):
    return scene.render.fps / scene.render.fps_base


def scene_time(scene):
    frame = scene.frame_current + scene.frame_subframe - scene.frame_start
    return round(frame * cdr.NSEC / fps(scene))


def frame_at_time(scene, stamp):
    return scene.frame_start + (stamp / cdr.NSEC) * fps(scene)


def _set_frame(scene, stamp):
    frame = frame_at_time(scene, stamp)
    whole = math.floor(frame)
    if (whole, frame - whole) != (scene.frame_current, scene.frame_subframe):
        scene.frame_set(whole, subframe=frame - whole)


def _object(scene, obj):
    if obj is None or scene.objects.get(obj.name) != obj:
        raise ValueError("Choose an object in this scene")
    return obj


def _rig_joints(api, rig):
    if not api.is_rig(rig):
        raise ValueError("Choose a Kinema armature")
    joints = api.joints(rig)
    if not joints:
        raise ValueError("The armature has no actuated Kinema joints")
    if len({joint.name for joint in joints}) != len(joints):
        raise ValueError("The armature has duplicate joint names")
    return joints


def _read_joints(api, rig, depsgraph):
    evaluated = rig if depsgraph is None else rig.evaluated_get(depsgraph)
    return api.joint_values(evaluated)


def _check_writable(obj):
    if obj.library is not None or not obj.is_editable:
        raise ValueError(f"{obj.name} must be editable")


def _set_joints(api, rig, joints, values, frame):
    if not np.isfinite(values).all():
        raise ValueError("Joint positions must be finite")
    api.set_joint_values(rig, values)
    if frame is not None:
        for joint in joints:
            bone = rig.pose.bones[joint.bone]
            path = "location" if joint.type == "prismatic" else "rotation_euler"
            _insert_key(bone, path, frame, group=bone.name, index=1)


def _scalar(obj, path):
    value = obj.path_resolve(path)
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{obj.name}: {path} must resolve to a finite scalar")
    return value


def _property_path(name):
    return '["' + bpy.utils.escape_identifier(name) + '"]'


def _check_property(obj, name, default):
    if not name or len(name.encode("utf-8")) > 63:
        raise ValueError("Choose a custom property name of 1–63 UTF-8 bytes")
    if name not in obj:
        return
    value = obj[name]
    if isinstance(default, tuple):
        valid = getattr(value, "typecode", "") in ("f", "d") and len(value) == len(default)
    else:
        valid = type(value) is type(default)
    if not valid:
        raise ValueError(f"{obj.name}: existing custom property {name!r} has an incompatible type")


def _insert_key(target, path, frame, **kwargs):
    if not target.keyframe_insert(data_path=path, frame=frame, **kwargs):
        raise ValueError(f"{target.name}: failed to insert keyframe for {path} at frame {frame}")


def _set_property(obj, name, value, frame):
    _check_property(obj, name, value)
    previous = obj.get(name)
    if isinstance(value, tuple) and previous is not None:
        if tuple(previous) != value:
            previous[:] = value
            obj.update_tag()
    elif previous != value:
        obj[name] = value
        obj.update_tag()
    if frame is not None:
        path = _property_path(name)
        indices = range(len(value)) if isinstance(value, tuple) else (-1,)
        for index in indices:
            _insert_key(obj, path, frame, group="Kinema Link", index=index)


def _frame_name(name):
    if not name or name.startswith("/") or any(char.isspace() for char in name):
        raise ValueError("TF frames must be nonempty, without whitespace or a leading slash")
    return name


def _read_tf(scene, depsgraph, parent, header, targets):
    scale = scene.unit_settings.scale_length
    root = parent.evaluated_get(depsgraph).matrix_world if parent is not None else None
    root_location, root_rotation, _ = root.decompose() if root is not None else (None, None, None)
    inverse = root_rotation.inverted() if root_rotation is not None else None
    transforms = []
    for child, obj in targets.items():
        world = obj.evaluated_get(depsgraph).matrix_world
        location, q, _ = world.decompose()
        if inverse is not None:
            location = inverse @ (location - root_location)
            q = inverse @ q
        rotation = (q.x, q.y, q.z, q.w)
        transforms.append(cdr.Transform(header, child, tuple(location * scale), rotation))
    return tuple(transforms)


POSE_PROPERTIES = (("kinema_link_translation", (0.0,) * 3),
                   ("kinema_link_rotation", (0.0, 0.0, 0.0, 1.0)))


def _set_tf(frame_id, targets, transforms, record_at, use_source_time):
    updates = {}
    for transform in transforms:
        if transform.header.frame_id != frame_id or transform.child not in targets:
            continue
        if transform.child in updates:
            raise ValueError(f"Duplicate transform for {transform.child}")
        values = transform.translation + transform.rotation
        if not all(map(math.isfinite, values)) or not any(transform.rotation):
            raise ValueError("TF requires finite values and a nonzero rotation")
        obj = targets[transform.child]
        _check_writable(obj)
        for name, default in POSE_PROPERTIES:
            _check_property(obj, name, default)
        updates[transform.child] = transform

    recorded = None
    for child, transform in updates.items():
        stamp = transform.header.stamp if use_source_time else None
        frame = record_at(stamp) if record_at is not None else None
        for (name, _), value in zip(
            POSE_PROPERTIES, (transform.translation, transform.rotation), strict=True
        ):
            _set_property(targets[child], name, value, frame)
        if frame is not None:
            recorded = frame if recorded is None else max(recorded, frame)
    return recorded


@dataclass
class Binding:
    read: object = None
    decode: object = None
    apply: object = None
    trajectory: object = None


def bind(scene, channel):
    kind = channel.message
    incoming = is_subscriber(channel)
    use_source_time = channel.record_source_time
    encode = partial(cdr.encode, kind)
    decode = partial(cdr.decode, kind)
    clocked = any(item.message == "CLOCK" for item in scene.kinema_link.channels)
    stamp = partial(scene_time, scene) if clocked else time.time_ns

    if kind == "CLOCK":
        if incoming:
            return Binding(decode=decode, apply=lambda stamp, _frame: _set_frame(scene, stamp))
        return Binding(read=lambda _depsgraph: encode(scene_time(scene)))
    if kind == "TF":
        frame_id = _frame_name(channel.frame_id)
        targets = {}
        for target in channel.targets:
            obj = _object(scene, target.object)
            child = _frame_name(target.child_frame or obj.name)
            if child in targets or child == frame_id or obj in targets.values():
                raise ValueError("TF requires distinct objects and child frames")
            if incoming:
                _check_writable(obj)
                for name, default in POSE_PROPERTIES:
                    _check_property(obj, name, default)
            targets[child] = obj
        if not targets:
            raise ValueError("Add at least one object to the TF channel")
        if incoming:
            return Binding(decode=decode, apply=lambda value, record_at: _set_tf(
                frame_id, targets, value, record_at, use_source_time
            ))
        parent = _object(scene, channel.parent) if channel.parent is not None else None
        if parent in targets.values():
            raise ValueError("The parent object cannot be its own child")
        return Binding(read=lambda depsgraph: encode(
            _read_tf(scene, depsgraph, parent, cdr.Header(stamp(), frame_id), targets)
        ))

    obj = _object(scene, channel.object)
    if incoming:
        _check_writable(obj)
    if kind in {"JOINT_STATE", "TRAJECTORY"}:
        api = kinema_api.find()
        joints = _rig_joints(api, obj)
        names = tuple(joint.name for joint in joints)
        if kind == "TRAJECTORY":
            return Binding(trajectory=(api, obj, names, channel.frame_step))
        codec = cdr.JointPositions(names)
        if incoming:
            def apply_joint_state(sample, record_at):
                stamp, values = sample
                frame = record_at(stamp if use_source_time else None) if record_at else None
                _set_joints(api, obj, joints, values, frame)
                return frame

            return Binding(decode=codec.decode_stamped, apply=apply_joint_state)
        return Binding(read=lambda depsgraph: codec.encode(
            stamp(), _read_joints(api, obj, depsgraph)
        ))

    coerce = bool if kind == "BOOL" else float
    if incoming:
        name = channel.property_name
        _check_property(obj, name, coerce(0))

        def apply(value, record_at):
            if not math.isfinite(value):
                raise ValueError("Signal must be finite")
            frame = record_at() if record_at is not None else None
            _set_property(obj, name, coerce(value), frame)
            return frame

        return Binding(decode=decode, apply=apply)
    path = channel.path
    _scalar(obj, path)
    return Binding(read=lambda depsgraph: encode(
        coerce(_scalar(obj.evaluated_get(depsgraph), path))
    ))


def trajectory(scene, configuration):
    api, rig, names, step = configuration
    start, end = scene.frame_start, scene.frame_end
    if end < start:
        raise ValueError("Timeline end frame precedes its start")
    if (end - start + step - 1) // step >= 10_000:
        raise ValueError("Sample at most 10,000 frames per trajectory")
    frames = list(range(start, end + 1, step))
    if frames[-1] != end:
        frames.append(end)
    rate = fps(scene)
    previous = scene.frame_current, scene.frame_subframe
    points = []
    try:
        for frame in frames:
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            positions = _read_joints(api, rig, graph)
            points.append(cdr.TrajectoryPoint(round((frame - start) * cdr.NSEC / rate), positions))
    finally:
        scene.frame_set(previous[0], subframe=previous[1])
    message = cdr.JointTrajectory(cdr.Header(), names, tuple(points))
    return cdr.encode("TRAJECTORY", message)
