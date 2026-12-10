"""Local upload storage. Only decodable video containers are accepted."""
from pathlib import Path
import json
import time
import shutil
import subprocess
from threading import RLock
from uuid import uuid4
import cv2

MAX_UPLOAD_BYTES = 1024 * 1024 * 1024
EXTENSIONS = {'.mp4','.m4v','.mov','.avi','.mkv','.webm'}


def valid_id(value):
    return len(value)==32 and all(c in '0123456789abcdef' for c in value)


def video_container(header):
    return (len(header)>=12 and header[4:8]==b'ftyp' or
            header[:4]==b'RIFF' and header[8:12]==b'AVI ' or
            header[:4]==b'\x1aE\xdf\xa3')


class Videos:
    def __init__(self, folder):
        self.folder=Path(folder)/'uploads'
        self.folder.mkdir(exist_ok=True)
        self.lock=RLock()
        self.playback_lock=RLock()

    def probe(self, path, name, video_id):
        with path.open('rb') as f:
            if not video_container(f.read(32)):
                raise ValueError('Choose a video file such as MP4, MOV, AVI, MKV, or WebM.')
        capture=cv2.VideoCapture(str(path))
        try:
            ok,frame=capture.read()
            if not ok or frame is None:
                raise ValueError('This video could not be read. Try exporting it as MP4 (H.264).')
            height,width=frame.shape[:2]
            fps=capture.get(cv2.CAP_PROP_FPS)
            fps=fps if 0<fps<240 else 24
            frames=max(0,int(capture.get(cv2.CAP_PROP_FRAME_COUNT)))
            preview=cv2.resize(frame,(min(width,960),round(height*min(width,960)/width)))
            if not cv2.imwrite(str(self.folder/(video_id+'.jpg')),preview):
                raise ValueError('Could not save the video preview. Check disk space.')
            info={'id':video_id,'name':name,'width':width,'height':height,
                  'fps':fps,'frames':frames,'duration_seconds':frames/fps if frames else None,
                  'preview_url':'/api/videos/'+video_id+'/preview','suffix':path.suffix}
            (self.folder/(video_id+'.json')).write_text(json.dumps(info))
            return info
        finally:
            capture.release()

    def get(self, video_id):
        if not valid_id(video_id):
            raise ValueError('Video not found. Upload it again.')
        try:
            info=json.loads((self.folder/(video_id+'.json')).read_text())
        except (OSError,ValueError):
            raise ValueError('Video not found. Upload it again.') from None
        if info.get('suffix') not in EXTENSIONS:
            raise ValueError('Invalid video metadata. Upload it again.')
        path=self.folder/(video_id+info['suffix'])
        if not path.is_file():
            raise ValueError('Video no longer available. Upload it again.')
        return info,path

    def recent(self, limit=30):
        items=[]
        for path in sorted(self.folder.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
            if not valid_id(path.stem):
                continue
            try:
                info,_=self.get(path.stem)
                items.append(info)
            except ValueError:
                continue
            if len(items)>=limit:
                break
        return items

    def save_line(self, video_id, line):
        with self.lock:
            info,_=self.get(video_id)
            info['line']=line.model_dump()
            path=self.folder/(video_id+'.json')
            temporary=path.with_suffix('.tmp')
            temporary.write_text(json.dumps(info))
            temporary.replace(path)

    def playback(self, video_id):
        info,path=self.get(video_id)
        output=self.folder/(video_id+'.playback.mp4')
        with self.playback_lock:
            if output.exists():
                return output
            ffmpeg=shutil.which('ffmpeg')
            if not ffmpeg:
                if path.suffix in {'.mp4','.m4v','.webm'}:
                    return path
                raise ValueError('Playback for this format needs FFmpeg. Install it or upload H.264 MP4.')
            temporary=self.folder/(video_id+'.encoding.mp4')
            try:
                result=subprocess.run([ffmpeg,'-nostdin','-v','error','-y','-i',str(path),
                    '-map','0:v:0','-map','0:a:0?','-vf',"scale='min(1280,iw)':-2:force_original_aspect_ratio=decrease,pad=ceil(iw/2)*2:ceil(ih/2)*2",
                    '-c:v','libx264','-preset','veryfast','-crf','23','-pix_fmt','yuv420p',
                    '-c:a','aac','-movflags','+faststart',str(temporary)],
                    capture_output=True,timeout=600)
                if result.returncode or not temporary.is_file():
                    raise ValueError('Could not prepare playback. Try uploading H.264 MP4.')
                temporary.replace(output)
                return output
            except subprocess.TimeoutExpired:
                raise ValueError('Preparing playback took too long. Try a shorter H.264 MP4 clip.') from None
            finally:
                temporary.unlink(missing_ok=True)

    def annotations(self, video_id):
        self.get(video_id)
        path=self.folder/(video_id+'.annotations.json')
        if not path.exists():
            return {'version':1,'marks':[]}
        return json.loads(path.read_text())

    def save_annotations(self, video_id, document):
        self.get(video_id)
        with self.lock:
            path=self.folder/(video_id+'.annotations.json')
            temporary=path.with_suffix('.tmp')
            temporary.write_text(document.model_dump_json())
            temporary.replace(path)
        return document.model_dump()

    def discard(self, video_id):
        for path in self.folder.glob(video_id+'.*'):
            path.unlink(missing_ok=True)

    def cleanup(self, days, active_id=None):
        cutoff=time.time()-days*86400
        for metadata in self.folder.glob('*.json'):
            if valid_id(metadata.stem) and metadata.stem!=active_id and metadata.stat().st_mtime<cutoff:
                self.discard(metadata.stem)
        # Recover interrupted uploads after a day. Active uploads have recent mtimes.
        for path in self.folder.iterdir():
            if path.name.split('.')[0]!=active_id and not (self.folder/(path.name.split('.')[0]+'.json')).exists() and path.stat().st_mtime<time.time()-86400:
                path.unlink(missing_ok=True)
