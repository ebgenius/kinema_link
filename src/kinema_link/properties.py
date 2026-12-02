"""Channel configuration persisted on each scene."""

from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Object, PropertyGroup

from .transport import DEFAULT_ENDPOINT

MESSAGES = [
    ("JOINT_STATE", "JointState", "Kinema armature joints in radians and metres"),
    ("TF", "TFMessage", "A group of object transforms"),
    ("TRAJECTORY", "JointTrajectory", "Send a sampled animation from the timeline"),
    ("BOOL", "Bool", "One Boolean signal"),
    ("FLOAT64", "Float64", "One numeric signal"),
    ("CLOCK", "Clock", "Send or follow the scene time"),
]


def is_subscriber(channel):
    return channel.message != "TRAJECTORY" and channel.direction == "SUB"


def _publish_trajectory(channel, _context):
    if channel.message == "TRAJECTORY" and channel.direction != "PUB":
        channel.direction = "PUB"


class KinemaLinkTransformTarget(PropertyGroup):
    object: PointerProperty(type=Object)
    child_frame: StringProperty(name="Child Frame")


class KinemaLinkChannel(PropertyGroup):
    name: StringProperty(name="Name", default="Channel")
    direction: EnumProperty(
        name="Direction",
        items=[("PUB", "Publish", "Read Blender"), ("SUB", "Subscribe", "Drive Blender")],
    )
    message: EnumProperty(name="Message", items=MESSAGES, update=_publish_trajectory)
    record_source_time: BoolProperty(
        name="Record Source Time",
        description="Use a nonzero scene-time header while following an incoming clock",
        default=True,
    )
    key: StringProperty(name="Zenoh Key", description="Concrete Zenoh key without a leading slash")
    rate: FloatProperty(name="Max Rate (Hz)", default=60, min=1, max=1000)
    object: PointerProperty(name="Object", type=Object)
    path: StringProperty(
        name="RNA Path or Custom Property",
        default='["signal"]',
        description="Scalar RNA path relative to the object, e.g. location[0] or [\"signal\"]",
    )
    property_name: StringProperty(name="Custom Property", default="signal", maxlen=63)
    frame_id: StringProperty(name="Parent Frame", default="world")
    parent: PointerProperty(name="Parent Object", type=Object)
    targets: CollectionProperty(type=KinemaLinkTransformTarget)
    frame_step: IntProperty(name="Sample Every N Frames", default=1, min=1)


class KinemaLinkSettings(PropertyGroup):
    endpoint: StringProperty(name="Connect Endpoint", default=DEFAULT_ENDPOINT)
    channels: CollectionProperty(type=KinemaLinkChannel)
    active_channel: IntProperty(default=0, min=0)
    poll_hz: FloatProperty(name="Max Poll Rate (Hz)", default=60, min=1, max=120)
    extend_recording: BoolProperty(name="Extend End Frame While Recording", default=True)


CLASSES = (KinemaLinkTransformTarget, KinemaLinkChannel, KinemaLinkSettings)
