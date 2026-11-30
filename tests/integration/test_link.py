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
        recorded_frame = runtime.active.record_frame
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
    boolean_binding.apply(True, 1)
    boolean_binding.apply(False, 2)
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
    tf.apply((transform,), 2)
    assert tuple(rig["kinema_link_translation"]) == transform.translation
    assert tuple(rig["kinema_link_rotation"]) == transform.rotation
    tf.apply((cdr.Transform(transform.header, "rig", (4.0, 5.0, 6.0), transform.rotation),), 3)
    scene.frame_set(2)
    assert tuple(rig["kinema_link_translation"]) == transform.translation

    clock = _channel(scene, "CLOCK", "SUB", "clock")
    bindings.bind(scene, clock).apply(500_000_000, None)
    assert scene.frame_current == scene.frame_start + 12
    clock.direction = "PUB"
    wire = bindings.bind(scene, clock).read(graph)
    assert cdr.decode("CLOCK", wire) == 500_000_000



def test_trajectory(scene, kinema):
    bindings, cdr = load("bindings"), load("cdr")
    rig = _rig(scene)
    scene.frame_start = 1
    scene.frame_set(13)
    kinema.set_joint_values(rig, [0.25, 0.75])
    animation = _channel(scene, "TRAJECTORY", "PUB", "traj", rig)
    scene.frame_end = 6
    animation.frame_step = 2
    configuration = bindings.bind(scene, animation).trajectory
    trajectory = cdr.decode("TRAJECTORY", bindings.trajectory(scene, configuration))
    assert trajectory.names == ("turn", "slide")
    assert len(trajectory.points) == 4
    assert trajectory.points[0].positions == (0.25, 0.75)
    assert trajectory.points[-1].time == round(5 * cdr.NSEC / 24)
    assert scene.frame_current == scene.frame_start + 12


def test_disables_session_on_load_and_undo(addon):
    import bpy

    runtime = load("runtime")
    assert bpy.types.Scene.kinema_link is not None
    assert runtime._disconnect in bpy.app.handlers.load_pre
    assert runtime._disconnect in bpy.app.handlers.undo_pre
    assert runtime._disconnect in bpy.app.handlers.redo_pre
