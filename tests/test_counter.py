import pytest
from app.config import LineConfig
from app.tracker import CrossingCounter


def counter(**kwargs):
    return CrossingCounter(LineConfig(start=(.5,.2),end=(.5,.8),**kwargs))


def test_counts_every_pass_for_same_id():
    c=counter()
    results=[c.update(7,p,n,n) for n,p in enumerate([(.2,.5),(.3,.5),(.7,.5),(.8,.5),(.3,.5),(.7,.5)])]
    assert [r for r in results if r] == ['in','out','in']


def test_deadband_jitter_does_not_count():
    c=counter()
    points=[(.3,.5),(.49,.5),(.501,.5),(.499,.5),(.51,.5),(.3,.5)]
    assert not any(c.update(1,p,n,n) for n,p in enumerate(points))


def test_deadband_then_real_crossing():
    c=counter()
    results=[c.update(1,(x,.5),n,n) for n,x in enumerate([.3,.49,.5,.51,.7])]
    assert results[-1]=='in'


def test_extension_of_line_does_not_count():
    c=counter(min_track_frames=1)
    assert c.update(1,(.2,.95),0,0) is None
    assert c.update(1,(.8,.95),1,1) is None


def test_new_id_on_opposite_side_is_not_a_crossing():
    c=counter(min_track_frames=1)
    assert c.update(1,(.2,.5),0,0) is None
    assert c.update(2,(.8,.5),1,1) is None


def test_stale_track_is_reinitialized():
    c=counter(min_track_frames=1,max_gap_frames=3)
    c.update(1,(.2,.5),0,0)
    assert c.update(1,(.8,.5),10,10) is None
    c.expire(20)
    assert not c.states


def test_direction_can_be_reversed():
    c=counter(min_track_frames=1,in_side=1)
    c.update(1,(.2,.5),0,0)
    assert c.update(1,(.8,.5),1,1)=='out'


def test_cooldown_suppresses_immediate_bounce():
    c=counter(min_track_frames=1,cooldown_seconds=1)
    c.update(1,(.2,.5),0,0)
    assert c.update(1,(.8,.5),1,1)=='in'
    assert c.update(1,(.2,.5),2,1.1) is None


def test_multiple_people_count_independently():
    c=counter(min_track_frames=1)
    for i in (1,2):
        c.update(i,(.2,.5),0,0)
    assert [c.update(i,(.8,.5),1,1) for i in (1,2)]==['in','in']


def test_diagonal_segment():
    c=CrossingCounter(LineConfig(start=(.2,.2),end=(.8,.8),min_track_frames=1))
    c.update(1,(.3,.7),0,0)
    assert c.update(1,(.7,.3),1,1)=='in'


def test_initial_detection_in_deadband_not_counted():
    c=counter(min_track_frames=1)
    c.update(1,(.5,.5),0,0)
    assert c.update(1,(.8,.5),1,1) is None


@pytest.mark.parametrize('kwargs',[{'start':(.5,.5),'end':(.5,.5)},{'start':(-.1,.2)},{'hysteresis':0}])
def test_invalid_line_rejected(kwargs):
    with pytest.raises(ValueError):
        LineConfig(**kwargs)
