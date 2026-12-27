from datetime import datetime, timezone
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock

import BrokerConstants
from pdmodels.Models import LogicalDevice, PhysicalDevice


def test_backfill_still_routes_message_with_monotonic_last_seen(monkeypatch):
    # RabbitMQ reads configuration at import time; no broker is contacted.
    for key, value in {
        'RABBITMQ_DEFAULT_USER': 'test',
        'RABBITMQ_DEFAULT_PASS': 'test',
        'RABBITMQ_HOST': 'localhost',
        'RABBITMQ_PORT': '5672',
    }.items():
        monkeypatch.setenv(key, os.environ.get(key, value))

    from logical_mapper import LogicalMapper as mapper

    old_time = datetime(2025, 1, 1, tzinfo=timezone.utc)
    latest = datetime(2025, 1, 2, tzinfo=timezone.utc)
    pd = PhysicalDevice(uid=1, name='test physical device', source_name='ttn',
                        location=None, last_seen=latest)
    ld = LogicalDevice(uid=2, name='test logical device', location=None, last_seen=latest)
    mapping = SimpleNamespace(ld=ld, is_active=True)
    dao = Mock()
    dao.get_physical_device.return_value = pd
    dao.get_current_device_mapping.return_value = mapping
    rx = SimpleNamespace(_channel=Mock())
    tx = Mock()
    monkeypatch.setattr(mapper, 'dao', dao)
    monkeypatch.setattr(mapper, '_rx_channel', rx)
    monkeypatch.setattr(mapper, '_tx_channel', tx)
    monkeypatch.setattr(mapper, '_finish', False)

    message = {
        BrokerConstants.PHYSICAL_DEVICE_UID_KEY: pd.uid,
        BrokerConstants.CORRELATION_ID_KEY: 'test-correlation-id',
        BrokerConstants.TIMESTAMP_KEY: old_time.isoformat(),
        BrokerConstants.TIMESERIES_KEY: [{'name': 'temperature', 'value': 20}],
    }
    mapper.on_message(None, SimpleNamespace(delivery_tag=1), None, json.dumps(message))

    expected = dict(message, **{BrokerConstants.LOGICAL_DEVICE_UID_KEY: ld.uid})
    dao.insert_physical_timeseries_message.assert_called_once_with(expected)
    dao.update_logical_device.assert_called_once_with(ld, monotonic_last_seen=True)
    assert ld.last_seen == old_time
    tx.publish_message.assert_called_once_with('logical_timeseries', expected)
    rx._channel.basic_ack.assert_called_once_with(1)
