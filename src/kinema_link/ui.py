"""Channel presets and controls in the 3D View sidebar."""

from bpy.props import EnumProperty
from bpy.types import Operator, Panel, UIList

from . import runtime
from .properties import MESSAGES, is_subscriber


def _channel(scene):
    settings = scene.kinema_link
    index = settings.active_channel
    if index < len(settings.channels):
        return settings.channels[index]
    return None


class KINEMA_LINK_OT_channel_add(Operator):
    bl_idname = "kinema_link.channel_add"
    bl_label = "Add Channel"
    bl_options = {"UNDO"}

    message: EnumProperty(items=MESSAGES)

    @classmethod
    def poll(cls, context):
        return runtime.active is None and context.scene is not None

    def execute(self, context):
        settings = context.scene.kinema_link
        channel = settings.channels.add()
        settings.active_channel = len(settings.channels) - 1
        channel.message = self.message
        channel.name, channel.key = {
            "JOINT_STATE": ("Rig Joints", "joint_states"),
            "TF": ("Object Poses", "tf"),
            "TRAJECTORY": ("Rig Trajectory", "joint_trajectory"),
            "BOOL": ("Boolean Signal", "signals/bool"),
            "FLOAT64": ("Numeric Signal", "signals/value"),
            "CLOCK": ("Scene Clock", "clock"),
        }[self.message]
        channel.object = context.active_object
        if self.message == "TF":
            for obj in context.selected_objects:
                target = channel.targets.add()
                target.object = obj
                target.child_frame = "_".join(obj.name.split()).lstrip("/")
        return {"FINISHED"}


class KINEMA_LINK_OT_channel_remove(Operator):
    bl_idname = "kinema_link.channel_remove"
    bl_label = "Remove Channel"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        return (
            runtime.active is None and context.scene is not None
            and _channel(context.scene) is not None
        )

    def execute(self, context):
        settings = context.scene.kinema_link
        settings.channels.remove(settings.active_channel)
        settings.active_channel = max(0, settings.active_channel - 1)
        return {"FINISHED"}


class KINEMA_LINK_OT_target_add(Operator):
    bl_idname = "kinema_link.target_add"
    bl_label = "Add Transform Target"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        if runtime.active is not None or context.scene is None:
            return False
        channel = _channel(context.scene)
        return channel is not None and channel.message == "TF"

    def execute(self, context):
        target = _channel(context.scene).targets.add()
        target.object = context.active_object
        return {"FINISHED"}


class KINEMA_LINK_OT_target_remove(Operator):
    bl_idname = "kinema_link.target_remove"
    bl_label = "Remove Last Transform Target"
    bl_options = {"UNDO"}

    @classmethod
    def poll(cls, context):
        return KINEMA_LINK_OT_target_add.poll(context) and bool(_channel(context.scene).targets)

    def execute(self, context):
        targets = _channel(context.scene).targets
        targets.remove(len(targets) - 1)
        return {"FINISHED"}


class KINEMA_LINK_OT_connection(Operator):
    bl_idname = "kinema_link.connection"
    bl_label = "Toggle Kinema Link Connection"

    def execute(self, context):
        try:
            if runtime.active is None:
                runtime.start(context.scene)
            else:
                runtime.stop()
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class KINEMA_LINK_OT_record(Operator):
    bl_idname = "kinema_link.record"
    bl_label = "Toggle Recording"

    @classmethod
    def poll(cls, context):
        link = runtime.active
        return (
            link is not None and link.scene == context.scene
            and any(stream.kind != "CLOCK" for stream in link.incoming)
        )

    def execute(self, _context):
        link = runtime.active
        if link.recording is None:
            link.start_recording()
        else:
            link.recording = None
        return {"FINISHED"}


class KINEMA_LINK_OT_trajectory(Operator):
    bl_idname = "kinema_link.trajectory"
    bl_label = "Send Timeline Trajectory"

    @classmethod
    def poll(cls, context):
        link = runtime.active
        if link is None or link.scene != context.scene or link.recording:
            return False
        channel = _channel(context.scene)
        return channel is not None and channel.message == "TRAJECTORY"

    def execute(self, context):
        try:
            runtime.active.send_trajectory(context.scene.kinema_link.active_channel)
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        return {"FINISHED"}


class KINEMA_LINK_UL_channels(UIList):
    def draw_item(
        self, context, layout, _data, item, _icon, _active_data, _active_propname, index
    ):
        link = runtime.active
        icon = "IMPORT" if is_subscriber(item) else "EXPORT"
        if (
            link is not None and link.scene == context.scene
            and index < len(link.streams) and link.streams[index].error
        ):
            icon = "ERROR"
        layout.label(text=item.name, icon=icon)
        layout.label(text=item.key)


class KINEMA_LINK_PT_channels(Panel):
    bl_label = "Kinema Link"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Kinema Link"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.kinema_link
        link = runtime.active
        channel = _channel(context.scene)

        row = layout.row()
        row.operator("kinema_link.connection", text="Disconnect" if link else "Connect")
        row.operator(
            "kinema_link.record",
            text="Stop Recording" if link and link.recording else "Record",
            icon="REC",
        )
        if runtime.status:
            layout.label(text=runtime.status)
        if not context.preferences.system.use_online_access and not link:
            layout.label(text="Allow Online Access is required", icon="INFO")

        connection = layout.column()
        connection.enabled = link is None
        connection.prop(settings, "endpoint")
        connection.prop(settings, "poll_hz")
        connection.prop(settings, "extend_recording")
        row = layout.row()
        row.template_list(
            "KINEMA_LINK_UL_channels", "", settings, "channels", settings, "active_channel", rows=3
        )
        buttons = row.column(align=True)
        buttons.enabled = link is None
        buttons.operator_menu_enum("kinema_link.channel_add", "message", text="", icon="ADD")
        buttons.operator("kinema_link.channel_remove", text="", icon="REMOVE")
        if channel is None:
            return

        if link and link.scene == context.scene and settings.active_channel < len(link.streams):
            stream = link.streams[settings.active_channel]
            if stream.error:
                layout.label(text=stream.error, icon="ERROR")
        if channel.message == "TRAJECTORY":
            layout.operator("kinema_link.trajectory")
        config = layout.box()
        config.enabled = link is None
        config.prop(channel, "name")
        config.prop(channel, "message")
        if channel.message != "TRAJECTORY":
            config.prop(channel, "direction")
            config.prop(channel, "rate")
        if is_subscriber(channel) and channel.message in {"JOINT_STATE", "TF"}:
            config.prop(channel, "record_source_time")
        config.prop(channel, "key")
        if channel.message in {"JOINT_STATE", "TRAJECTORY", "BOOL", "FLOAT64"}:
            config.prop(channel, "object")
        if channel.message == "TRAJECTORY":
            config.prop(channel, "frame_step")
        if channel.message in {"BOOL", "FLOAT64"}:
            config.prop(channel, "path" if channel.direction == "PUB" else "property_name")
        if channel.message == "TF":
            config.prop(channel, "frame_id")
            if channel.direction == "PUB":
                config.prop(channel, "parent")
            for target in channel.targets:
                row = config.row()
                row.prop(target, "object", text="")
                row.prop(target, "child_frame")
            row = config.row()
            row.operator("kinema_link.target_add", text="Add Object", icon="ADD")
            row.operator("kinema_link.target_remove", text="", icon="REMOVE")


CLASSES = (
    KINEMA_LINK_OT_channel_add, KINEMA_LINK_OT_channel_remove,
    KINEMA_LINK_OT_target_add, KINEMA_LINK_OT_target_remove, KINEMA_LINK_OT_connection,
    KINEMA_LINK_OT_record, KINEMA_LINK_OT_trajectory, KINEMA_LINK_UL_channels,
    KINEMA_LINK_PT_channels,
)
