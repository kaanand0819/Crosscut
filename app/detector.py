class Detector:
    def __init__(self, config):
        # Lazy import keeps synthetic demo and API tests independent of Torch.
        import os
        from .config import ROOT
        os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / "data" / "ultralytics"))
        os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "data" / "matplotlib"))
        os.environ["YOLO_OFFLINE"] = "true"
        from ultralytics import YOLO, settings
        settings.update({"sync": False})
        from pathlib import Path
        Path(config.model).parent.mkdir(parents=True, exist_ok=True)
        self.model = YOLO(config.model)
        self.config = config

    def detect(self, frame):
        results = self.model.track(frame, persist=True, tracker="bytetrack.yaml",
                                   classes=[0], conf=self.config.confidence, verbose=False)[0]
        boxes = results.boxes
        if boxes is None or boxes.id is None:
            return []
        return [(int(i), tuple(b), float(c)) for i,b,c in zip(
            boxes.id.cpu().tolist(), boxes.xyxy.cpu().tolist(), boxes.conf.cpu().tolist())]
