"""Build shared walkthrough media, the static site, or a Netlify ZIP.

Run from the project root: python tools/manage.py {demo,site,package}
"""
from pathlib import Path
import argparse
import shutil
import zipfile

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / 'app/web/media'


def build_site():
    output = ROOT / 'site/assets'
    output.mkdir(exist_ok=True)
    for name in ('demo.mp4', 'demo-poster.jpg', 'sample.mp4', 'sample.jpg'):
        shutil.copy2(MEDIA/name, output/name)
    return output


def package():
    build_site()
    output = ROOT / 'data/builds/crosscut-netlify.zip'
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((ROOT/'site').rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT/'site'))
    print(f'Netlify demo package: {output} ({output.stat().st_size:,} bytes)')


def demo():
    # Heavy dependencies stay optional for static site packaging on Netlify.
    import sys
    import json
    import subprocess
    import cv2
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    sys.path.insert(0, str(ROOT))
    from app.config import Config, LineConfig
    from app.detector import Detector
    from app.tracker import CrossingCounter

    line = LineConfig(start=(.5, .45), end=(.5, 1))
    detector = Detector(Config(model=str(ROOT/'data/models/yolo11n.pt')))
    counter = CrossingCounter(line)
    capture = cv2.VideoCapture(str(MEDIA/'sample.mp4'))
    assert capture.isOpened(), 'Sample video is missing or unreadable'
    source_fps = capture.get(cv2.CAP_PROP_FPS)
    frames, observations, counts, events = [], [], [], []
    count = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            frame = cv2.resize(frame, (960, 540))
            index = len(frames)
            tracks = detector.detect(frame)
            for track, (x1,y1,x2,y2), confidence in tracks:
                direction = counter.update(track, ((x1+x2)/1920, (y1+y2)/1080), index+1, index/source_fps)
                if direction:
                    count += 1
                    events.append({'source_seconds':round(index/source_fps,3),'direction':direction})
            counter.expire(index+1)
            frames.append(Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)))
            observations.append(tracks)
            counts.append(count)
    finally:
        capture.release()
    assert frames, 'Sample contains no video frames'
    report={'sample':'sample.mp4','frames':len(frames),'fps':source_fps,
            'line':line.model_dump(),'model_crossings':count,'events':events,
            'note':'Model output on this sample; not hand-labeled ground truth or an accuracy benchmark.'}
    report_path=ROOT/'data/builds/sample-check.json'
    report_path.parent.mkdir(parents=True,exist_ok=True)
    report_path.write_text(json.dumps(report,indent=2))

    def font(size,bold=False):
        path='/System/Library/Fonts/Supplemental/Arial'+(' Bold' if bold else '')+'.ttf'
        try:return ImageFont.truetype(path,size)
        except OSError:return ImageFont.load_default(size=size)

    bg='#14171d';panel='#1c2028';border='#343b48';blue='#7da5ff';amber='#f6b85c';ink='#eceef2';muted='#949dab'
    steps=[('01 / BRING A CLIP','Start with something in motion.','Try the bundled airport clip, or choose your own video.'),
           ('02 / FIND YOUR LINE','Choose where people count.','Drag the counting line through the path people take.'),
           ('03 / MAKE YOUR MARK','Give the footage some context.','Add notes, arrows, boxes, and drawings over the video.'),
           ('04 / FOLLOW THE FLOW','Watch the movement add up.','Actual person detections and crossing events from this clip.'),
           ('05 / KEEP THE MOMENTS','Every count has a story.','Replay the clip. Review history. Export your results.')]
    starts=(0,3,6,9,18,24)
    def frame_at(t):
        step=min(4,next((i for i in range(5) if starts[i]<=t<starts[i+1]),4))
        phase=(t-starts[step])/(starts[step+1]-starts[step])
        index=0 if step<2 else min(70,len(frames)-1) if step==2 else min(len(frames)-1,int(phase*len(frames))) if step==3 else len(frames)-1
        image=Image.new('RGB',(1280,720),bg);d=ImageDraw.Draw(image)
        d.text((54,38),'CROSSCUT',font=font(17),fill=muted);d.text((1040,40),'LOCAL / PRIVATE',font=font(11),fill=muted)
        d.line((54,75,1226,75),fill=border)
        title,heading,description=steps[step]
        d.text((54,111),title,font=font(12),fill=amber);d.text((54,142),heading,font=font(37),fill=ink);d.text((55,198),description,font=font(16),fill=muted)
        d.rounded_rectangle((54,250,926,622),radius=12,fill=panel,outline=border)
        d.rounded_rectangle((945,250,1226,622),radius=12,fill=panel,outline=border)
        shot=ImageOps.contain(frames[index],(870,370),Image.Resampling.LANCZOS)
        ox=54+(872-shot.width)//2;oy=251
        image.paste(shot,(ox,oy));d=ImageDraw.Draw(image)
        if step>=1:
            x=ox+shot.width*.5
            d.line((x,oy+shot.height*.45,x,oy+shot.height-1),fill=amber,width=3)
            for y in (oy+shot.height*.45,oy+shot.height-5):d.ellipse((x-5,y-5,x+5,y+5),fill=amber)
        if step==3:
            sx=shot.width/960;sy=shot.height/540
            for track,(x1,y1,x2,y2),confidence in observations[index]:
                box=(ox+x1*sx,oy+y1*sy,ox+x2*sx,oy+y2*sy)
                d.rectangle(box,outline=blue,width=2)
                d.text((box[0]+3,max(oy,box[1]-16)),f'PERSON {track}',font=font(10,True),fill=blue)
        if step==2:
            d.line((ox+shot.width*.72,oy+shot.height*.52,ox+shot.width*.53,oy+shot.height*.75),fill='#ef8a99',width=3)
            d.text((ox+shot.width*.61,oy+shot.height*.45),'CROSSING AREA',font=font(12,True),fill='#ef8a99')
        result=counts[index] if step>=3 else 0
        d.text((972,279),'COUNTED THIS SESSION',font=font(11),fill=muted)
        d.text((970,310),str(result),font=font(86),fill=ink)
        d.rounded_rectangle((972,427,1198,465),radius=5,fill=amber)
        d.text((1033,437),'Complete' if step==4 else 'Counting…' if step==3 else 'Count video',font=font(14),fill=bg)
        if step==4:
            d.text((972,494),f'{count} model crossings',font=font(16),fill=blue)
            d.text((972,527),'Review history',font=font(13),fill=muted);d.text((972,552),'Export CSV',font=font(13),fill=muted)
        else:
            d.text((972,500),'AIRPORT SAMPLE',font=font(11),fill=muted);d.text((972,527),'REAL FOOTAGE',font=font(13),fill=blue)
        d.line((54,660,1226,660),fill=border)
        for i in range(5):d.rounded_rectangle((55+i*46,684,86+i*46,687),radius=1,fill=amber if i==step else border)
        d.text((580,677),'WORKFLOW WALKTHROUGH / SAMPLE MODEL RESULTS',font=font(10),fill=muted)
        return image

    process=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-vcodec','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','24','-i','-','-an','-c:v','libx264','-preset','fast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(MEDIA/'demo.mp4')],stdin=subprocess.PIPE)
    try:
        for n in range(24*24):process.stdin.write(frame_at(n/24).tobytes())
    finally:process.stdin.close()
    assert process.wait()==0
    frame_at(13).save(MEDIA/'demo-poster.jpg',quality=92)
    print(json.dumps(report,indent=2))
    print('Walkthrough saved to app/web/media/demo.mp4')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('demo','site','package'))
    globals()[{'demo':'demo','site':'build_site','package':'package'}[parser.parse_args().command]]()
