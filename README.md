# Crosscut

A local workspace for counting people in video and live camera footage. Upload a clip, position a counting line, replay and annotate it, then count crossings in both directions. Camera mode counts confirmed entries into an adjustable circle. Return passes count again; tracking numbers are temporary, not identities.

[Public demo](https://crosscut-ka.netlify.app/) · [GitHub source](https://github.com/kaanand0819/Crosscut) · [Portfolio](https://kaanand-portfolio.netlify.app/#projects)

## Start

Install Python **3.11–3.13** and **FFmpeg** (`brew install ffmpeg` on macOS), then double-click **launch.command**. It creates the environment, installs dependencies, and opens **http://127.0.0.1:8000**. Stop the server with Control-C.

For manual setup:

```sh
python3.13 -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/python -m app.launch
```

YOLO11 nano weights download on first real detection if missing and stay in `data/models/`. Dependency and model installation need internet access; processing runs locally. Camera access may require macOS permission for your terminal. Errors appear in the workspace with a retry option. Use one server worker; avoid `--reload` during camera operation.

## Try the sample or your own video

1. Open **Video studio → Try sample video** to load the bundled airport footage, or **Choose video** to upload your own. MP4, M4V, MOV, AVI, MKV, and WebM are accepted up to 1 GB when OpenCV supports their codec. Export an unsupported source as H.264 MP4.
2. Position the counting line by dragging its endpoints or the whole line. Drag elsewhere to draw a new line; arrow keys move a focused line. The sample starts with a vertical line through the lower half of the image, where people walk.
3. Use **Playback** to play, pause, seek, change speed (0.5×–2×), and toggle sound. Use **Count line** to edit the counting boundary.
4. Press **Count video**. Every frame is processed from the beginning, with person boxes and progress displayed. **Stop** produces a partial result; **Count again** starts a separate session.
5. Open **History** for snapshots, timestamps, and session filters, or **Export CSV** for the current run. **Recent clips** reopens retained uploads and their saved lines and drawings after restart.

The bundled sample is an optimized, silent 1280×720 copy of the user-provided `12903821-uhd_3840_2160_24fps.mp4` (about 8.55 seconds). The supplied original is left unchanged. It is an explicitly public demo asset; other local uploads remain excluded from Git and site builds. A local YOLO11 nano run with the sample's starting line produced **3 model crossings**. This is model output, not hand-labeled ground truth or an accuracy claim; settings, model versions, and tracking can change the result.

**Watch the demo** opens a 24-second walkthrough using this same footage. Its boxes and counts come from actual local detections. The dialog also lets you load the sample into the workspace. Detection boxes appear during processing; source playback is not modified.

## Draw and save notes

Choose **Pen**, **Box**, **Arrow**, or **Text**. Drawing tools pause playback for precise placement. Pick blue, amber, or rose ink; type a label before placing text. Choose **Throughout the clip** or **Around this moment (2 seconds)** for timing. Drawings are visual notes and never affect counts.

Notes save automatically as validated JSON alongside each local upload. **Undo** removes the latest mark, and **Export annotations** downloads editable notes and the counting line. Exports do not yet burn annotations into a video. FFmpeg creates cached H.264/AAC browser playback copies while counting reads the uploaded source. Without FFmpeg, supported MP4/WebM may play directly; other formats show a setup error.

## Live camera

Select **Live camera → Start**. Crosscut opens the default camera, draws person boxes and temporary tracking numbers, and counts each confirmed entry into the circle. Staying inside counts once; leaving and returning counts again. **Adjust circle** supports dragging, arrow keys, and a radius slider. Settings persist in `data/circle.json`; changing the area resets its tracking state. **Stop** releases the camera. Restarting begins a new session at zero and preserves history.

## Simple project layout

```text
launch.command   Start the local app
README.md        Setup and feature guide
config.yaml      Camera, detector, counting, and retention settings
pyproject.toml   Python dependencies and packaging
netlify.toml     Public demo deployment
app/             Counting engine, API, and one browser script
  web/media/     One shared copy of the sample and walkthrough
site/            Public page and stylesheet
  assets/        Generated media copies; ignored by Git
tools/          Build/evaluation commands, Docker, dependency lock
tests/          Automated regression checks
data/           Private runtime files, model weights, generated builds
```

Build outputs, evaluation fixtures, recordings, and model weights live under `data/`. The environment and Python caches are hidden/generated. Source modules stay separate where they represent distinct responsibilities. Existing databases and uploads retain their original names and remain available.

## Configuration and data

Stop the app before editing `config.yaml`:

- `source: 0` selects the default webcam; `1` selects another. A local file path or supported RTSP/HTTP URL selects an advanced source. Network cameras require network access. Do not commit camera passwords.
- `source: demo` enables labeled synthetic camera tracks without a model. These events remain marked synthetic.
- `model` defaults to `data/models/yolo11n.pt`; any compatible local model path can be supplied. Ultralytics synchronization is disabled.
- `confidence`, `resize_width`, and `frame_skip` control detection. Uploaded video mode processes every frame without playback pacing.
- `snapshots: false` provides count-only operation. Otherwise padded crops are scored by size, sharpness, and confidence using observations up to the entry; tiny crops may produce no image while retaining the count.
- `retention_days` defaults to 7. Events, images, settings logs, uploads, playback copies, previews, and annotations expire together on startup and during periodic cleanup; the currently selected clip stays available. This is logical deletion, not secure erasure or backup deletion.
- `circle.center`, `circle.radius`, hysteresis, and confirmation settings set initial camera defaults. Saved circle preferences take precedence. Radius is a fraction of the shorter image dimension, keeping a true circle.

Runtime files are in `data/passby.sqlite3`, `data/snapshots/`, and `data/uploads/`. Set `PASSBY_DATA_DIR` to relocate database/uploads/snapshots/preferences; the model uses its separately configured path. No face recognition, re-identification, or face blurring is provided. Place cameras appropriately and choose a suitable retention policy.

The app accepts local hosts and same-origin requests only, validates snapshots and uploaded names, and provides no account system. Launch binds to loopback. Do not expose the Python server publicly. The public Netlify site is a static demonstration, not the processing engine.

## Counting behavior and limits

Video mode uses finite-line crossings with a dead band, minimum track observations, cooldown, and stale-track expiry. Camera mode requires the box center to remain inside for 3 observations by default; a confirmed exit beyond the circle plus hysteresis rearms the track. Brief gaps preserve counted state. A track lost beyond the configured expiry can count again.

Counts represent passes/entries, not occupancy or unique people. Crowds, occlusion, low light, partial people, ID changes, brief appearances, and detector errors may miss or duplicate events. Session timestamps are UTC; `source_seconds` locates events within a recording. New circle events use `direction=entry` and `counting_mode=circle`; older directional events retain `in`/`out` and `line` labels. Replaying adds a new session rather than overwriting earlier results.

The count flashes and shows +1 or +N feedback; reduced-motion preferences are respected. APIs include `/api/events`, `/api/sessions`, `/api/stats`, and `/api/export`, with optional session filtering. CSV and snapshots remain available through History.

## Verify and rebuild

```sh
.venv/bin/python -m pytest -q
# Re-render the walkthrough using the actual bundled sample and detector:
.venv/bin/python tools/manage.py demo
# Build the public media copies and deployment ZIP:
python3 tools/manage.py package
```

The suite covers camera circle entries/re-entries, boundary jitter, track expiry, finite line crossings in both directions, upload validation, completion/cancellation, local access checks, playback ranges, retained annotations/lines, snapshots, sessions, exports, and the bundled sample upload. The latest suite has **53 passing tests**. The demo renderer writes a local model-run report to `data/builds/sample-check.json`.

Compare exported results with hand-labeled crossings:

```sh
.venv/bin/python -m tools.evaluate events.csv truth.csv --session SESSION_ID --tolerance 1.0
```

Truth CSV columns are `source_seconds,direction`, using `in`, `out`, or `entry`. Results include precision, recall, extra/duplicate events, missed events, and absolute count error. A matching total alone can hide mistakes. Record the model, configuration, hardware, and throughput alongside a real benchmark. For a separate real-detector smoke test, put the public Ultralytics bus image in `data/fixtures/bus.jpg`, then run `.venv/bin/python -m tools.evaluate --smoke`. This checks detection and the recorded-video EOF path, not real-scene accuracy. Live webcam, RTSP, Raspberry Pi, and Docker runtime accuracy have not been benchmarked here.

The dependency versions tested on this Mac are preserved in `tools/requirements-lock.txt` (platform-specific). For offline setup, install dependencies and pre-download the selected model into its configured path first.

## Docker and publishing

```sh
docker compose -f tools/compose.yaml up --build
```

Docker includes FFmpeg and maps port 8000 to localhost. Runtime data and configuration mount from the project root. Put optional recordings in `data/videos/` and select `/passby/data/videos/example.mp4` inside the container. Linux USB cameras can use the commented device mapping in `tools/compose.yaml`; Docker Desktop does not directly expose a Mac webcam. Native macOS is recommended. Docker needs network access for initial dependencies and weights. Review upstream Ultralytics licensing before distributing a derived application.

Netlify builds with `python tools/manage.py site` and publishes `site/`. Media comes from the single canonical `app/web/media/` directory. For a manual deployment, upload **data/builds/crosscut-netlify.zip** after running `package`. This ZIP contains only the public page, stylesheet, sample, and walkthrough. Source downloads link to the public GitHub repository; no source ZIP is stored on Netlify. Local recordings, snapshots, databases, model weights, evaluation fixtures, environments, and generated archives are excluded from Git.

A GitHub push and a manual Netlify Drop are separate operations; future pushes do not automatically redeploy a manually deployed site. Multi-camera operation, re-identification, occupancy, authentication, and Raspberry Pi optimization remain future work.
