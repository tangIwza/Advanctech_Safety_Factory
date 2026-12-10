import hashlib
from backend.clip_models import recording_profile
from backend.rules import Detection, evaluate_zones
from backend.schemas import ZoneInput
from backend.store import Store
from backend.tests.conftest import NAMES, zone_payload
from backend.vest_detector import TILES, WIDE, remap, view_for


def test_exact_recording_profile_and_zoom_roundtrip(tmp_path):
    import numpy as np
    clip = tmp_path/'first.mp4'
    clip.write_bytes(b'abc')
    folder = tmp_path/'clip_models'/'3'
    folder.mkdir(parents=True)
    model = folder/(hashlib.sha256(b'abc').hexdigest()+'.vest.pt')
    model.touch()
    assert recording_profile(tmp_path, clip.rename(tmp_path/'second.mp4')) == '3/'+model.name
    clip.write_bytes(b'def')
    assert recording_profile(tmp_path,clip) is None
    for box,tile in [((930,0,950,24),TILES[1]), ((119,80,166,138),TILES[0]), ((143,500,321,720),WIDE)]:
        assert view_for(box)==tile
        np.testing.assert_allclose(remap(remap(box,*tile),*reversed(tile)),box)


def test_vest_status_only_changes_vest_requirement(settings):
    store = Store(settings, NAMES)
    zone = store.create_zone(ZoneInput(**{**zone_payload(kind='ppe'), 'required_class_ids':[9,6]}))
    people = [Detection(0,'person',.9,(.2,.2,.5,.6),i,vest_status=state) for i,state in
              [(1,'wearing'), (2,'not_wearing'), (3,'unobservable'), (4,None)]]
    result = evaluate_zones(people,[zone],{0},{6,9},vest_class_id=9)
    missing = {v['track_id']:set(v['missing_class_ids']) for v in result['violations']}
    assert missing == {1:{6},2:{6,9},3:{6},4:{6,9}}
    assert all(p.public().get('vest_status') == p.vest_status for p in people)


def test_partial_walker_requires_visible_foreground():
    import numpy as np
    from backend.vest_detector import EdgeAppearance, EDGE_ROI, edge_strip

    backgrounds = np.full((3, 36, 80, 3), 160, dtype=np.uint8)
    boxes = np.array([(8, 0, 14, 10), (35, 0, 41, 10), (61, 0, 67, 10)])
    for strip, (x, y, right, bottom) in zip(backgrounds, boxes):
        strip[y:bottom, x:right] = 40
    model = EdgeAppearance(backgrounds, boxes)
    frame = np.full((720, 1280, 3), 160, dtype=np.uint8)
    assert model.locate(frame, .25) is None
    edge_strip(frame)[:10, 49:55] = 40
    box, score = model.locate(frame, .25)
    np.testing.assert_allclose(box, [(EDGE_ROI[0]+49)/1280, 0, (EDGE_ROI[0]+55)/1280, 10/720])
    assert score > .99
