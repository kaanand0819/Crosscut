from datetime import datetime, timezone, timedelta
import time
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app.api import create_app
from app.config import Config
from app.db import Database
from app.snapshots import BestCrop


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Config(source="demo"),tmp_path)) as client:
        yield client


def test_dashboard_and_settings(client):
    assert 'COUNTED THIS SESSION' in client.get('/').text
    assert client.get('/assets/app.js').status_code==200
    assert client.get('/assets/nope').status_code==404
    assert client.get('/api/config').json()['source']=='demo'
    assert client.put('/api/config',json={'source':'demo','line':{'start':[2,0]}}).status_code==422


def test_cross_origin_and_remote_hosts_rejected(client):
    assert client.post('/api/start',headers={'Origin':'https://evil.example'}).status_code==403
    assert client.get('/',headers={'Host':'evil.example'}).status_code==403
    assert client.post('/api/start',headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
    assert client.get('/').headers['content-security-policy']


def test_start_stop_and_configuration_conflict(client):
    assert client.post('/api/start').status_code==200
    assert client.post('/api/start').status_code==409
    assert client.put('/api/config',json={'source':'demo'}).status_code==409
    assert client.post('/api/stop').status_code==200
    assert client.get('/api/status').json()['state']=='stopped'
    assert client.put('/api/config',json={'source':'demo'}).status_code==200


def event(id='a'*32,synthetic=0,age=0):
    return {'id':id,'timestamp':(datetime.now(timezone.utc)-timedelta(days=age)).isoformat(),
            'session_id':'session','track_id':1,'direction':'in','snapshot_path':id+'.jpg',
            'confidence':.9,'camera_id':'camera-1','source_seconds':1.0,'synthetic':synthetic}


def test_database_retention_and_demo_separation(tmp_path):
    db=Database(tmp_path)
    for e in (event(),event('b'*32,1),event('c'*32,age=9)):
        db.insert(e)
        (db.snapshots/e['snapshot_path']).write_bytes(b'photo')
    assert db.stats()['total']==2
    assert db.stats(True)['total']==1
    db.cleanup(7)
    assert db.stats()['total']==1
    assert not (db.snapshots/('c'*32+'.jpg')).exists()
    assert (db.snapshots/('a'*32+'.jpg')).exists()


def test_export_and_snapshot_access(client):
    db=client.app.state.db
    e=event(synthetic=1);db.insert(e)
    (db.snapshots/e['snapshot_path']).write_bytes(b'jpeg')
    text=client.get('/api/export').text
    assert 'source_seconds,synthetic,counting_mode' in text
    assert e['id'] in text
    assert client.get('/api/snapshots/'+e['snapshot_path']).content==b'jpeg'
    assert client.get('/api/snapshots/config.yaml').status_code==404
    assert client.get('/api/events?limit=0').status_code==422


def test_snapshot_crop_and_minimum_size():
    best=BestCrop();cfg=Config().snapshot
    frame=np.zeros((100,100,3),dtype=np.uint8)
    best.consider(frame,(0,0,3,3),.9,cfg)
    assert best.image is None
    best.consider(frame,(0,0,70,90),.9,cfg)
    assert best.image is not None
    assert best.image.shape[0]<=100


def test_stream_credentials_not_persisted(tmp_path):
    db=Database(tmp_path)
    db.log_config('test',Config(source='rtsp://name:secret@host/feed'))
    with db.connect() as conn:
        assert 'secret' not in conn.execute('SELECT config FROM settings_log').fetchone()[0]


def test_synthetic_pipeline_writes_event_and_snapshot(tmp_path):
    from app.engine import Engine
    from app.capture import Capture
    from unittest.mock import patch
    class FastDemo(Capture):
        def read(self):
            self.frame_number += 3
            return super().read()
    engine=Engine(Config(source="demo"),Database(tmp_path))
    with patch('app.engine.Capture',FastDemo):
        engine.start()
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and engine.db.stats(True)['total']<2:
            time.sleep(.02)
        assert engine.stop()
    assert engine.error is None
    events=engine.db.events(synthetic=True)
    assert len(events)>=2
    assert all((engine.db.snapshots/e['snapshot_path']).is_file() for e in events)
    assert engine.db.stats(False)['total']==0
    assert engine.jpeg.startswith(b'\xff\xd8')


def test_default_camera_does_not_open_before_start(tmp_path):
    from unittest.mock import patch
    assert Config().source == 0
    with patch('app.engine.Capture') as capture:
        with TestClient(create_app(Config(),tmp_path)) as client:
            assert client.get('/api/status').json()['state']=='idle'
            assert client.get('/api/config').json()['source']==0
            assert client.get('/api/status').json()['session_counts']=={'in':0,'out':0,'entry':0}
        capture.assert_not_called()


def test_mac_camera_opens_on_request_thread_then_hands_off(tmp_path):
    from threading import get_ident
    from unittest.mock import patch
    from app.engine import Engine
    engine=Engine(Config(),Database(tmp_path))
    caller=get_ident()
    opened=[]
    class StubCapture:
        def __init__(self,source):
            opened.append((source,get_ident()))
    with patch('app.engine.Capture',StubCapture), patch.object(engine,'_run') as worker:
        assert engine.start(prepare_camera=True)
        engine.thread.join(timeout=2)
        assert opened == [(0,caller)]
        assert isinstance(worker.call_args.args[0],StubCapture)


def test_camera_permission_failure_is_retryable(tmp_path):
    from unittest.mock import patch
    app=create_app(Config(),tmp_path)
    with TestClient(app) as client:
        with patch('app.api.sys.platform','darwin'), patch('app.engine.Capture',side_effect=RuntimeError('Allow camera access, then retry.')):
            response=client.post('/api/start')
            assert response.status_code==400
            assert 'Allow camera access' in response.json()['detail']
            assert client.get('/api/status').json()['state']=='error'
        with patch('app.api.sys.platform','darwin'), patch.object(app.state.engine,'start',return_value=True) as start:
            assert client.post('/api/start').status_code==200
            start.assert_called_once_with(prepare_camera=True)


def test_circle_edit_is_saved_and_restored(tmp_path):
    with TestClient(create_app(Config(source='demo'),tmp_path)) as client:
        circle=client.get('/api/status').json()['circle']
        circle['center']=[.4,.6]
        circle['radius']=.2
        assert client.put('/api/circle',json=circle).status_code==200
        status=client.get('/api/status').json()
        assert status['circle']['center']==[.4,.6]
        assert status['circle_revision']==1
        assert client.put('/api/circle',json={'radius':-1}).status_code==422
    with TestClient(create_app(Config(source='demo'),tmp_path)) as client:
        assert client.get('/api/status').json()['circle']['radius']==.2


def test_history_sessions_filter_and_pagination(client):
    db=client.app.state.db
    db.log_config('empty',Config(source='demo'))
    for i in range(3):
        e=event(id=f'{i:032x}',synthetic=1)
        e.update(session_id='circle-session',direction='entry',counting_mode='circle')
        db.insert(e)
    db.insert(event('b'*32,synthetic=1))
    sessions=client.get('/api/sessions').json()
    assert next(s for s in sessions if s['session_id']=='circle-session')['count']==3
    assert next(s for s in sessions if s['session_id']=='empty')['count']==0
    assert next(s for s in sessions if s['session_id']=='session')['counting_mode']=='line'
    page1=client.get('/api/events?session_id=circle-session&limit=2').json()
    page2=client.get('/api/events?session_id=circle-session&limit=2&offset=2').json()
    assert len(page1)==2 and len(page2)==1
    assert len({e['id'] for e in page1+page2})==3
    assert client.get('/api/events?offset=-1').status_code==422
    assert db.stats(True)['entry']==3
