from time import monotonic, sleep
from unittest.mock import patch
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app.api import create_app
from app.config import Config


@pytest.fixture
def video_bytes(tmp_path):
    path=tmp_path/'people.avi'
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),10,(320,240))
    assert writer.isOpened()
    positions=[.2]*4+list(np.linspace(.2,.8,10))+[.8]*4+list(np.linspace(.8,.2,10))+[.2]*4
    for x in positions:
        image=np.full((240,320,3),20,dtype=np.uint8)
        cv2.rectangle(image,(int(x*320)-20,85),(int(x*320)+20,155),(255,255,255),-1)
        writer.write(image)
    writer.release()
    return path.read_bytes()


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Config(source='demo'),tmp_path/'data')) as client:
        yield client


def upload(client,data):
    return client.post('/api/videos',content=data,headers={'X-Filename':'people.avi','Content-Type':'application/octet-stream'})


def test_upload_preview_and_select_line(client,video_bytes):
    response=upload(client,video_bytes)
    assert response.status_code==200,response.text
    info=response.json()
    assert info['width']==320 and info['height']==240 and info['frames']==32
    assert client.get(info['preview_url']).content.startswith(b'\xff\xd8')
    assert client.get('/api/videos/'+info['id']).json()['name']=='people.avi'
    response=client.post('/api/videos/'+info['id']+'/select',json={'line':{'start':[.4,.1],'end':[.4,.9]}})
    assert response.status_code==200
    assert response.json()['counting_mode']=='line'
    assert response.json()['video_id']==info['id']
    assert response.json()['line']['start']==[.4,.1]
    config=client.get('/api/config').json()
    assert config['realtime_video'] is False and config['frame_skip']==0
    assert client.post('/api/camera').json()['counting_mode']=='circle'
    assert client.get('/api/config').json()['source']=='demo'


def test_bad_uploads_are_rejected_and_removed(client):
    assert upload(client,b'').status_code==400
    assert client.post('/api/videos',content=b'x',headers={'X-Filename':'file.txt'}).status_code==415
    assert upload(client,b'fake video').status_code==422
    assert not list(client.app.state.videos.folder.iterdir())
    assert client.get('/api/videos/unknown/preview').status_code==404


def test_size_limit_cleans_partial_upload(client):
    with patch('app.api.MAX_UPLOAD_BYTES',10):
        assert upload(client,b'1'*11).status_code==413
        response=client.post('/api/videos',content=iter([b'1'*8,b'2'*8]),headers={'X-Filename':'people.avi'})
        assert response.status_code==413
    assert not list(client.app.state.videos.folder.iterdir())


def test_cannot_change_source_or_line_during_processing(client,video_bytes):
    info=upload(client,video_bytes).json()
    client.post('/api/start')
    try:
        assert client.post('/api/videos/'+info['id']+'/select',json={'line':{}}).status_code==409
        assert client.post('/api/camera').status_code==409
    finally:
        client.post('/api/stop')
    assert client.post('/api/videos/'+info['id']+'/select',json={'line':{'start':[2,0]}}).status_code==422


def test_recorded_crossings_complete_with_snapshots_and_history(client,video_bytes):
    # The real AVI is decoded end to end; controlled marker detections make
    # the expected two crossings repeatable without relying on model accuracy.
    class MarkerDetector:
        def __init__(self,config):
            pass
        def detect(self,frame):
            mask=cv2.inRange(frame,(220,220,220),(255,255,255))
            points=cv2.findNonZero(mask)
            if points is None:
                return []
            x,y,w,h=cv2.boundingRect(points)
            return [(1,(x,y,x+w,y+h),.99)]
    info=upload(client,video_bytes).json()
    client.post('/api/videos/'+info['id']+'/select',json={'line':{}})
    with patch('app.engine.Detector',MarkerDetector):
        assert client.post('/api/start').status_code==200
        deadline=monotonic()+10
        while monotonic()<deadline:
            status=client.get('/api/status').json()
            if status['state'] not in ('starting','running'):
                break
            sleep(.02)
        assert status['state']=='finished',status
    assert status['frame']==status['total_frames']==32
    assert status['session_counts']=={'in':1,'out':1,'entry':0}
    events=client.get('/api/events').json()
    assert len(events)==2 and all(e['counting_mode']=='line' for e in events)
    assert all(client.get('/api/snapshots/'+e['snapshot_path']).status_code==200 for e in events)
    session=client.get('/api/sessions').json()[0]
    assert session['count']==2 and session['video_name']=='people.avi'
    assert session['counting_mode']=='line'
    assert 'line' in client.get('/api/export').text


def test_video_can_be_stopped_with_partial_progress(client,video_bytes):
    class SlowDetector:
        def __init__(self,config):
            pass
        def detect(self,frame):
            sleep(.04)
            return []
    info=upload(client,video_bytes).json()
    client.post('/api/videos/'+info['id']+'/select',json={'line':{}})
    with patch('app.engine.Detector',SlowDetector):
        client.post('/api/start')
        deadline=monotonic()+3
        while monotonic()<deadline and client.get('/api/status').json()['frame']<1:
            sleep(.01)
        assert client.post('/api/stop').status_code==200
        status=client.get('/api/status').json()
        assert status['state']=='stopped'
        assert 0<status['progress']<1


def test_csv_export_can_be_limited_to_one_session(client):
    from test_app import event
    db=client.app.state.db
    a=event('a'*32,synthetic=1);a['session_id']='one'
    b=event('b'*32,synthetic=1);b['session_id']='two'
    db.insert(a);db.insert(b)
    exported=client.get('/api/export?session_id=one').text
    assert a['id'] in exported and b['id'] not in exported


def test_annotations_roundtrip_validation_and_retention(client,video_bytes):
    import os
    import time
    info=upload(client,video_bytes).json();endpoint='/api/videos/'+info['id']+'/annotations'
    assert client.get(endpoint).json()=={'version':1,'marks':[]}
    document={'version':1,'marks':[
        {'kind':'pen','points':[[.1,.2],[.2,.3]],'color':'#7da5ff','start':0,'end':None},
        {'kind':'text','points':[[.3,.4]],'text':'Main entrance','color':'#f6b85c','start':1,'end':3}
    ]}
    response=client.put(endpoint,json=document)
    assert response.status_code==200,response.text
    saved=client.get(endpoint).json()
    assert len(saved['marks'])==2 and saved['marks'][1]['text']=='Main entrance'
    assert client.put(endpoint,json={'marks':[{'kind':'pen','points':[[2,.5]]}]}).status_code==422
    assert client.put(endpoint,json={'marks':[{'kind':'text','points':[[.2,.3]],'text':''}]}).status_code==422
    assert client.put(endpoint,json={'marks':[{'kind':'arrow','points':[[.2,.3]]}]}).status_code==422
    assert client.put(endpoint,json={'marks':[{'kind':'pen','points':[[.2,.3]],'start':3,'end':1}]}).status_code==422
    assert len(client.get(endpoint).json()['marks'])==2
    path=client.app.state.videos.folder/(info['id']+'.annotations.json')
    os.utime(path,(time.time()-10*86400,)*2)
    client.app.state.videos.cleanup(7)
    assert path.exists(), 'Annotation sidecar must not be treated as expired video metadata'
    assert client.get('/api/videos/not-an-id/annotations').status_code==404


def test_browser_playback_supports_range_requests(client,video_bytes):
    import shutil
    if not shutil.which('ffmpeg'):
        pytest.skip('FFmpeg is needed for AVI browser playback')
    info=upload(client,video_bytes).json()
    endpoint='/api/videos/'+info['id']+'/playback'
    response=client.get(endpoint,headers={'Range':'bytes=0-127'})
    assert response.status_code==206,response.text
    assert len(response.content)==128
    assert response.headers['content-type']=='video/mp4'
    assert response.headers['content-range'].startswith('bytes 0-127/')
    assert response.content[4:8]==b'ftyp'
    assert client.get(endpoint,headers={'Range':'bytes=128-255'}).status_code==206


def test_recent_clips_keep_their_saved_line(client,video_bytes):
    info=upload(client,video_bytes).json()
    line={'start':[.3,.1],'end':[.3,.9]}
    assert client.post('/api/videos/'+info['id']+'/select',json={'line':line}).status_code==200
    clips=client.get('/api/videos').json()
    assert clips[0]['id']==info['id']
    assert clips[0]['line']['start']==[.3,.1]
    client.put('/api/videos/'+info['id']+'/annotations',json={'marks':[]})
    assert len(client.get('/api/videos').json())==1


def test_bundled_sample_is_playable_and_uses_the_regular_upload_pipeline(client):
    response=client.get('/assets/sample.mp4',headers={'Range':'bytes=0-127'})
    assert response.status_code==206 and response.content[4:8]==b'ftyp'
    data=client.get('/assets/sample.mp4').content
    response=client.post('/api/videos',content=data,headers={'X-Filename':'Airport sample.mp4'})
    assert response.status_code==200,response.text
    info=response.json()
    assert info['width']==1280 and info['height']==720
    assert 8<info['duration_seconds']<9
    selected=client.post('/api/videos/'+info['id']+'/select',json={'line':{'start':[.5,.45],'end':[.5,1]}})
    assert selected.status_code==200 and selected.json()['video_name']=='Airport sample.mp4'
    assert client.get('/assets/sample.jpg').status_code==200
    assert client.get('/assets/not-public.mp4').status_code==404
