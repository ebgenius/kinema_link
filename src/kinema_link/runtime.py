"""Main-thread session lifetime, polling, publishing, and recording."""

import time
from dataclasses import dataclass
from functools import partial

import bpy
from bpy.app.handlers import persistent

from . import bindings, transport
from .properties import is_subscriber

FRAME_MAX = 1_048_574


@dataclass
class Stream:
    name: str
    key: str
    kind: str
    binding: bindings.Binding
    period: float
    endpoint: object = None
    next_at: float = 0.0
    pending: bool = True
    error: str = ""


class Link:
    def __init__(self, scene):
        if not bpy.app.online_access:
            raise ValueError("Enable Blender's Allow Online Access to connect")
        settings = scene.kinema_link
        self.scene = scene
        self.incoming = []
        self.outgoing = []
        self.streams = []
        self.recording = None
        self.record_frame = None
        self.sampling = False
        self.receiving = False
        self.playback_frame = None
        self.clock = None
        keys = set()
        for channel in settings.channels:
            key = channel.key.strip()
            if not key or key.startswith("/") or "*" in key or key in keys:
                raise ValueError(f"{channel.name}: choose a unique, concrete Zenoh key")
            keys.add(key)
            try:
                binding = bindings.bind(scene, channel)
            except (ValueError, TypeError, RuntimeError) as error:
                raise ValueError(f"{channel.name}: {error}") from error
            stream = Stream(channel.name, key, channel.message, binding, 1 / channel.rate)
            self.streams.append(stream)
            incoming = is_subscriber(channel)
            (self.incoming if incoming else self.outgoing).append(stream)
            if incoming and channel.message == "CLOCK":
                if self.clock is not None:
                    raise ValueError("Only one incoming clock can drive a scene")
                self.clock = stream

        if not self.streams:
            raise ValueError("Add at least one channel")
        if self.clock and any(stream.kind == "CLOCK" for stream in self.outgoing):
            raise ValueError("Choose either an incoming or an outgoing clock")
        if self.clock:
            self.incoming.remove(self.clock)
            self.incoming.insert(0, self.clock)
        endpoint = settings.endpoint.strip()
        if not endpoint:
            raise ValueError("Enter a Zenoh connect endpoint")

        self.session = transport.connect(endpoint)
        try:
            for stream in self.incoming:
                stream.endpoint = transport.subscribe(self.session, stream.key)
            for stream in self.outgoing:
                stream.endpoint = transport.publisher(
                    self.session, stream.key, block=stream.kind == "TRAJECTORY"
                )
        except Exception:
            self.session.close()
            raise

    def start_recording(self):
        if not any(stream.kind != "CLOCK" for stream in self.incoming):
            raise ValueError("Recording requires an incoming joint, pose, or signal channel")
        self.record_frame = None
        self.recording = (time.monotonic(), self.scene.frame_current)

    def publish(self, graph):
        now = time.monotonic()
        for stream in self.outgoing:
            if stream.binding.read is None or not stream.pending or now < stream.next_at:
                continue
            stream.next_at = now + stream.period
            stream.pending = False
            try:
                stream.endpoint.put(stream.binding.read(graph))
                stream.error = ""
            except Exception as error:
                stream.error = str(error)

    def receive(self, now):
        from zenoh import SampleKind

        record_at = partial(self._record_frame, now) if self.recording is not None else None
        for stream in self.incoming:
            if now < stream.next_at:
                continue
            try:
                sample = stream.endpoint.try_recv()
                if sample is None:
                    continue
                stream.next_at = now + stream.period
                if sample.kind != SampleKind.PUT:
                    continue
                decoded = stream.binding.decode(sample.payload.to_bytes())
                frame = stream.binding.apply(decoded, record_at)
                stream.error = ""
                if frame is not None:
                    self.record_frame = frame
                    if self.scene.kinema_link.extend_recording and frame > self.scene.frame_end:
                        self.scene.frame_end = frame
            except Exception as error:
                stream.error = str(error)

    def _record_frame(self, now, stamp=None):
        if self.clock:
            if stamp:
                frame = round(bindings.frame_at_time(self.scene, stamp))
                if not -FRAME_MAX <= frame <= FRAME_MAX:
                    raise ValueError(
                        "Header stamp is outside Blender's frame range. "
                        "Turn off Record Source Time for wall-clock headers."
                    )
                return frame
            return round(self.scene.frame_current + self.scene.frame_subframe)
        start, frame = self.recording
        return frame + round((now - start) * bindings.fps(self.scene))

    def send_trajectory(self, index):
        stream = self.streams[index]
        self.sampling = True
        try:
            stream.endpoint.put(bindings.trajectory(self.scene, stream.binding.trajectory))
        finally:
            self.sampling = False


active = None
status = ""


def start(scene):
    global active, status
    if active is not None:
        raise ValueError("Kinema Link is already connected")
    active = Link(scene)
    try:
        bpy.app.timers.register(poll, first_interval=0.0)
    except Exception:
        stop()
        raise
    status = "Connected"


def stop(*, from_timer=False):
    global active, status
    link, active = active, None
    try:
        if link is not None:
            link.session.close()
    finally:
        if not from_timer and bpy.app.timers.is_registered(poll):
            bpy.app.timers.unregister(poll)
        status = "Disconnected"


def poll():
    global status
    link = active
    if link is None:
        return None
    try:
        context = bpy.context
        windows = context.window_manager.windows
        linked_windows = [window for window in windows if window.scene == link.scene]
        if not bpy.app.online_access or (windows and not linked_windows):
            stop(from_timer=True)
            return None
        scene = link.scene
        interval = 1 / min(scene.kinema_link.poll_hz, bindings.fps(scene))
        if bpy.app.is_job_running("RENDER"):
            return interval
        window = next((w for w in linked_windows if w == context.window), None)
        if window is None and linked_windows:
            window = linked_windows[0]
        playing = any(w.screen and w.screen.is_animation_playing for w in linked_windows)
        if playing and link.clock is None:
            playback_frame = (scene.frame_current, scene.frame_subframe)
            if playback_frame == link.playback_frame:
                return interval
            link.playback_frame = playback_frame
        else:
            link.playback_frame = None

        if window is not None:
            override = dict(window=window, area=None, region=None)
        elif context.scene != scene:
            override = dict(scene=scene, view_layer=scene.view_layers[0])
        else:
            override = {}
        with context.temp_override(**override):
            _poll_streams(link)
        return interval
    except Exception as error:
        stop(from_timer=True)
        status = str(error)
        return None


def _poll_streams(link):
    link.receiving = True
    try:
        link.receive(time.monotonic())
    finally:
        link.receiving = False
    if any(stream.pending and stream.binding.read is not None for stream in link.outgoing):
        link.publish(bpy.context.evaluated_depsgraph_get())


@persistent
def _scene_updated(scene, graph):
    link = active
    if (
        link is not None and scene == link.scene and not link.sampling
        and bpy.app.online_access and not bpy.app.is_job_running("RENDER")
    ):
        for stream in link.outgoing:
            stream.pending = True
        if not link.receiving:
            link.publish(graph)


@persistent
def _disconnect(*_args):
    stop()


HANDLERS = (
    (bpy.app.handlers.frame_change_post, _scene_updated),
    (bpy.app.handlers.depsgraph_update_post, _scene_updated),
    (bpy.app.handlers.load_pre, _disconnect),
    (bpy.app.handlers.undo_pre, _disconnect),
    (bpy.app.handlers.redo_pre, _disconnect),
)


def register():
    for callbacks, callback in HANDLERS:
        callbacks.append(callback)


def unregister():
    try:
        stop()
    finally:
        for callbacks, callback in HANDLERS:
            callbacks.remove(callback)
