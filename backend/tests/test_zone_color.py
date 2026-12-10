import numpy as np

from backend.monitor import draw_overlay
from backend.schemas import Zone
from backend.store import Store
from backend.tests.conftest import NAMES, zone_payload


def test_zone_color_create_update_default_and_persistence(client, settings):
    created = client.post('/api/zones', json={**zone_payload(), 'color': '#12ab34'})
    assert created.status_code == 201
    zone = created.json()
    assert Store(settings, NAMES).zone(zone['id']).color == '#12ab34'
    changed = client.patch('/api/zones/' + zone['id'], json={'color': '#cc2288', 'expected_version': 1})
    assert changed.status_code == 200
    assert Store(settings, NAMES).zone(zone['id']).color == '#cc2288'
    assert client.patch('/api/zones/' + zone['id'], json={'color': 'not-a-color'}).status_code == 422
    reset = client.patch('/api/zones/' + zone['id'], json={'color': None, 'expected_version': 2})
    assert reset.status_code == 200
    assert Store(settings, NAMES).zone(zone['id']).color is None
    legacy = client.post('/api/zones', json=zone_payload())
    assert legacy.status_code == 201 and legacy.json()['color'] is None


def test_snapshot_zone_uses_custom_color_and_red_for_active_alert():
    zone = Zone(**{**zone_payload(kind='restricted'), 'rect': {'x1': .1, 'y1': .1, 'x2': .8, 'y2': .8},
                   'color': '#12ab34'}, id='zone', updated_at='2026-12-09T00:00:00Z')
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    normal = draw_overlay(frame, [], [zone], {'violations': []})
    active = draw_overlay(frame, [], [zone], {'violations': [{'zone_id': 'zone', 'track_id': 1}]})
    assert normal[10, 10].tolist() == [0x34, 0xab, 0x12]
    assert active[10, 10].tolist() == [68, 68, 239]
