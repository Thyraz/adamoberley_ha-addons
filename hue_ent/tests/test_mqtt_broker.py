"""Broker selection and the credentials actually passed to aiomqtt."""

import io
import json
from unittest.mock import Mock

import pytest

from hue_ent.app import main, zonestore


@pytest.mark.asyncio
@pytest.mark.parametrize("auth", [False, True])
async def test_manual_broker_reaches_client_without_supervisor(tmp_path, monkeypatch, auth):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "unused")
    monkeypatch.setenv("MQTT_USER", "unused")
    lookup = Mock(side_effect=AssertionError("unexpected Supervisor lookup"))
    monkeypatch.setattr(main.urllib.request, "urlopen", lookup)
    options = {"mqtt_host": " broker.lan "}
    password = " ' $(example) $HOME & "
    if auth:
        options.update(mqtt_port=21883, mqtt_username="bridge", mqtt_password=password)
    bridge = main.Bridge(options, zonestore.ZoneStore(str(tmp_path / "zones.json")))
    client = Mock(side_effect=StopAsyncIteration)
    monkeypatch.setattr(main.aiomqtt, "Client", client)
    with pytest.raises(StopAsyncIteration):
        await bridge.run()
    lookup.assert_not_called()
    assert client.call_args.args == ("broker.lan", 21883 if auth else 1883)
    assert client.call_args.kwargs["username"] == ("bridge" if auth else None)
    assert client.call_args.kwargs["password"] == (password if auth else None)


@pytest.mark.parametrize("ssl", [False, True])
def test_blank_host_uses_only_supervisor_settings(monkeypatch, ssl):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "abc")
    data = {"host": "local", "port": 2883, "username": "svc", "password": "pw", "ssl": ssl}
    lookup = Mock(return_value=io.StringIO(json.dumps({"data": data})))
    monkeypatch.setattr(main.urllib.request, "urlopen", lookup)
    options = dict(mqtt_host="  ", mqtt_port=1234, mqtt_username="wrong", mqtt_password="wrong")
    assert main.mqtt_broker(options) == ("local", 1883 if ssl else 2883, "svc", "pw")
    request = lookup.call_args.args[0]
    assert request.full_url == "http://supervisor/services/mqtt"
    assert request.get_header("Authorization") == "Bearer abc"
