# Crosscut

A local, single-camera people counter and snapshot logger. A person counts when their bounding-box center appears inside the counting circle. Staying inside counts once; leaving and entering again adds another count. No face recognition or identity matching.

## Run

This checkout already has a Python 3.13 environment and the YOLO11 nano model installed. Double-click `launch.command` on macOS, or run:

```sh
cd /Users/kaanand/Documents/ChatGPT/Code/PassBy
./launch.command
```

The launcher opens **http://127.0.0.1:8000** in your browser. Press **Start** to open your default camera and begin counting. A green box labeled **Person #1**, **Person #2**, etc. follows each detected person. Each confirmed appearance inside the circle adds one count. The large number shows the current session; restarting the counter begins at zero while saved records remain on disk. Press **Stop** to release the camera.

The first camera use may require macOS camera permission for Codex or your terminal. The page shows an actionable error if it cannot open the camera. Tracking numbers apply within a session; they do not identify a person's real identity.

For a fresh checkout, install Python 3.11–3.13. The launcher creates `.venv` and installs dependencies if needed. Or install explicitly:

```sh
python3.13 -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/uvicorn app.api:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 3
```

Do not use `--reload` for camera operation or multiple server workers: there must be one capture engine. Dependency versions tested on this Mac are in `requirements-lock.txt` (platform-specific; the project dependency ranges support fresh installs).

## Count crossings in an uploaded video

1. Select **Upload video**, then **Choose video**. MP4, MOV, M4V, AVI, MKV, and WebM containers are accepted when the installed decoder can read them (up to 1 GB). If a codec is unsupported, export as H.264 MP4 and retry.
2. The first frame appears with a counting line. Drag the whole line or either endpoint. Drag elsewhere to draw a new line; arrow keys move a focused line.
3. Click **Count video**. Crosscut reads the entire file from the beginning, processing every frame as quickly as the machine allows. The preview shows person boxes and the selected line; the progress bar shows completed frames.
4. The result counts **crossings in either direction**, including return crossings. These are passes, not unique identities. Click **Export CSV** for this run, or review its snapshots and video timestamps in **History**.

**Stop** cancels processing and labels the result partial. **Count again** starts a new session from the beginning. Choose another file to analyze a different recording. Switching back to **Camera** restores the counting circle. One source runs at a time; stop processing before switching.

Uploads are copied only to the local app's `data/uploads/` directory, with a preview and metadata. They share the configured retention period (default 7 days); the currently selected upload is kept available while selected. No uploaded footage is sent to a cloud service. Settings apply on this running server; results remain in History after a restart, and retained files can be reopened through **Recent clips** after a server restart.

This feature was browser-tested with a generated clip made from the public Ultralytics bus image; it is a functionality check, not a real-scene accuracy benchmark. Automated tests also decode a controlled AVI and verify a complete pair of opposite-direction crossings and saved snapshots.

## Video playback and drawing tools

The redesigned **Crosscut** workspace uses a centered masthead, a charcoal canvas, blue drawing tools, and amber counting controls. It opens in **Video studio**; **Live camera** remains available.

- **Playback:** play/pause, seek through the clip, choose 0.5×–2× speed, and toggle sound. Drawing tools pause playback for precise placement. During detection, the canvas shows the processing feed; afterward it returns to source playback. Detection boxes are shown during processing, not burned into the replay file.
- **Count line:** choose this tool to position the actual counting line. Other drawing tools are visual notes and do not alter detection or counts.
- **Pen / Box / Arrow / Text:** draw over any paused frame. Choose blue, amber, or rose ink. For text, type a label and click the canvas to place it.
- **Timing:** choose **Throughout the clip** or **Around this moment (2 seconds)** before drawing. Timed marks appear only near the chosen playback time.
- **Recent clips:** reopen a retained upload, its saved counting line, and its drawings after restarting the app.
- **Saving:** annotations save automatically to a validated local JSON sidecar for the uploaded clip and survive page reloads. **Undo** removes the most recent mark. **Export annotations** downloads editable JSON with the counting line and notes. The source video is unchanged; drawings are not yet exported as a burned-in movie.
- **Demo:** **Watch the demo** opens a 12-second illustrated walkthrough, with a downloadable MP4. It demonstrates the workflow with example counts, not measured accuracy. The asset is at `app/web/demo.mp4`; `scripts/build_demo.py` regenerates it with Pillow and FFmpeg.

FFmpeg is installed on this Mac. For fresh native installations, install it through your package manager (for example, `brew install ffmpeg` on macOS). The Docker image includes it. Crosscut makes a cached, browser-compatible H.264/AAC MP4 for playback, while counting reads the original upload. Preparing long clips may take time. Without FFmpeg, browser-supported MP4/WebM sources can be tried directly; other formats show an actionable playback error. Originals, playback copies, and annotation sidecars share the upload retention lifecycle.

The project directory and existing `passby.sqlite3` filename remain unchanged so existing records are preserved. The app, launcher, browser title, and exported files use Crosscut.

## Camera and advanced configuration

The default source is webcam index `0`. Camera mode keeps the counter, preview, circle adjustment, and Start/Stop controls. Video mode provides an upload and counting line. To change advanced options, stop the app and edit `config.yaml`, then relaunch:

- `source: 1` selects another USB camera.
- `source: /absolute/path/to/doorway.mp4` processes a recording.
- An RTSP/HTTP URL uses a network camera supported by OpenCV.
- `source: demo` enables the labeled animated demo. Demo records are kept separate from camera records.
- Use **Adjust circle** to drag the circle or move it with arrow keys. Resize it with the slider, then click **Done**. This works before or during capture. Changes are saved to `data/circle.json` and restored on relaunch. Editing the area starts fresh tracking in that area; people already inside can count again.
- `circle.center` and `circle.radius` in `config.yaml` set initial defaults. The saved circle preference takes precedence. Radius is a fraction of the shorter image dimension so the area stays circular.
- `snapshots: false` disables saved images. `retention_days` controls automatic cleanup.

Use a fixed camera looking at one doorway. API access to records and CSV exports remains available through `/api/events`, `/api/stats`, and `/api/export`. Do not commit camera passwords.

YOLO weights are downloaded once if missing. Internet access is needed for dependencies/model acquisition, not for video processing. To prepare a fresh checkout for offline use:

```sh
curl -fL https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt -o yolo11n.pt
```

The installed model can also be selected by a local path in `config.yaml`. Ultralytics synchronization is disabled and the UI uses no external fonts, scripts, or services. A network camera naturally still requires a connection to that camera. Native macOS is recommended for USB webcams; Docker Desktop does not directly expose the Mac webcam.

## What Level 1 includes

- YOLO person detection and persistent ByteTrack tracking.
- Confirmed circle entries, including people first detected inside, with boundary jitter protection, confirmed exits, and stale-track expiry. A tracked person can leave and re-enter repeatedly.
- Simple Start/Stop screen with a live MJPEG feed, person boxes, tracking numbers, counting circle, and session counter.
- A **History** button opens saved snapshots and sessions, with a session filter, pagination, and CSV export. Older line-counting events stay labeled as earlier line crossings.
- A circle flash, animated **+1** (or **+N** for simultaneous counts), and a brief confirmation appear when the total increases. Motion is reduced when the device requests it.
- Optional snapshots, scored by size, sharpness, and confidence, with padded crops. Each entry gets a new selection window. The image is selected from observations **up to the entry**, not from future frames. Tiny crops may have no snapshot; the count is still recorded.
- SQLite events, session IDs, source video timestamps, and redacted settings audit logs.
- Automatic deletion of old events, images, and settings logs on startup and every minute (default seven days). This is logical deletion, not secure disk erasure or backup deletion.
- Source failures shown in the dashboard; file sources finish at EOF. Restart is manual, avoiding silent recounting on replay.
- Loopback-only launch and Docker port mapping; Host, Origin, cross-site request, and snapshot filename checks. No account system. Do not expose it publicly.

```text
Camera / video → OpenCV capture → YOLO + ByteTrack → crossing state machine
                                                           ↓
                                              crop selection + SQLite
                                                           ↓
                                             FastAPI → local dashboard
```

Data is in `data/passby.sqlite3` and `data/snapshots/`. Set `PASSBY_DATA_DIR` to relocate it. Snapshots depict people: use an appropriate placement and retention policy. Count-only mode avoids saved images. Face blurring is not included in Level 1.

## Counting details and limits

The counting area is a true circle in image pixels. A person's bounding-box center must be inside for `circle.min_inside_frames` processed observations (default 3). They count once while inside. To count again, their center must leave beyond the circle plus its hysteresis margin for `circle.min_exit_frames` observations (default 3), then come back inside. This prevents small edge jitters from adding counts. An appearance shorter than the confirmation period may be missed.

Brief tracking gaps preserve counted state; IDs missing beyond `circle.max_gap_frames` expire. A person returning after tracking is lost can count again. Detection errors, ID changes, occlusion, crowds, poor light, and skipped frames can still miss or duplicate entries. Tracking numbers are not identities. Session totals are entries, not occupancy or unique people.

A restart starts fresh tracking but keeps event history. Replaying a recording adds another session. Event timestamps use wall-clock UTC; `source_seconds` refers to position in a recording. New circle events use `direction=entry` and `counting_mode=circle`; existing events retain their previous `in`/`out` labels and `counting_mode=line`.

## Verification and evaluation

```sh
.venv/bin/python -m pytest -q
```

The suite covers validated local uploads, video completion and cancellation, line selection, two-way recorded crossings, session exports, circle entries, re-entries, boundary jitter, track expiry, multiple people, retained legacy line behavior, retention, API controls, local access checks, CSV/snapshot delivery, and a synthetic end-to-end entry with snapshot persistence.

A separate real-model smoke check uses the public Ultralytics bus image:

```sh
curl -fL https://ultralytics.com/images/bus.jpg -o eval/fixtures/bus.jpg
.venv/bin/python -m eval.smoke_detector
```

The fixture directory exists in this checkout; create `eval/fixtures` first in a fresh one. This smoke check verifies detection/tracking execution, **not counting accuracy**. Sources: [Ultralytics tracking API](https://docs.ultralytics.com/modes/track/) and [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/).

For a real benchmark, record 5–10 short consented doorway clips, including groups, re-entries, circle-edge hovering, and poor lighting. Hand-label `source_seconds,direction` in a truth CSV, one row per confirmed appearance, with `direction` set to `entry`. Run each file once, download `/api/export`, and copy the relevant `session_id` from that CSV:

```sh
.venv/bin/python -m eval.compare events.csv truth.csv --session SESSION_ID --tolerance 1.0
```

This matches passes by direction within a time tolerance and reports precision, recall, extra/duplicate events, misses, and absolute count error. Report these separately; a matching total alone can hide mistakes. Run with snapshots and settings you intend to use. Record achieved FPS from `/api/status` and the device alongside the results; playback is paced to source FPS, so reported FPS is throughput including playback pacing, not maximum detector speed.

| Check | Current result |
| --- | --- |
| Automated suite | 52 passed |
| Public image, actual YOLO + ByteTrack | 4 tracked people detected in local smoke run |
| Browser UI | Circle dragging/resizing, entry feedback, session filtering, and saved snapshots verified in isolated demo |
| Real doorway counting accuracy | Not yet measured |
| Live webcam / RTSP | Camera could not be opened from this session; error and retry UI verified. Live detection awaits camera access. |
| Raspberry Pi / Docker image | Provided configuration; not yet runtime-verified |

## Docker

```sh
docker compose up --build
```

Starts with the default camera configuration, stores data in `./data`, and maps port 8000 to localhost only. Put recordings in `videos/` and configure their container paths as `/passby/videos/example.mp4` in `config.yaml`. For a browser-only Docker demo, set `source: demo` before starting. Linux USB cameras require the device mapping shown in `compose.yaml`. Docker setup needs network access to obtain dependencies and weights. For offline real detection, mount the predownloaded model into `/passby/yolo11n.pt`. Check the upstream Ultralytics licensing terms before redistributing a derived application.

Level 2 re-identification, multi-camera operation, occupancy estimation, authentication, and Raspberry Pi optimization remain future work.

## Public deployment

The Netlify publication is the static `site/` demo/download page. The Python/Torch counting engine runs locally and is not deployed as a Netlify function. `netlify.toml` points at the static site. Run `python scripts/package_publication.py` to regenerate the reviewed source download and `crosscut-netlify.zip` for Netlify Drop. Local recordings, snapshots, databases, model weights, virtual environments, and evaluation fixtures are excluded from publication. A manual Netlify Drop is a separate deployment from a GitHub push.

Published project locations:
- GitHub source: https://github.com/kaanand0819/Crosscut
- Netlify public demo: https://crosscut-ka.netlify.app/
- Portfolio project entry: https://kaanand-portfolio.netlify.app/#projects

The Netlify deployment contains only the public walkthrough site and media. The source download link points to GitHub. `--private-source` packages a walkthrough without public source links when the repository is private. Generated ZIP files remain excluded from Git.
