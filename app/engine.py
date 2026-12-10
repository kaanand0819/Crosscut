from datetime import datetime, timezone
from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic
from uuid import uuid4
import cv2
from .capture import Capture
from .config import Config
from .detector import Detector
from .snapshots import BestCrop
from .tracker import CircleCounter, CrossingCounter

class Engine:
    def __init__(self, config: Config, db):
        self.config, self.db = config, db
        self.lock = RLock()
        self.stop_event = Event()
        self.thread = None
        self.jpeg = None
        self.state = "idle"
        self.error = None
        self.fps = 0.0
        self.frame = 0
        self.frame_size = (960, 540)
        self.total_frames = 0
        self.source_seconds = 0.0
        self.duration_seconds = 0.0
        self.circle_revision = 0
        self.session_id = None
        self.session_counts = {"in":0,"out":0,"entry":0}

    def status(self):
        with self.lock:
            return {"state":self.state,"error":self.error,"fps":round(self.fps,1),
                    "frame":self.frame,"synthetic":self.config.source == "demo",
                    "session_id":self.session_id,"session_counts":dict(self.session_counts),
                    "frame_size":self.frame_size,"circle":self.config.circle.model_dump(),
                    "circle_revision":self.circle_revision,
                    "counting_mode":self.config.counting_mode,"line":self.config.line.model_dump(),
                    "video_id":self.config.video_id,"video_name":self.config.video_name,
                    "total_frames":self.total_frames,"source_seconds":round(self.source_seconds,2),
                    "duration_seconds":round(self.duration_seconds,2),
                    "progress":min(1,self.frame/self.total_frames) if self.total_frames else None}

    def start(self, prepare_camera=False):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return False
            self.stop_event.clear()
            self.state, self.error, self.jpeg = "starting", None, None
            self.fps, self.frame = 0, 0
            self.total_frames, self.source_seconds, self.duration_seconds = 0, 0.0, 0.0
            self.session_id = uuid4().hex
            self.session_counts = {"in":0,"out":0,"entry":0}
            capture = None
            if prepare_camera:
                # macOS must run the first camera permission request on the
                # server's main thread, before handing capture to the worker.
                try:
                    capture = Capture(self.config.source)
                except RuntimeError as exc:
                    self.state, self.error = "error", str(exc)
                    raise
            self.thread = Thread(target=self._run, args=(capture,), name="crosscut-capture", daemon=True)
            self.thread.start()
            return True

    def stop(self):
        with self.lock:
            self.stop_event.set()
            thread = self.thread
            if thread and thread.is_alive():
                self.state = "stopping"
        if thread:
            thread.join(timeout=10)
        return not (thread and thread.is_alive())

    def configure(self, config):
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError("Stop the counter before changing settings")
            self.config = config
            self.jpeg = None
            self.frame, self.fps = 0, 0
            self.total_frames, self.source_seconds, self.duration_seconds = 0, 0.0, 0.0
            self.state, self.error, self.session_id = "idle", None, None
            self.session_counts = {"in":0,"out":0,"entry":0}

    def set_circle(self, circle):
        with self.lock:
            self.config.circle = circle.model_copy(deep=True)
            self.circle_revision += 1
            if self.session_id:
                self.db.log_config(self.session_id, self.config)
            return circle.model_dump()

    def _run(self, capture=None):
        try:
            with self.lock:
                cfg = self.config.model_copy(deep=True)
                revision = self.circle_revision
            if capture is None:
                capture = Capture(cfg.source)
            detector = None if capture.demo else Detector(cfg)
            counter = CircleCounter(cfg.circle) if cfg.counting_mode == "circle" else CrossingCounter(cfg.line)
            crops = {}
            self.db.log_config(self.session_id,cfg)
            with self.lock:
                self.state = "running"
            with self.lock:
                self.total_frames = capture.total_frames
                self.duration_seconds = capture.total_frames/capture.fps if capture.total_frames else 0
            started = monotonic()
            processed = 0
            last_cleanup = started
            while not self.stop_event.is_set():
                tick = monotonic()
                ok, frame, detections = capture.read()
                if not ok:
                    if capture.file:
                        if capture.total_frames and capture.frame_number-1 < capture.total_frames-1:
                            raise RuntimeError("The video ended before all frames could be decoded. Try exporting it as MP4 and uploading again.")
                        with self.lock:
                            self.state = "finished"
                        break
                    raise RuntimeError("Camera connection ended. Check the source, then restart.")
                index = capture.frame_number
                seconds = capture.position_seconds if capture.file else (index-1)/capture.fps if capture.demo else monotonic()-started
                if (index-1) % (cfg.frame_skip+1):
                    if capture.demo or (capture.file and cfg.realtime_video):
                        self.stop_event.wait(1/capture.fps)
                    continue
                if frame.shape[1] > cfg.resize_width:
                    frame = cv2.resize(frame,(cfg.resize_width,round(frame.shape[0]*cfg.resize_width/frame.shape[1])))
                    # Synthetic coordinates are generated at 960 pixels.
                    if capture.demo:
                        scale=cfg.resize_width/960
                        detections=[(i,tuple(v*scale for v in b),c) for i,b,c in detections]
                if detector:
                    detections = detector.detect(frame)
                height,width = frame.shape[:2]
                with self.lock:
                    self.frame_size = (width, height)
                    if cfg.counting_mode == "circle" and revision != self.circle_revision:
                        cfg.circle = self.config.circle.model_copy(deep=True)
                        revision = self.circle_revision
                        counter = CircleCounter(cfg.circle)
                        crops.clear()
                now = datetime.now(timezone.utc).isoformat()
                for track_id,box,confidence in detections:
                    best = crops.setdefault(track_id,BestCrop())
                    best.consider(frame,box,confidence,cfg.snapshot)
                    x1,y1,x2,y2=box
                    point = ((x1+x2)/2/width,(y1+y2)/2/height)
                    direction = counter.update(track_id,point,index,seconds,(width,height)) if cfg.counting_mode == "circle" else counter.update(track_id,point,index,seconds)
                    if direction:
                        event_id = uuid4().hex
                        snapshot_path = None
                        if cfg.snapshots and best.image is not None:
                            snapshot_path = event_id+".jpg"
                            if not cv2.imwrite(str(self.db.snapshots/snapshot_path),best.image,[cv2.IMWRITE_JPEG_QUALITY,cfg.snapshot.jpeg_quality]):
                                raise RuntimeError("Could not save snapshot; check disk space and folder permissions.")
                        try:
                            self.db.insert({"id":event_id,"timestamp":now,"session_id":self.session_id,
                                "track_id":track_id,"direction":direction,"snapshot_path":snapshot_path,
                                "confidence":confidence,"camera_id":"demo" if capture.demo else "video-"+cfg.video_id if cfg.video_id else "camera-1",
                                "source_seconds":seconds,"synthetic":int(capture.demo),"counting_mode":cfg.counting_mode})
                        except Exception:
                            if snapshot_path:
                                (self.db.snapshots/snapshot_path).unlink(missing_ok=True)
                            raise
                        with self.lock:
                            self.session_counts[direction] += 1
                        # Every pass gets its own crop selection window.
                        crops[track_id]=BestCrop()
                    cv2.rectangle(frame,(int(x1),int(y1)),(int(x2),int(y2)),(255,165,125),2)
                    cv2.putText(frame,f"Person #{track_id}",(int(x1),max(18,int(y1)-8)),cv2.FONT_HERSHEY_SIMPLEX,.5,(238,199,177),1)
                counter.expire(index)
                for track_id in list(crops):
                    if track_id not in counter.states:
                        del crops[track_id]
                if cfg.counting_mode == "circle":
                    center = (round(cfg.circle.center[0]*width), round(cfg.circle.center[1]*height))
                    radius = round(cfg.circle.radius*min(width,height))
                    cv2.circle(frame,center,radius,(92,184,246),2,cv2.LINE_AA)
                else:
                    a = (round(cfg.line.start[0]*width),round(cfg.line.start[1]*height))
                    b = (round(cfg.line.end[0]*width),round(cfg.line.end[1]*height))
                    cv2.line(frame,a,b,(92,184,246),2,cv2.LINE_AA)
                ok,jpeg=cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,82])
                if ok:
                    with self.lock:
                        self.jpeg=jpeg.tobytes()
                processed+=1
                with self.lock:
                    self.frame=index
                    self.source_seconds=seconds
                    self.fps=processed/max(monotonic()-started,.01)
                if monotonic()-last_cleanup > 60:
                    self.db.cleanup(cfg.retention_days)
                    last_cleanup=monotonic()
                if capture.demo or (capture.file and cfg.realtime_video):
                    self.stop_event.wait(max(0,1/capture.fps-(monotonic()-tick)))
            with self.lock:
                if self.state not in ("finished","error"):
                    self.state="stopped"
        except Exception as exc:
            # Avoid echoing credentials or private file paths from library errors.
            message = str(exc) if type(exc) is RuntimeError else f"{type(exc).__name__}: capture or model processing failed. Check dependencies, model, and source."
            with self.lock:
                self.error=message
                self.state="error"
        finally:
            if capture:
                capture.close()
