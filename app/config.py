from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, model_validator
import yaml

ROOT = Path(__file__).resolve().parent.parent

class LineConfig(BaseModel):
    start: tuple[float, float] = (0.5, 0.12)
    end: tuple[float, float] = (0.5, 0.88)
    in_side: Literal[-1, 1] = -1
    hysteresis: float = Field(0.018, gt=0, le=0.2)
    min_track_frames: int = Field(3, ge=1, le=120)
    max_gap_frames: int = Field(30, ge=1, le=300)
    cooldown_seconds: float = Field(0.35, ge=0, le=30)

    @model_validator(mode="after")
    def valid_line(self):
        if any(not 0 <= v <= 1 for p in (self.start, self.end) for v in p):
            raise ValueError("Line endpoints must be between 0 and 1")
        if sum((a-b)**2 for a,b in zip(self.start, self.end)) < .0025:
            raise ValueError("Counting line must be at least 5% of the frame long")
        return self

class CircleConfig(BaseModel):
    center: tuple[float, float] = (0.5, 0.5)
    radius: float = Field(0.28, ge=0.05, le=0.5)
    hysteresis: float = Field(0.025, ge=0, le=0.1)
    min_inside_frames: int = Field(3, ge=1, le=120)
    min_exit_frames: int = Field(3, ge=1, le=120)
    max_gap_frames: int = Field(30, ge=1, le=300)

    @model_validator(mode="after")
    def valid_circle(self):
        if any(not 0 <= v <= 1 for v in self.center):
            raise ValueError("Circle center must be between 0 and 1")
        if self.hysteresis >= self.radius:
            raise ValueError("Circle hysteresis must be smaller than its radius")
        return self

class SnapshotConfig(BaseModel):
    padding: float = Field(.12, ge=0, le=1)
    min_size: int = Field(24, ge=1)
    jpeg_quality: int = Field(88, ge=1, le=100)

class Config(BaseModel):
    source: int | str = 0
    model: str = "data/models/yolo11n.pt"
    confidence: float = Field(.3, gt=0, le=1)
    resize_width: int = Field(960, ge=160, le=3840)
    frame_skip: int = Field(0, ge=0, le=30)
    snapshots: bool = True
    retention_days: int = Field(7, ge=1, le=365)
    counting_mode: Literal["circle", "line"] = "circle"
    realtime_video: bool = True
    video_id: str | None = None
    video_name: str | None = Field(None, max_length=200)
    line: LineConfig = Field(default_factory=LineConfig)
    circle: CircleConfig = Field(default_factory=CircleConfig)
    snapshot: SnapshotConfig = Field(default_factory=SnapshotConfig)

    @model_validator(mode="after")
    def valid_source(self):
        if isinstance(self.source, int) and self.source < 0:
            raise ValueError("Camera index must be nonnegative")
        if isinstance(self.source, str) and not self.source.strip():
            raise ValueError("Camera source cannot be empty")
        return self

def load_config(path: Path = ROOT / "config.yaml") -> Config:
    return Config.model_validate(yaml.safe_load(path.read_text()) or {})
