"""Render the app's 12-second illustrated walkthrough, entirely locally."""
from pathlib import Path
import math
import subprocess
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parent.parent
W,H,FPS=1280,720,24
FONT='/System/Library/Fonts/Supplemental/Arial.ttf'
BOLD='/System/Library/Fonts/Supplemental/Arial Bold.ttf'

def font(size,bold=False):
    try:
        return ImageFont.truetype(BOLD if bold else FONT,size)
    except OSError:
        return ImageFont.load_default(size=size)

bg='#14171d';panel='#1c2028';border='#343b48';blue='#7da5ff';amber='#f6b85c';ink='#eceef2';muted='#949dab'
steps=[('01 / BRING A CLIP','Start with something in motion.','Upload your video. Everything stays local.'),
       ('02 / DRAW THE LINE','Choose your point of view.','Position the line where people should count.'),
       ('03 / MAKE YOUR MARK','Give the footage some context.','Sketch, highlight an area, or leave a note.'),
       ('04 / FOLLOW THE FLOW','Play it back. Watch it add up.','Replay, scrub, and count crossings in both directions.'),
       ('05 / KEEP THE MOMENTS','Every count has a story.','Review the crossings and save your results.')]

def frame(t):
    image=Image.new('RGB',(W,H),bg);d=ImageDraw.Draw(image)
    step=min(4,int(t/2.4));phase=(t%2.4)/2.4
    title,heading,description=steps[step]
    d.text((54,38),'CROSSCUT',font=font(17),fill=muted)
    d.text((1040,40),'LOCAL / PRIVATE',font=font(11),fill=muted)
    d.line((54,75,1226,75),fill=border)
    d.text((54,111),title,font=font(12),fill=amber)
    d.text((54,142),heading,font=font(37),fill=ink)
    d.text((55,198),description,font=font(16),fill=muted)
    d.rounded_rectangle((54,250,926,622),radius=12,fill=panel,outline=border)
    d.rounded_rectangle((945,250,1226,622),radius=12,fill=panel,outline=border)
    d.text((972,279),'COUNTED THIS SESSION',font=font(11),fill=muted)
    count=0 if step<3 else min(3,1+int(phase*3)) if step==3 else 3
    d.text((970,310),str(count),font=font(86),fill=ink)
    d.rounded_rectangle((972,427,1198,465),radius=5,fill=amber)
    d.text((1042,437),'Count video' if step<3 else 'Complete',font=font(14),fill=bg)
    for x in range(76,908,40):d.line((x,270,x,600),fill='#242c37')
    for y in range(280,610,40):d.line((74,y,906,y),fill='#242c37')
    if step==0:
        # File card settles into the workspace.
        offset=int((1-min(1,phase*2))*55)
        d.rounded_rectangle((310,372+offset,664,471+offset),radius=9,fill='#293447',outline=blue)
        d.text((341,393+offset),'doorway.mp4',font=font(22),fill=ink)
        d.text((341,430+offset),'READY TO EXPLORE',font=font(11),fill=blue)
    else:
        for i,y in enumerate((370,490)):
            x=(205+i*250) if step<3 else int(170+((phase+i*.35)%1)*620)
            d.ellipse((x-12,y-47,x+12,y-23),fill=blue if i==0 else '#b0bed3')
            d.rounded_rectangle((x-17,y-18,x+17,y+30),radius=7,fill=blue if i==0 else '#b0bed3')
            d.line((x-8,y+22,x-12,y+53),fill=blue,width=8);d.line((x+8,y+22,x+12,y+53),fill=blue,width=8)
            if step>=3:
                d.rectangle((x-28,y-57,x+28,y+61),outline=blue,width=2)
                d.text((x-28,y-76),f'PERSON {i+1:02}',font=font(10),fill=blue)
        x=490+int((1-min(1,phase*2))*100) if step==1 else 490
        d.line((x,294,x,574),fill=amber,width=3)
        for y in (294,574):d.ellipse((x-5,y-5,x+5,y+5),fill=amber)
        if step>=2:
            extent=min(1,phase*2) if step==2 else 1
            d.line((650,325,650-int(115*extent),365+int(15*extent)),fill='#ef8a99',width=3)
            if extent>.8:
                d.line((535,380,553,360),fill='#ef8a99',width=3);d.line((535,380,562,380),fill='#ef8a99',width=3)
                d.text((653,299),'MAIN ENTRANCE',font=font(13),fill='#ef8a99')
        if step>=3:
            d.rounded_rectangle((82,578,895,605),radius=4,fill='#293447')
            d.line((125,592,125+int(715*(phase if step==3 else 1)),592),fill=blue,width=3)
            d.text((92,582),'Ⅱ' if step==3 else '▶',font=font(13),fill=ink)
    if step==4:
        d.text((972,494),'3 crossings',font=font(18),fill=blue)
        d.text((972,527),'Review history',font=font(13),fill=muted)
        d.text((972,552),'Export CSV',font=font(13),fill=muted)
    d.line((54,660,1226,660),fill=border)
    for i in range(5):
        d.rounded_rectangle((55+i*46,684,86+i*46,687),radius=1,fill=amber if i==step else border)
    d.text((754,677),'ILLUSTRATED WALKTHROUGH / EXAMPLE COUNTS',font=font(10),fill=muted)
    return image

out=ROOT/'app/web/demo.mp4'
process=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-vcodec','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','fast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
try:
    for n in range(12*FPS):process.stdin.write(frame(n/FPS).tobytes())
finally:
    process.stdin.close()
assert process.wait()==0
frame(6.5).save(ROOT/'app/web/demo-poster.jpg',quality=92)
print(out)
