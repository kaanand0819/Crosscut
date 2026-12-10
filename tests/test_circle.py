import pytest
from app.config import CircleConfig
from app.tracker import CircleCounter


def feed(counter,points,track=1,start=0,size=(1,1)):
    return [counter.update(track,p,i,i,frame_size=size) for i,p in enumerate(points,start)]


def test_first_appearance_inside_counts_once():
    c=CircleCounter(CircleConfig())
    assert feed(c,[(.5,.5)]*20).count('entry')==1


def test_leaving_then_reentering_counts_again():
    c=CircleCounter(CircleConfig())
    assert feed(c,[(.5,.5)]*4+[(.95,.5)]*4+[(.5,.5)]*4).count('entry')==2


def test_outside_does_not_count_and_exit_is_not_an_event():
    c=CircleCounter(CircleConfig())
    assert not any(feed(c,[(.95,.5)]*10))
    assert feed(c,[(.5,.5)]*3,start=10).count('entry')==1
    assert not any(feed(c,[(.95,.5)]*10,start=13))


def test_boundary_jitter_and_short_exit_do_not_rearm():
    c=CircleCounter(CircleConfig())
    points=[(.5,.5)]*3+[(.79,.5),(.78,.5)]*5+[(.95,.5)]*2+[(.5,.5)]*5
    assert feed(c,points).count('entry')==1


def test_brief_detection_inside_is_not_a_count():
    c=CircleCounter(CircleConfig())
    assert not any(feed(c,[(.5,.5)]*2+[(.95,.5)]*4))


def test_multiple_people_are_independent():
    c=CircleCounter(CircleConfig())
    assert feed(c,[(.5,.5)]*3,track=1).count('entry')==1
    assert feed(c,[(.5,.5)]*3,track=2).count('entry')==1


def test_circle_uses_pixel_distance_on_wide_frames():
    c=CircleCounter(CircleConfig(radius=.2,min_inside_frames=1))
    # 15% of a 1000px width is outside a 100px radius on a 1000x500 frame.
    assert c.update(1,(.65,.5),0,frame_size=(1000,500)) is None
    assert c.update(2,(.5,.65),0,frame_size=(1000,500))=='entry'


def test_short_occlusion_does_not_count_again_but_stale_track_expires():
    c=CircleCounter(CircleConfig(min_inside_frames=1,max_gap_frames=10))
    assert c.update(1,(.5,.5),0)=='entry'
    assert c.update(1,(.5,.5),5) is None
    c.expire(20)
    assert not c.states
    assert c.update(1,(.5,.5),21)=='entry'


@pytest.mark.parametrize('kwargs',[{'center':[-.1,.5]},{'radius':0},{'radius':.6},{'radius':.05,'hysteresis':.06}])
def test_invalid_circle_rejected(kwargs):
    with pytest.raises(ValueError):
        CircleConfig(**kwargs)
