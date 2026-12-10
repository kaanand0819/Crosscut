"""Compare one exported session with hand-labeled directional crossings."""
import argparse
import csv
import json


def compare(predicted, truth, tolerance=1.0):
    if tolerance < 0:
        raise ValueError('Tolerance must be nonnegative')
    matches=0
    for direction in ('in','out','entry'):
        actual=sorted(float(r['source_seconds']) for r in predicted if r['direction']==direction)
        expected=sorted(float(r['source_seconds']) for r in truth if r['direction']==direction)
        i=j=0
        while i<len(actual) and j<len(expected):
            delta=actual[i]-expected[j]
            if abs(delta)<=tolerance:
                matches+=1;i+=1;j+=1
            elif delta<0:
                i+=1
            else:
                j+=1
    return {'predicted_passes':len(predicted),'true_passes':len(truth),'matched':matches,
            'false_or_duplicate_passes':len(predicted)-matches,'missed_passes':len(truth)-matches,
            'precision':matches/len(predicted) if predicted else None,
            'recall':matches/len(truth) if truth else None,
            'absolute_count_error':abs(len(predicted)-len(truth)),
            'tolerance_seconds':tolerance}


def compare_main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events');parser.add_argument('truth')
    parser.add_argument('--session',required=True,help='session_id from exported CSV')
    parser.add_argument('--tolerance',type=float,default=1.0)
    args=parser.parse_args()
    with open(args.events,newline='') as f:
        events=[r for r in csv.DictReader(f) if r['session_id']==args.session]
    with open(args.truth,newline='') as f:
        truth=list(csv.DictReader(f))
    if not events:
        parser.error('No events found for that session; verify the export and session ID')
    if any(r['direction'] not in ('in','out','entry') for r in events+truth):
        parser.error('Directions must be in, out, or entry')
    print(json.dumps(compare(events,truth,args.tolerance),indent=2))




def smoke():
    """Run manually after fetching the public Ultralytics bus image and model."""
    import cv2
    from app.config import Config
    from app.detector import Detector

    image=cv2.imread('data/fixtures/bus.jpg')
    assert image is not None, 'Download data/fixtures/bus.jpg first (see README)'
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


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--smoke']:smoke()
    else:compare_main()
