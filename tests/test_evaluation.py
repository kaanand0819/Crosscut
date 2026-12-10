from tools.evaluate import compare


def test_equal_counts_can_hide_missed_and_false_passes():
    predicted=[{'direction':'in','source_seconds':2},{'direction':'out','source_seconds':9}]
    truth=[{'direction':'in','source_seconds':2.2},{'direction':'out','source_seconds':15}]
    report=compare(predicted,truth)
    assert report['absolute_count_error']==0
    assert report['false_or_duplicate_passes']==report['missed_passes']==1
    assert report['precision']==report['recall']==.5


def test_direction_and_duplicates_matter():
    truth=[{'direction':'in','source_seconds':1}]
    predicted=[{'direction':'in','source_seconds':1},{'direction':'in','source_seconds':1.1},{'direction':'out','source_seconds':1}]
    report=compare(predicted,truth)
    assert report['matched']==1
    assert report['false_or_duplicate_passes']==2


def test_circle_entries_are_matched():
    report=compare([{'direction':'entry','source_seconds':3}], [{'direction':'entry','source_seconds':3.1}])
    assert report['matched']==1 and report['precision']==1
