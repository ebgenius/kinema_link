"""Compare Link's wire bytes with independent ROS-shaped pycdr2 IDL types."""

from dataclasses import dataclass

import pytest
from pycdr2 import IdlStruct
from pycdr2._support import Endianness
from pycdr2.types import float64, int32, sequence, uint32

from tests.conftest import load

cdr = load("cdr")


@dataclass
class Time(IdlStruct):
    sec: int32
    nanosec: uint32


@dataclass
class Header(IdlStruct):
    stamp: Time
    frame_id: str


@dataclass
class JointState(IdlStruct):
    header: Header
    name: sequence[str]
    position: sequence[float64]
    velocity: sequence[float64]
    effort: sequence[float64]


@dataclass
class Vector3(IdlStruct):
    x: float64
    y: float64
    z: float64


@dataclass
class Quaternion(IdlStruct):
    x: float64
    y: float64
    z: float64
    w: float64


@dataclass
class Transform(IdlStruct):
    translation: Vector3
    rotation: Quaternion


@dataclass
class TransformStamped(IdlStruct):
    header: Header
    child_frame_id: str
    transform: Transform


@dataclass
class TFMessage(IdlStruct):
    transforms: sequence[TransformStamped]


@dataclass
class JointTrajectoryPoint(IdlStruct):
    positions: sequence[float64]
    velocities: sequence[float64]
    accelerations: sequence[float64]
    effort: sequence[float64]
    time_from_start: Time


@dataclass
class JointTrajectory(IdlStruct):
    header: Header
    joint_names: sequence[str]
    points: sequence[JointTrajectoryPoint]


@dataclass
class Bool(IdlStruct):
    data: bool


@dataclass
class Float64(IdlStruct):
    data: float64


@dataclass
class Clock(IdlStruct):
    clock: Time


STAMP = -500_000_000
HEADER = cdr.Header(STAMP, "world")
ROS_HEADER = Header(Time(-1, 500_000_000), "world")
NAMES = ("a", "joint_02")
POSITION = (1.25, -2.5)
QUAT = (0.5, 0.5, 0.5, 0.5)


@pytest.mark.parametrize(("kind", "value", "reference"), [
    ("BOOL", True, Bool(True)),
    ("FLOAT64", -1e-5, Float64(-1e-5)),
    ("CLOCK", STAMP, Clock(ROS_HEADER.stamp)),
    (
        "JOINT_STATE",
        cdr.JointState(HEADER, NAMES, POSITION, (), (3.0, 0.0)),
        JointState(ROS_HEADER, list(NAMES), list(POSITION), [], [3.0, 0.0]),
    ),
    (
        "TF",
        (
            cdr.Transform(HEADER, "short", (1.0, 2.0, 3.0), QUAT),
            cdr.Transform(cdr.Header(), "another_child", (0.0, 0.0, 0.0), QUAT),
        ),
        TFMessage([
            TransformStamped(
                ROS_HEADER, "short", Transform(Vector3(1.0, 2.0, 3.0), Quaternion(*QUAT))
            ),
            TransformStamped(
                Header(Time(0, 0), ""), "another_child",
                Transform(Vector3(0.0, 0.0, 0.0), Quaternion(*QUAT)),
            ),
        ]),
    ),
    (
        "TRAJECTORY",
        cdr.JointTrajectory(HEADER, NAMES, (
            cdr.TrajectoryPoint(0, (0.0, 0.0)),
            cdr.TrajectoryPoint(1_250_000_000, POSITION, (0.5,), (), (42.0,)),
        )),
        JointTrajectory(ROS_HEADER, list(NAMES), [
            JointTrajectoryPoint([0.0, 0.0], [], [], [], Time(0, 0)),
            JointTrajectoryPoint(list(POSITION), [0.5], [], [42.0], Time(1, 250_000_000)),
        ]),
    ),
])
def test_cdr1_interoperates(kind, value, reference):
    payload = cdr.encode(kind, value)
    little = reference.serialize(endianness=Endianness.Little, use_version_2=False)
    big = reference.serialize(endianness=Endianness.Big, use_version_2=False)
    assert payload == little
    assert type(reference).deserialize(payload) == reference
    assert cdr.decode(kind, little) == value
    assert cdr.decode(kind, big) == value
    with pytest.raises(cdr.WireError):
        cdr.decode(kind, little[:-1])


def test_joint_positions_fast_and_reordered():
    codec = cdr.JointPositions(NAMES)
    wire = codec.encode(STAMP, POSITION)
    assert wire == cdr.encode("JOINT_STATE", cdr.JointState(cdr.Header(STAMP), NAMES, POSITION))
    stamp, values = codec.decode_stamped(wire)
    assert stamp == STAMP
    assert tuple(values) == POSITION
    assert tuple(codec.decode(wire)) == POSITION
    reference = JointState(ROS_HEADER, [*NAMES[::-1], "extra"], [*POSITION[::-1], 0.0], [], [])
    stamp, values = codec.decode_stamped(reference.serialize(endianness=Endianness.Big))
    assert stamp == STAMP
    assert tuple(values) == POSITION
    missing = cdr.encode("JOINT_STATE", cdr.JointState(HEADER, ("a",), (1.0,)))
    with pytest.raises(cdr.WireError, match="missing joint"):
        codec.decode(missing)
    duplicated = cdr.encode("JOINT_STATE", cdr.JointState(HEADER, ("a", "a"), POSITION))
    with pytest.raises(cdr.WireError, match="unique"):
        codec.decode(duplicated)


def test_reject_invalid_wire_format():
    for payload in (b"", b"\x00\x07\x00\x00", cdr.LE + b"\x02"):
        with pytest.raises(cdr.WireError):
            cdr.decode("BOOL", payload)
    with pytest.raises(cdr.WireError, match="too large"):
        cdr.decode("TF", cdr.LE + b"\xff\xff\xff\xff")
