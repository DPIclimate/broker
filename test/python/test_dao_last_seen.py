from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

import api.client.DAO as dao
from pdmodels.Models import LogicalDevice, PhysicalDevice


@pytest.mark.parametrize(
    'device_type,getter_name,update,table',
    [
        (PhysicalDevice, '_get_physical_device', dao.update_physical_device, 'physical_devices'),
        (LogicalDevice, '_get_logical_device', dao.update_logical_device, 'logical_devices'),
    ],
)
@pytest.mark.parametrize('monotonic', [True, False])
def test_last_seen_update_sql(monkeypatch, device_type, getter_name, update, table, monotonic):
    latest = datetime(2025, 1, 2, tzinfo=timezone.utc)
    args = dict(uid=1, name='test', location=None, last_seen=latest, properties={})
    if device_type is PhysicalDevice:
        args['source_name'] = 'ttn'
    current = device_type(**args)
    incoming = current.copy(deep=True)
    incoming.last_seen = latest - timedelta(days=1)
    incoming.properties['last_msg'] = {'value': 10}
    expected = incoming.copy(deep=True)
    if monotonic:
        expected.last_seen = latest

    conn = MagicMock()
    conn.__enter__.return_value = conn
    cursor = conn.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(dao, '_get_connection', lambda: conn)
    monkeypatch.setattr(dao, 'free_conn', MagicMock())
    monkeypatch.setattr(dao, getter_name, MagicMock(side_effect=[current, expected]))

    result = update(incoming, monotonic_last_seen=True) if monotonic else update(incoming)

    sql, values = cursor.execute.call_args.args
    expected_assignment = 'last_seen = greatest(last_seen, %s)' if monotonic else 'last_seen = %s'
    assert sql == f'update {table} set {expected_assignment},properties = %s where uid = %s'
    assert values[0] == incoming.last_seen
    assert values[1].adapted == incoming.properties
    assert values[2] == incoming.uid
    assert result.last_seen == expected.last_seen
    assert result.properties == incoming.properties
