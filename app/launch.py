"""Start the local app and open its camera screen in the default browser."""
from threading import Thread
from time import monotonic, sleep
from urllib.request import urlopen
import json
import webbrowser
import uvicorn

URL = 'http://127.0.0.1:8000'


def open_when_ready():
    deadline = monotonic() + 20
    while monotonic() < deadline:
        try:
            with urlopen(URL + '/api/status', timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(URL)
                    return
        except OSError:
            pass
        sleep(.2)


def main():
    # Reopening the launcher brings the existing app back instead of starting
    # a second server that would compete for the camera and port.
    try:
        with urlopen(URL + '/api/status', timeout=1) as response:
            status = json.load(response)
            if isinstance(status, dict) and {'session_counts', 'session_id', 'synthetic'} <= status.keys():
                webbrowser.open(URL)
                return
    except (OSError, ValueError):
        pass
    Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run('app.api:app', host='127.0.0.1', port=8000, timeout_graceful_shutdown=3)


if __name__ == '__main__':
    main()
