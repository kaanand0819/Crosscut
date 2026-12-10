import cv2
from .config import SnapshotConfig

class BestCrop:
    def __init__(self):
        self.score = -1.0
        self.image = None

    def consider(self, frame, box, confidence, config: SnapshotConfig):
        x1,y1,x2,y2 = map(int,box)
        w,h = x2-x1,y2-y1
        if min(w,h) < config.min_size:
            return
        pad = config.padding
        height,width = frame.shape[:2]
        crop = frame[max(0,int(y1-h*pad)):min(height,int(y2+h*pad)), max(0,int(x1-w*pad)):min(width,int(x2+w*pad))]
        if not crop.size:
            return
        sharpness = cv2.Laplacian(cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY),cv2.CV_64F).var()
        score = w*h * confidence * (1 + min(sharpness,1000)/1000)
        if score > self.score:
            self.score, self.image = score,crop.copy()
