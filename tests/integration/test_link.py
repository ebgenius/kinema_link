"""Exercise scene bindings and Zenoh with real Blender data."""

import os
import socket
import sys
import threading
import time

import pytest

from tests.conftest import load, requires_bpy

pytestmark = requires_bpy


def _rig(scene):
    import bpy

    armature = bpy.data.armatures.new("Kinema Link test armature")
    rig = bpy.data.objects.new("Kinema Link test rig", armature)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name in ("turn", "slide"):
        bone = armature.edit_bones.new(name)
        bone.tail.y = 1
    bpy.ops.object.mode_set(mode="OBJECT")
    rig["kinema_rig"] = True
    for name in ("turn", "slide"):
        armature.bones[name]["kinema_joint"] = name
        rig.pose.bones[name].rotation_mode = "XYZ"
    armature.bones["slide"]["kinema_joint_type"] = "prismatic"
    return rig


def _channel(scene, kind, direction, key, obj=None):
    channel = scene.kinema_link.channels.add()
    channel.name = channel.key = key
    channel.message = kind
    channel.direction = direction
    channel.object = obj
    channel.rate = 1000
    return channel


def _router():
    import zenoh

    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        endpoint = f"tcp/127.0.0.1:{port.getsockname()[1]}"
    config = zenoh.Config.from_json5(
        '{mode: "router", listen: {endpoints: ["' + endpoint + '"]}, '
        'scouting: {multicast: {enabled: false}}}'
    )
    return zenoh.open(config), endpoint


def _wait(action):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if action():
            return
        time.sleep(0.01)
    pytest.fail("timed out waiting for Zenoh/Blender round trip")


@pytest.fixture
def kinema():
    import addon_utils
    import bpy

    source = os.environ.get("KINEMA_TEST_SRC")
    if source:
        sys.dont_write_bytecode = True
        sys.path.append(source)
    if wheels := os.environ.get("KINEMA_TEST_SITE"):
        sys.path.append(wheels)
    enabled = [name for name in bpy.context.preferences.addons.keys()
               if name.rpartition(".")[2] == "kinema"]
    if not enabled:
        module = "kinema" if source else os.environ.get("KINEMA_TEST_MODULE")
        if not module:
            pytest.skip("set KINEMA_TEST_MODULE or KINEMA_TEST_SRC to test Kinema's public API")
        if addon_utils.enable(module, default_set=True) is None:
            pytest.fail(f"could not enable Kinema module {module}")
    return load("kinema_api").find()


@pytest.fixture
def scene(clean_scene):
    clean_scene.kinema_link.channels.clear()
    yield clean_scene
    load("runtime").stop()
    clean_scene.kinema_link.channels.clear()


def test_rig_round_trip_and_recording(scene, tmp_path, kinema, monkeypatch):
    import bpy

    cdr, runtime, transport = (load(name) for name in ("cdr", "runtime", "transport"))
    rig = _rig(scene)
    scene.frame_start = 1
    scene.frame_set(1)
    calls = []
    read = kinema.joint_values
    write = kinema.set_joint_values

    def read_joints(obj):
        calls.append("read")
        return read(obj)

    def write_joints(obj, values):
        calls.append("write")
        return write(obj, values)

    monkeypatch.setattr(kinema, "joint_values", read_joints)
    monkeypatch.setattr(kinema, "set_joint_values", write_joints)
    _channel(scene, "JOINT_STATE", "SUB", "test/in", rig)
    _channel(scene, "JOINT_STATE", "PUB", "test/out", rig)
    router, scene.kinema_link.endpoint = _router()
    reader = transport.subscribe(router, "test/out")
    writer = transport.publisher(router, "test/in")
    try:
        assert bpy.app.online_access, "run the Blender test with --online-mode"
        threads = threading.enumerate()
        assert bpy.ops.kinema_link.connection() == {"FINISHED"}
        assert threading.enumerate() == threads
        assert bpy.app.timers.is_registered(runtime.poll)
        _wait(lambda: writer.matching_status.matching)
        runtime.active.start_recording()
        values = (0.25, 0.75)
        codec = cdr.JointPositions(("turn", "slide"))
        for value in (0.0, 0.125, values[0]):
            writer.put(codec.encode(0, (value, values[1])))

        def received():
            # Headless Blender has no event loop; call the registered timer body.
            assert runtime.poll() is not None
            return rig.pose.bones["turn"].rotation_euler.y == values[0]

        _wait(received)
        assert tuple(read(rig)) == values
        assert {"read", "write"} <= set(calls)
        link = runtime.active
        values = (0.5, 0.875)
        _receive(link, writer, link.incoming[0], codec.encode(0, values), now=link.recording[0] + 1)
        bpy.context.view_layer.update()
        assert tuple(read(rig)) == values
        assert scene.frame_current == 1
        graph = bpy.context.evaluated_depsgraph_get()
        assert tuple(read(rig.evaluated_get(graph))) == values
        recorded_frame = link.record_frame
        assert recorded_frame is not None

        def published():
            bpy.context.view_layer.update()
            sample = reader.try_recv()
            return sample is not None and tuple(codec.decode(sample.payload.to_bytes())) == values

        _wait(published)
        assert bpy.ops.kinema_link.connection() == {"FINISHED"}
        assert not bpy.app.timers.is_registered(runtime.poll)
        blend = tmp_path / "recorded.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=True)
        # Disturb the pose, then verify that native keyframes alone restore it.
        rig.pose.bones["turn"].rotation_euler.y = 0
        rig.pose.bones["slide"].location.y = 0
        scene.frame_set(recorded_frame)
        assert rig.pose.bones["turn"].rotation_euler.y == values[0]
        assert rig.pose.bones["slide"].location.y == values[1]
    finally:
        runtime.stop()
        router.close()


def test_pose_signal_clock(scene):
    import bpy

    bindings, cdr = load("bindings"), load("cdr")
    rig = _rig(scene)
    rig["signal"] = 0.5
    signal = _channel(scene, "FLOAT64", "PUB", "number", rig)
    graph = bpy.context.evaluated_depsgraph_get()
    assert cdr.decode("FLOAT64", bindings.bind(scene, signal).read(graph)) == 0.5
    assert cdr.decode("FLOAT64", bindings.bind(scene, signal).read(graph)) == rig["signal"]
    signal.direction = "SUB"
    bindings.bind(scene, signal).apply(32.0, None)
    assert rig["signal"] == 32.0

    boolean = _channel(scene, "BOOL", "SUB", "signal", rig)
    boolean.property_name = "contact"
    boolean_binding = bindings.bind(scene, boolean)
    boolean_binding.apply(True, lambda: 1)
    boolean_binding.apply(False, lambda: 2)
    scene.frame_set(1)
    assert rig["contact"] is True

    pose = _channel(scene, "TF", "PUB", "tf")
    row = pose.targets.add()
    row.object = rig
    row.child_frame = "rig"
    rig.location = (1.0, 2.0, 3.0)
    graph = bpy.context.evaluated_depsgraph_get()
    wire = bindings.bind(scene, pose).read(graph)
    transform, = cdr.decode("TF", wire)
    assert transform.translation == (1.0, 2.0, 3.0)
    pose.direction = "SUB"
    tf = bindings.bind(scene, pose)
    tf.apply((transform,), lambda _stamp: 2)
    assert tuple(rig["kinema_link_translation"]) == transform.translation
    assert tuple(rig["kinema_link_rotation"]) == transform.rotation
    later = cdr.Transform(transform.header, "rig", (4.0, 5.0, 6.0), transform.rotation)
    tf.apply((later,), lambda _stamp: 3)
    scene.frame_set(2)
    assert tuple(rig["kinema_link_translation"]) == transform.translation

    clock = _channel(scene, "CLOCK", "SUB", "clock")
    bindings.bind(scene, clock).apply(500_000_000, None)
    assert scene.frame_current == scene.frame_start + 12
    clock.direction = "PUB"
    wire = bindings.bind(scene, clock).read(graph)
    assert cdr.decode("CLOCK", wire) == 500_000_000



def test_trajectory(scene, kinema):
    from zenoh import CongestionControl

    bindings, cdr, runtime, transport = (
        load(name) for name in ("bindings", "cdr", "runtime", "transport")
    )
    rig = _rig(scene)
    scene.frame_start = 1
    scene.frame_set(13)
    kinema.set_joint_values(rig, [0.25, 0.75])
    animation = _channel(scene, "JOINT_STATE", "SUB", "traj", rig)
    animation.message = "TRAJECTORY"
    assert animation.direction == "PUB"
    # A saved channel from before the update callback still binds as Publish.
    animation.direction = "SUB"
    assert not load("properties").is_subscriber(animation)
    scene.frame_end = 6
    animation.frame_step = 2
    configuration = bindings.bind(scene, animation).trajectory
    trajectory = cdr.decode("TRAJECTORY", bindings.trajectory(scene, configuration))
    assert trajectory.names == ("turn", "slide")
    assert len(trajectory.points) == 4
    assert trajectory.points[0].positions == (0.25, 0.75)
    assert trajectory.points[-1].time == round(5 * cdr.NSEC / 24)
    assert scene.frame_current == scene.frame_start + 12

    _channel(scene, "JOINT_STATE", "PUB", "joints", rig)
    router, scene.kinema_link.endpoint = _router()
    subscriber = transport.subscribe(router, "traj")
    try:
        runtime.start(scene)
        link = runtime.active
        one_shot, streaming = link.outgoing
        assert one_shot.endpoint.congestion_control == CongestionControl.BLOCK
        assert streaming.endpoint.congestion_control == CongestionControl.DROP
        _wait(lambda: one_shot.endpoint.matching_status.matching)
        link.send_trajectory(0)

        def received():
            sample = subscriber.try_recv()
            if sample is None:
                return False
            assert cdr.decode("TRAJECTORY", sample.payload.to_bytes()) == trajectory
            return True

        _wait(received)
    finally:
        runtime.stop()
        router.close()


def _receive(link, writer, stream, payload, now=None):
    previous = stream.next_at
    now = max(time.monotonic(), previous) if now is None else now
    writer.put(payload)

    def received():
        link.receive(now)
        return stream.next_at > previous

    _wait(received)


def _curve(obj, path, index=0):
    return obj.animation_data.action.fcurve_ensure_for_datablock(obj, path, index=index)


def test_failed_signal_key_and_stopped_recording_leave_end_frame_alone(scene):
    import bpy

    cdr, runtime, transport = (load(name) for name in ("cdr", "runtime", "transport"))
    target = bpy.data.objects.new("Signal target", None)
    scene.collection.objects.link(target)
    _channel(scene, "FLOAT64", "SUB", "signal", target)
    scene.frame_start = 1
    scene.frame_end = 10
    scene.frame_set(1)
    router, scene.kinema_link.endpoint = _router()
    writer = transport.publisher(router, "signal")
    try:
        runtime.start(scene)
        link = runtime.active
        stream, = link.incoming
        _wait(lambda: writer.matching_status.matching)
        link.start_recording()
        _receive(link, writer, stream, cdr.encode("FLOAT64", 1.0), now=link.recording[0])
        assert link.record_frame == 1
        curve = _curve(target, '["signal"]')
        curve.lock = True
        now = stream.next_at
        link.recording = (now, 100)
        _receive(link, writer, stream, cdr.encode("FLOAT64", 2.0), now=now)
        assert "failed to insert keyframe" in stream.error
        assert target["signal"] == 2.0
        assert link.record_frame == 1
        assert scene.frame_end == 10
        assert [point.co.x for point in curve.keyframe_points] == [1]

        curve.lock = False
        _receive(link, writer, stream, cdr.encode("FLOAT64", 3.0), now=stream.next_at)
        assert not stream.error
        assert link.record_frame == scene.frame_end == 100
        bpy.context.view_layer.update()
        assert target["signal"] == 3.0
        graph = bpy.context.evaluated_depsgraph_get()
        assert target.evaluated_get(graph)["signal"] == 3.0
        assert scene.frame_current == 1
        assert bpy.ops.kinema_link.record() == {"FINISHED"}
        scene.frame_end = 20
        _receive(link, writer, stream, cdr.encode("FLOAT64", 4.0))
        assert scene.frame_end == 20
        assert [point.co.x for point in curve.keyframe_points] == [1, 100]
    finally:
        runtime.stop()
        router.close()


def test_scene_stamped_joint_keys_follow_the_sample(scene, kinema):
    cdr, runtime, transport = (load(name) for name in ("cdr", "runtime", "transport"))
    rig = _rig(scene)
    channel = _channel(scene, "JOINT_STATE", "SUB", "joints", rig)
    assert channel.record_source_time
    _channel(scene, "CLOCK", "SUB", "clock", None)
    codec = cdr.JointPositions(joint.name for joint in kinema.joints(rig))
    scene.frame_start = 1
    scene.frame_end = 5
    router, scene.kinema_link.endpoint = _router()
    clock_writer = transport.publisher(router, "clock")
    joints_writer = transport.publisher(router, "joints")
    try:
        runtime.start(scene)
        link = runtime.active
        clock_stream, joint_stream = link.incoming
        _wait(lambda: clock_writer.matching_status.matching)
        _wait(lambda: joints_writer.matching_status.matching)
        link.start_recording()
        _receive(link, clock_writer, clock_stream, cdr.encode("CLOCK", cdr.NSEC // 2))
        assert scene.frame_current == 13
        stamp = round(11 * cdr.NSEC / 24)
        _receive(link, joints_writer, joint_stream, codec.encode(stamp, (0.25, 0.75)))
        assert link.record_frame == scene.frame_end == 12
        assert scene.frame_current == 13
        _receive(link, joints_writer, joint_stream, codec.encode(0, (0.5, 0.875)))
        assert link.record_frame == scene.frame_end == 13
        path = rig.pose.bones["turn"].path_from_id("rotation_euler")
        curve = _curve(rig, path, 1)
        assert [tuple(point.co) for point in curve.keyframe_points] == [(12, 0.25), (13, 0.5)]
        wall_stamp = 1_800_000_000 * cdr.NSEC
        _receive(link, joints_writer, joint_stream, codec.encode(wall_stamp, (0.75, 0.95)))
        assert "Turn off Record Source Time" in joint_stream.error
        assert scene.frame_end == link.record_frame == 13
        assert tuple(kinema.joint_values(rig)) == (0.5, 0.875)

        curve.lock = True
        _receive(link, joints_writer, joint_stream, codec.encode(cdr.NSEC, (0.75, 0.95)))
        assert "failed to insert keyframe" in joint_stream.error
        assert link.record_frame == scene.frame_end == 13
    finally:
        runtime.stop()
        router.close()


def test_receive_error_only_affects_one_stream(scene, monkeypatch):
    import bpy
    cdr, runtime, transport = (load(name) for name in ("cdr", "runtime", "transport"))
    target = bpy.data.objects.new("Signal target", None)
    scene.collection.objects.link(target)
    _channel(scene, "FLOAT64", "SUB", "bad", target).property_name = "bad"
    _channel(scene, "FLOAT64", "SUB", "good", target).property_name = "good"
    router, scene.kinema_link.endpoint = _router()

    def missing_joint(_value, _record_at):
        raise KeyError("renamed joint")

    bad_writer = transport.publisher(router, "bad")
    good_writer = transport.publisher(router, "good")

    try:
        runtime.start(scene)
        link = runtime.active
        bad, good = link.incoming
        monkeypatch.setattr(bad.binding, "apply", missing_joint)
        _wait(lambda: bad_writer.matching_status.matching)
        _wait(lambda: good_writer.matching_status.matching)
        link.start_recording()
        for writer in (bad_writer, good_writer):
            writer.put(cdr.encode("FLOAT64", 3.0))

        def both_processed():
            assert runtime.poll() is not None
            return bad.error and target.get("good") == 3.0

        _wait(both_processed)
        assert runtime.active is link and link.recording is not None
        assert "renamed joint" in bad.error
        assert not good.error
    finally:
        runtime.stop()
        router.close()


def test_tf_parent_scale_does_not_change_rigid_displacement(scene):
    import bpy

    bindings, cdr = load("bindings"), load("cdr")
    root = bpy.data.objects.new("Scaled root", None)
    target = bpy.data.objects.new("Target", None)
    for obj in (root, target):
        scene.collection.objects.link(obj)
    root.location.x = 1
    root.rotation_euler.z = 1.57079632679
    root.scale = (2, 2, 2)
    target.location = (1, 2, 0)
    channel = _channel(scene, "TF", "PUB", "tf")
    channel.parent = root
    channel.targets.add().object = target
    graph = bpy.context.evaluated_depsgraph_get()
    sample, = cdr.decode("TF", bindings.bind(scene, channel).read(graph))
    assert sample.translation == pytest.approx((2, 0, 0), abs=1e-6)
    assert sample.rotation == pytest.approx((0, 0, -(0.5 ** 0.5), 0.5 ** 0.5))


def test_disables_session_on_load_and_undo(addon):
    import bpy

    runtime = load("runtime")
    assert bpy.types.Scene.kinema_link is not None
    assert runtime._disconnect in bpy.app.handlers.load_pre
    assert runtime._disconnect in bpy.app.handlers.undo_pre
    assert runtime._disconnect in bpy.app.handlers.redo_pre
