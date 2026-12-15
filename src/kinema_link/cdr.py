"""ROS 2 plain CDR (XCDR1), with alignment relative to the encapsulated body."""

import struct
from dataclasses import dataclass, field

import numpy as np

NSEC = 1_000_000_000
MAX_PAYLOAD = 8 * 1024 * 1024
MAX_ITEMS = 65_536
LE = b"\x00\x01\x00\x00"


class WireError(ValueError):
    """A malformed or unsupported ROS message."""


@dataclass(frozen=True)
class Header:
    stamp: int = 0
    frame_id: str = ""


@dataclass(frozen=True)
class JointState:
    header: Header
    names: tuple[str, ...]
    position: tuple[float, ...] = ()
    velocity: tuple[float, ...] = ()
    effort: tuple[float, ...] = ()


@dataclass(frozen=True)
class Transform:
    header: Header
    child: str
    translation: tuple[float, float, float]
    rotation: tuple[float, float, float, float]


@dataclass(frozen=True)
class TrajectoryPoint:
    time: int
    positions: tuple[float, ...] = ()
    velocities: tuple[float, ...] = ()
    accelerations: tuple[float, ...] = ()
    effort: tuple[float, ...] = ()


@dataclass(frozen=True)
class JointTrajectory:
    header: Header
    names: tuple[str, ...]
    points: tuple[TrajectoryPoint, ...] = field(default_factory=tuple)


class Writer:
    def __init__(self):
        self.data = bytearray(LE)

    def align(self, n):
        self.data.extend(bytes((4 - len(self.data)) % n))

    def put(self, fmt, *values, alignment=4):
        self.align(alignment)
        self.data.extend(struct.pack("<" + fmt, *values))

    def count(self, size):
        if size > MAX_ITEMS:
            raise WireError("CDR sequence is too large")
        self.put("I", size)

    def string(self, value):
        data = value.encode("utf-8")
        if b"\x00" in data:
            raise WireError("CDR strings cannot contain NUL")
        self.count(len(data) + 1)
        self.data.extend(data + b"\x00")

    def strings(self, values):
        self.count(len(values))
        for value in values:
            self.string(value)

    def vector(self, values):
        self.count(len(values))
        if len(values):
            self.align(8)
            self.data.extend(np.asarray(values, dtype="<f8").tobytes())

    def time(self, ns):
        self.put("iI", *divmod(ns, NSEC))

    def header(self, value):
        self.time(value.stamp)
        self.string(value.frame_id)

    def finish(self):
        if len(self.data) > MAX_PAYLOAD:
            raise WireError("CDR payload is too large")
        return bytes(self.data)


class Reader:
    def __init__(self, payload):
        if not 4 <= len(payload) <= MAX_PAYLOAD or payload[:2] not in (b"\x00\x00", b"\x00\x01"):
            raise WireError("Expected a bounded plain CDR1 payload")
        self.data = memoryview(payload)
        self.order = "<" if payload[1] else ">"
        self.offset = 4

    def take(self, size, alignment=1):
        start = self.offset + (4 - self.offset) % alignment
        self.offset = start + size
        if self.offset > len(self.data):
            raise WireError("Truncated CDR payload")
        return self.data[start:self.offset]

    def get(self, fmt, alignment=4):
        return struct.unpack(self.order + fmt, self.take(struct.calcsize("<" + fmt), alignment))

    def count(self):
        size, = self.get("I")
        if size > MAX_ITEMS:
            raise WireError("CDR sequence is too large")
        return size

    def string(self):
        value = bytes(self.take(self.count()))
        if not value.endswith(b"\x00") or b"\x00" in value[:-1]:
            raise WireError("Invalid CDR string")
        try:
            return value[:-1].decode("utf-8")
        except UnicodeDecodeError as error:
            raise WireError("Invalid CDR string encoding") from error

    def strings(self):
        return tuple(self.string() for _ in range(self.count()))

    def vector(self):
        size = self.count()
        if not size:
            return np.empty(0, dtype=np.float64)
        return np.frombuffer(self.take(size * 8, 8), dtype=self.order + "f8")

    def time(self):
        return _nanoseconds(*self.get("iI"))

    def header(self):
        return Header(self.time(), self.string())

    def finish(self):
        # DDS serializers can include up to three trailing alignment octets.
        if len(self.data) - self.offset > 3:
            raise WireError("Unexpected data after CDR message")


def _nanoseconds(sec, nanosec):
    if nanosec >= NSEC:
        raise WireError("Nanosecond field out of range")
    return sec * NSEC + nanosec


def encode(kind, value):
    writer = Writer()
    if kind == "JOINT_STATE":
        writer.header(value.header)
        writer.strings(value.names)
        for array in (value.position, value.velocity, value.effort):
            writer.vector(array)
    elif kind == "TF":
        writer.count(len(value))
        for transform in value:
            writer.header(transform.header)
            writer.string(transform.child)
            writer.put("7d", *transform.translation, *transform.rotation, alignment=8)
    elif kind == "TRAJECTORY":
        writer.header(value.header)
        writer.strings(value.names)
        writer.count(len(value.points))
        for point in value.points:
            for array in (point.positions, point.velocities, point.accelerations, point.effort):
                writer.vector(array)
            writer.time(point.time)
    elif kind == "BOOL":
        writer.put("?", value, alignment=1)
    elif kind == "FLOAT64":
        writer.put("d", value, alignment=8)
    elif kind == "CLOCK":
        writer.time(value)
    else:
        raise WireError(f"Unknown message type {kind}")
    return writer.finish()


def decode(kind, payload):
    reader = Reader(payload)
    if kind == "JOINT_STATE":
        value = JointState(reader.header(), reader.strings(), *(_vector(reader) for _ in range(3)))
    elif kind == "TF":
        value = tuple(_transform(reader) for _ in range(reader.count()))
    elif kind == "TRAJECTORY":
        header, names = reader.header(), reader.strings()
        points = []
        for _ in range(reader.count()):
            arrays = [_vector(reader) for _ in range(4)]
            points.append(TrajectoryPoint(reader.time(), *arrays))
        value = JointTrajectory(header, names, tuple(points))
    elif kind == "BOOL":
        raw, = reader.get("B", 1)
        if raw > 1:
            raise WireError("Invalid CDR boolean")
        value = bool(raw)
    elif kind == "FLOAT64":
        value, = reader.get("d", 8)
    elif kind == "CLOCK":
        value = reader.time()
    else:
        raise WireError(f"Unknown message type {kind}")
    reader.finish()
    return value


def _vector(reader):
    return tuple(reader.vector().tolist())


def _transform(reader):
    header, child = reader.header(), reader.string()
    x, y, z, qx, qy, qz, qw = reader.get("7d", 8)
    return Transform(header, child, (x, y, z), (qx, qy, qz, qw))


class JointPositions:
    """Cache the ROS wire layout for the common positions-only joint stream."""

    def __init__(self, names, frame_id=""):
        self.names = tuple(names)
        writer = Writer()
        writer.header(Header(0, frame_id))
        writer.strings(self.names)
        writer.count(len(self.names))
        if self.names:
            writer.align(8)
        self.prefix = writer.finish()
        self.end = len(self.prefix) + 8 * len(self.names)
        self.suffix = bytes(8)  # empty velocity and effort sequences

    def encode(self, stamp, values):
        if len(values) != len(self.names):
            raise WireError("Joint names and positions have different lengths")
        return b"".join((
            LE,
            struct.pack("<iI", *divmod(stamp, NSEC)),
            self.prefix[12:],
            np.asarray(values, dtype="<f8").tobytes(),
            self.suffix,
        ))

    def decode(self, payload):
        return self.decode_stamped(payload)[1]

    def decode_stamped(self, payload):
        if (
            len(payload) == self.end + len(self.suffix)
            and payload[:2] == LE[:2]
            and payload[12:len(self.prefix)] == self.prefix[12:]
            and payload[self.end:] == self.suffix
        ):
            stamp = _nanoseconds(*struct.unpack_from("<iI", payload, 4))
            return stamp, np.frombuffer(
                payload, dtype="<f8", count=len(self.names), offset=len(self.prefix)
            )
        return self._decode_general(payload)

    def _decode_general(self, payload):
        reader = Reader(payload)
        stamp = reader.header().stamp
        names = reader.strings()
        positions = reader.vector()
        reader.vector()  # velocity
        reader.vector()  # effort
        reader.finish()
        if len(names) != len(positions) or len(set(names)) != len(names):
            raise WireError("JointState requires one position per unique name")
        if names == self.names:
            return stamp, positions
        indices = {name: index for index, name in enumerate(names)}
        try:
            return stamp, positions[[indices[name] for name in self.names]]
        except KeyError as error:
            raise WireError(f"JointState is missing joint {error.args[0]}") from error
