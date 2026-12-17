"""Run the actual startup configuration against a temporary HA data directory."""

import io
import json
import urllib.request
from pathlib import Path
from unittest.mock import Mock


def configure(tmp_path, monkeypatch, options, supervisor=None):
    script = (Path(__file__).parents[1] / "run.sh").read_text()
    source = script.split("<<'PY'", 1)[1].split("\n", 1)[1].split("\nPY\n", 1)[0]
    (tmp_path / "options.json").write_text(json.dumps(options))
    config = tmp_path / "ledfx" / "config.json"
    config.parent.mkdir(exist_ok=True)
    monkeypatch.setenv("SUPERVISOR_TOKEN", "test-token")
    lookup = Mock(return_value=io.StringIO(json.dumps({"data": supervisor})))
    monkeypatch.setattr(urllib.request, "urlopen", lookup)
    exec(source.replace("/data/", f"{tmp_path}/"), {})
    assert lookup.call_count == int(supervisor is not None)
    return json.loads(config.read_text())


def test_manual_broker_and_return_to_discovery(tmp_path, monkeypatch, capsys):
    opts = {
        "mqtt_host": " broker.lan ", "mqtt_port": 21883,
        "mqtt_username": "ledfx", "mqtt_password": " ' $HOME & ", "sendspin_delay_ms": 70,
    }
    cfg = configure(tmp_path, monkeypatch, opts)
    assert cfg["audio"]["delay_ms"] == 70
    integration, = cfg["integrations"]
    assert integration["type"] == "mqtt_hass"
    assert integration["active"]
    broker = integration["config"]
    assert (broker["ip_address"], broker["port"]) == ("broker.lan", 21883)
    assert (broker["username"], broker["password"]) == ("ledfx", opts["mqtt_password"])
    assert opts["mqtt_password"] not in capsys.readouterr().out

    integration["active"] = False
    broker["topic"] = "custom"
    (tmp_path / "ledfx" / "config.json").write_text(json.dumps(cfg))
    opts["mqtt_host"] = "  "
    service = {"host": "local", "port": 2883, "username": "svc", "password": "pw"}
    updated, = configure(tmp_path, monkeypatch, opts, service)["integrations"]
    assert not updated["active"]
    assert updated["config"]["topic"] == "custom"
    assert updated["config"]["ip_address"] == "local"
    assert updated["config"]["port"] == 2883
    assert updated["config"]["username"] == "svc"
    assert updated["config"]["password"] == "pw"


def test_anonymous_manual_host_clears_previous_credentials(tmp_path, monkeypatch):
    service = {"host": "local", "port": 8883, "ssl": True, "username": "svc", "password": "pw"}
    original = configure(tmp_path, monkeypatch, {}, service)
    assert original["integrations"][0]["config"]["port"] == 1883
    cfg = configure(tmp_path, monkeypatch, {"mqtt_host": "192.0.2.1"})
    broker = cfg["integrations"][0]["config"]
    assert (broker["ip_address"], broker["port"]) == ("192.0.2.1", 1883)
    assert broker["username"] == broker["password"] == ""
