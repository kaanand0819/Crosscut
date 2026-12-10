import csv
import io
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread
from urllib.parse import unquote
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from uuid import uuid4
from fastapi.responses import FileResponse, Response, StreamingResponse
from .config import CircleConfig, Config, LineConfig, ROOT, load_config
from .db import Database
from .engine import Engine
from .annotations import AnnotationDocument
from .videos import Videos, EXTENSIONS, MAX_UPLOAD_BYTES

WEB = Path(__file__).parent / "web"

class VideoSelection(BaseModel):
    line: LineConfig


def create_app(config=None, data_dir=None):
    config = config or load_config()
    db = Database(Path(data_dir or os.environ.get("PASSBY_DATA_DIR", ROOT / "data")))
    preferences = db.folder / "circle.json"
    if preferences.exists():
        try:
            config.circle = CircleConfig.model_validate_json(preferences.read_text())
        except (ValueError, OSError):
            pass  # A damaged preference file falls back to validated config.
    engine = Engine(config,db)
    camera_config = config.model_copy(deep=True)
    videos = Videos(db.folder)
    cleanup_stop = Event()

    def cleanup_loop():
        while not cleanup_stop.wait(60):
            db.cleanup(engine.config.retention_days)
            videos.cleanup(engine.config.retention_days,engine.config.video_id)

    @asynccontextmanager
    async def lifespan(app):
        db.cleanup(engine.config.retention_days)
        videos.cleanup(engine.config.retention_days,engine.config.video_id)
        cleaner=Thread(target=cleanup_loop,daemon=True)
        cleaner.start()
        yield
        engine.stop()
        cleanup_stop.set()
        cleaner.join(timeout=2)

    app = FastAPI(title="Crosscut", lifespan=lifespan)
    app.state.engine, app.state.db = engine, db
    app.state.videos = videos

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Reject remote hosts and browser requests from other origins.
        host=request.url.hostname
        if host not in {"localhost","127.0.0.1","::1","testserver"}:
            return Response("Crosscut is available on localhost only",403)
        origin=request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return Response("Cross-origin requests are disabled",403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return Response("Cross-site requests are disabled",403)
        response = await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self'; frame-ancestors 'none'"
        return response

    @app.get("/")
    def home():
        return FileResponse(WEB/"index.html")

    @app.get("/assets/{name}")
    def asset(name: str):
        if name in {"style.css", "app.js"}:
            return FileResponse(WEB/name)
        if name in {"demo.mp4", "demo-poster.jpg", "sample.mp4", "sample.jpg"}:
            return FileResponse(WEB/"media"/name)
        raise HTTPException(404)

    @app.get("/api/videos")
    def recent_videos():
        return videos.recent()

    @app.post("/api/videos")
    async def upload_video(request: Request):
        name=Path(unquote(request.headers.get("x-filename","video.mp4")).replace("\\","/")).name[:200]
        suffix=Path(name).suffix.lower()
        if suffix not in EXTENSIONS:
            raise HTTPException(415,"Choose an MP4, MOV, AVI, MKV, or WebM video.")
        length=request.headers.get("content-length")
        if length and (not length.isdigit() or int(length)>MAX_UPLOAD_BYTES):
            raise HTTPException(413,"Choose a video smaller than 1 GB.")
        video_id=uuid4().hex
        path=videos.folder/(video_id+suffix)
        size=0
        try:
            with path.open("wb") as output:
                async for chunk in request.stream():
                    size+=len(chunk)
                    if size>MAX_UPLOAD_BYTES:
                        raise HTTPException(413,"Choose a video smaller than 1 GB.")
                    await run_in_threadpool(output.write,chunk)
            if not size:
                raise HTTPException(400,"The video is empty. Choose another file.")
            info=await run_in_threadpool(videos.probe,path,name,video_id)
            return info
        except ValueError as exc:
            videos.discard(video_id)
            raise HTTPException(422,str(exc)) from exc
        except BaseException:
            videos.discard(video_id)
            raise

    @app.get("/api/videos/{video_id}/playback")
    def video_playback(video_id: str):
        try:
            path=videos.playback(video_id)
            return FileResponse(path,media_type='video/webm' if path.suffix=='.webm' else 'video/mp4')
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.get("/api/videos/{video_id}/annotations")
    def get_annotations(video_id: str):
        try:
            return videos.annotations(video_id)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @app.put("/api/videos/{video_id}/annotations")
    def put_annotations(video_id: str, value: AnnotationDocument):
        try:
            return videos.save_annotations(video_id,value)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @app.get("/api/videos/{video_id}/preview")
    def video_preview(video_id: str):
        try:
            videos.get(video_id)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc
        return FileResponse(videos.folder/(video_id+".jpg"),media_type="image/jpeg")

    @app.get("/api/videos/{video_id}")
    def video_info(video_id: str):
        try:
            return videos.get(video_id)[0]
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @app.post("/api/videos/{video_id}/select")
    def select_video(video_id: str, value: VideoSelection):
        try:
            info,path=videos.get(video_id)
            with engine.lock:
                next_config=engine.config.model_copy(deep=True)
                next_config.source=str(path)
                next_config.video_id=video_id
                next_config.video_name=info["name"]
                next_config.counting_mode="line"
                next_config.realtime_video=False
                next_config.frame_skip=0
                next_config.line=value.line
                engine.configure(next_config)
                videos.save_line(video_id,value.line)
                engine.frame_size=(info["width"],info["height"])
            return engine.status()
        except ValueError as exc:
            raise HTTPException(409 if "Stop the counter" in str(exc) else 404,str(exc)) from exc

    @app.post("/api/camera")
    def select_camera():
        try:
            with engine.lock:
                next_config=camera_config.model_copy(deep=True)
                next_config.circle=engine.config.circle.model_copy(deep=True)
                next_config.counting_mode="circle"
                next_config.video_id=None
                next_config.video_name=None
                engine.configure(next_config)
            return engine.status()
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.get("/api/status")
    def status():
        return engine.status()

    @app.get("/api/config")
    def get_config():
        return engine.config.model_dump()

    @app.put("/api/config")
    def set_config(value: Config):
        try:
            engine.configure(value)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
        return value.model_dump()

    @app.put("/api/circle")
    def set_circle(value: CircleConfig):
        # Atomic replacement leaves the previous preference intact on failure.
        with engine.lock:
            try:
                temporary = preferences.with_suffix(".tmp")
                temporary.write_text(value.model_dump_json())
                temporary.replace(preferences)
            except OSError as exc:
                raise HTTPException(500,"Could not save the circle. Check data folder permissions.") from exc
            return engine.set_circle(value)

    @app.get("/api/sessions")
    def sessions(limit: int = Query(50,ge=1,le=200)):
        return db.sessions(engine.config.source == "demo",limit)

    @app.post("/api/start")
    async def start():
        # An async route executes on the main event-loop thread. OpenCV's
        # macOS authorization dialog cannot be opened from a worker thread.
        try:
            started = engine.start(prepare_camera=sys.platform == "darwin" and isinstance(engine.config.source, int))
        except RuntimeError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not started:
            raise HTTPException(409,"Counter is already active")
        return engine.status()

    @app.post("/api/stop")
    def stop():
        if not engine.stop():
            raise HTTPException(409,"Waiting for camera read to finish. Try again shortly.")
        return engine.status()

    @app.get("/api/stats")
    def stats():
        return db.stats(engine.config.source == "demo")

    @app.get("/api/events")
    def events(limit: int = Query(60,ge=1,le=500), session_id: str | None = Query(None,max_length=64), offset: int = Query(0,ge=0)):
        return db.events(limit,engine.config.source == "demo",session_id,offset)

    @app.get("/api/export")
    def export(session_id: str | None = Query(None,max_length=64)):
        def rows():
            # Cursor iteration avoids loading the complete history into memory.
            with db.connect() as conn:
                query="SELECT id,timestamp,session_id,track_id,direction,confidence,camera_id,source_seconds,synthetic,counting_mode FROM events WHERE synthetic=?"
                args=[int(engine.config.source == "demo")]
                if session_id:
                    query+=" AND session_id=?"
                    args.append(session_id)
                cursor=conn.execute(query+" ORDER BY timestamp",args)
                out=io.StringIO()
                writer=csv.writer(out)
                writer.writerow([c[0] for c in cursor.description])
                yield out.getvalue()
                for row in cursor:
                    out.seek(0);out.truncate(0)
                    writer.writerow(tuple(row))
                    yield out.getvalue()
        return StreamingResponse(rows(), media_type="text/csv",headers={"Content-Disposition":"attachment; filename=crosscut-events.csv"})

    @app.get("/api/snapshots/{name}")
    def snapshot(name: str):
        if len(name) != 36 or not name.endswith(".jpg") or any(c not in "0123456789abcdef" for c in name[:-4]):
            raise HTTPException(404)
        path=db.snapshots/name
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path,media_type="image/jpeg")

    @app.get("/api/stream")
    def stream():
        def frames():
            while True:
                with engine.lock:
                    jpeg=engine.jpeg
                    active=engine.state in {"starting","running","stopping"}
                if jpeg:
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"+jpeg+b"\r\n"
                if not active:
                    break
                time.sleep(.08)
        return StreamingResponse(frames(),media_type="multipart/x-mixed-replace; boundary=frame")

    return app

app = create_app()
