"""Run manually after fetching the public Ultralytics bus image and model."""
import cv2
from app.config import Config
from app.detector import Detector

image=cv2.imread('eval/fixtures/bus.jpg')
assert image is not None, 'Download eval/fixtures/bus.jpg first (see README)'
detector=Detector(Config())
tracks=[]
for _ in range(5):
    tracks=detector.detect(image)
assert len(tracks)>=1, 'No person tracks in public test image'
print(f'Real detector smoke passed: {len(tracks)} person tracks. Not an accuracy benchmark.')

# Exercise the actual recorded-video capture + detection + worker + EOF path.
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from app.db import Database
from app.engine import Engine
with TemporaryDirectory() as folder:
    clip=Path(folder)/'still-test.avi'
    height,width=image.shape[:2]
    writer=cv2.VideoWriter(str(clip),cv2.VideoWriter_fourcc(*'MJPG'),10,(width,height))
    assert writer.isOpened()
    for _ in range(8):
        writer.write(image)
    writer.release()
    engine=Engine(Config(source=str(clip)),Database(Path(folder)/'data'))
    engine.start()
    deadline=monotonic()+60
    while engine.status()['state'] in ('starting','running') and monotonic()<deadline:
        sleep(.1)
    assert engine.stop()
    assert engine.error is None, engine.error
    assert engine.status()['state']=='finished', engine.status()
    assert engine.frame==8 and engine.jpeg
    print('Recorded-video pipeline smoke passed: 8 frames processed through EOF.')
