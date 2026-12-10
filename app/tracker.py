"""Finite line crossing with a dead band, confirmation and repeat passes."""
from dataclasses import dataclass
from math import hypot
from .config import LineConfig

@dataclass
class State:
    side: int
    point: tuple[float, float]
    last_seen: int
    observations: int = 1
    last_crossing: float = -1e30

class CrossingCounter:
    def __init__(self, config: LineConfig):
        self.config = config
        self.states: dict[int, State] = {}

    def update(self, track_id: int, point: tuple[float, float], frame: int, seconds: float):
        c = self.config
        ax, ay = c.start
        bx, by = c.end
        dx, dy = bx-ax, by-ay
        length = hypot(dx, dy)
        distance = (dx*(point[1]-ay) - dy*(point[0]-ax))/length
        side = 1 if distance > c.hysteresis else -1 if distance < -c.hysteresis else 0
        s = self.states.get(track_id)
        if s is None or frame - s.last_seen > c.max_gap_frames:
            self.states[track_id] = State(side, point, frame)
            return None
        s.last_seen = frame
        s.observations += 1
        if not side:
            return None
        result = None
        if s.side and s.side != side:
            # Interpolate the crossing against the finite segment, not its extension.
            px, py = s.point
            previous = (dx*(py-ay)-dy*(px-ax))/length
            t = previous / (previous-distance)
            ix, iy = px+t*(point[0]-px), py+t*(point[1]-py)
            projection = ((ix-ax)*dx+(iy-ay)*dy)/(length*length)
            if (0 <= projection <= 1 and s.observations >= c.min_track_frames
                    and seconds-s.last_crossing >= c.cooldown_seconds):
                result = "in" if side == c.in_side else "out"
                s.last_crossing = seconds
        s.side, s.point = side, point
        return result

    def expire(self, frame: int):
        for track_id in list(self.states):
            if frame-self.states[track_id].last_seen > self.config.max_gap_frames:
                del self.states[track_id]


@dataclass
class CircleState:
    last_seen: int
    inside_frames: int = 0
    outside_frames: int = 0
    counted: bool = False


class CircleCounter:
    """Count confirmed appearances inside a circle; rearm after confirmed exit.

    Radius is measured against the shorter image dimension. A person's box
    center must be inside. The outer exit band prevents boundary jitter from
    creating repeat entries. New tracks first appearing inside also count.
    """
    def __init__(self, config):
        self.config = config
        self.states = {}

    def update(self, track_id, point, frame, seconds=0, frame_size=(1, 1)):
        c = self.config
        width, height = frame_size
        distance = hypot((point[0]-c.center[0])*width,
                         (point[1]-c.center[1])*height)/min(width, height)
        state = self.states.get(track_id)
        if state is None or frame-state.last_seen > c.max_gap_frames:
            state = self.states[track_id] = CircleState(frame)
        state.last_seen = frame
        if distance <= c.radius:
            state.inside_frames += 1
            state.outside_frames = 0
            if not state.counted and state.inside_frames >= c.min_inside_frames:
                state.counted = True
                return "entry"
        elif distance > c.radius+c.hysteresis:
            state.inside_frames = 0
            state.outside_frames += 1
            if state.outside_frames >= c.min_exit_frames:
                state.counted = False
        else:
            state.inside_frames = 0
            state.outside_frames = 0
        return None

    def expire(self, frame):
        for track_id in list(self.states):
            if frame-self.states[track_id].last_seen > self.config.max_gap_frames:
                del self.states[track_id]
