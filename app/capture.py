import cv2
import numpy as np

class Capture:
    def __init__(self, source):
        self.demo = source == "demo"
        self.frame_number = 0
        self.cap = None
        self.total_frames = 0
        self.position_seconds = 0.0
        if self.demo:
            self.fps = 24.0
            self.file = False
        else:
            self.file = isinstance(source,str) and "://" not in source
            self.cap = cv2.VideoCapture(source, cv2.CAP_ANY, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000]) if isinstance(source,str) and "://" in source else cv2.VideoCapture(source)
            if not self.cap.isOpened():
                self.cap.release()
                raise RuntimeError("Could not open the camera. Allow camera access for Codex or your terminal in System Settings > Privacy & Security > Camera, close other apps using it, then press Start again." if isinstance(source, int) else "Could not open this video or stream. Check the source in config.yaml, then press Start again.")
            rate = self.cap.get(cv2.CAP_PROP_FPS)
            self.fps = rate if 0 < rate < 240 else 24.0
            self.total_frames = max(0,int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))) if self.file else 0

    def read(self):
        self.frame_number += 1
        if not self.demo:
            ok, frame = self.cap.read()
            self.position_seconds = max(0,self.cap.get(cv2.CAP_PROP_POS_MSEC)/1000)
            return ok, frame, None
        frame = np.full((540,960,3),(31,38,38),dtype=np.uint8)
        for x in range(0,960,60):
            cv2.line(frame,(x,0),(x,540),(42,49,49),1)
        for y in range(0,540,60):
            cv2.line(frame,(0,y),(960,y),(42,49,49),1)
        tracks=[]
        t = self.frame_number/self.fps
        # Continuous deterministic trajectories cross, leave, and cross back.
        for i,(y,color,offset) in enumerate([(185,(138,211,191),0),(345,(124,178,231),3)]):
            phase=(t+offset)%16
            x=100+760*(phase/8 if phase < 8 else (16-phase)/8)
            box=(x-25,y-60,x+25,y+60)
            cv2.circle(frame,(int(x),y-40),17,color,-1)
            cv2.rectangle(frame,(int(x-22),y-18),(int(x+22),y+45),color,-1)
            cv2.line(frame,(int(x-12),y+35),(int(x-15),y+60),color,9)
            cv2.line(frame,(int(x+12),y+35),(int(x+15),y+60),color,9)
            tracks.append((i+1,box,.99))
        cv2.putText(frame,"SYNTHETIC DEMO / NO CAMERA",(24,35),cv2.FONT_HERSHEY_SIMPLEX,.6,(170,185,185),1,cv2.LINE_AA)
        return True,frame,tracks

    def close(self):
        if self.cap is not None:
            self.cap.release()
