from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

import autoplants._http as http_module
from autoplants import (
    AuthenticationError,
    Autoplants,
    BadRequestError,
    Device,
    NotFoundError,
    PermissionDeniedError,
    ServerError,
)
from autoplants.devices import _aggregation_for
from autoplants.models import parse_datetime

DEVICE = {
    "id": "d1",
    "name": "Norte",
    "deviceModel": {"name": "Centinela", "deviceType": {"devicePurpose": "GATEWAY"}},
}


@pytest.fixture
def api(monkeypatch):
    """A real local HTTP server: routes maps "METHOD /path" to a (status, body) or a list of them, used in order."""
    routes, calls = {}, []

    class Handler(BaseHTTPRequestHandler):
        def _handle(self):
            url = urlsplit(self.path)
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            calls.append(
                (
                    self.command,
                    url.path,
                    {k: v[0] for k, v in parse_qs(url.query).items()},
                    body,
                    self.headers,
                )
            )
            answer = routes.get(f"{self.command} {url.path}", (404, None))
            if isinstance(answer, list):
                answer = answer.pop(0)
            status, payload, *headers = answer
            data = b"" if payload is None else json.dumps(payload).encode()
            self.send_response(status)
            for key, value in (headers[0] if headers else {}).items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = _handle

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setattr(http_module.time, "sleep", lambda _: None)
    client = Autoplants("ap_test", base_url=f"http://127.0.0.1:{server.server_port}")
    yield client, routes, calls
    client.close()
    server.shutdown()
    server.server_close()


def test_key_comes_from_the_environment_and_is_required(monkeypatch):
    monkeypatch.delenv("AUTOPLANTS_API_KEY", raising=False)
    with pytest.raises(ValueError):
        Autoplants()
    monkeypatch.setenv("AUTOPLANTS_API_KEY", "ap_env")
    assert Autoplants()._http._session.headers["X-API-KEY"] == "ap_env"


def test_refuses_to_send_the_key_without_https():
    with pytest.raises(ValueError):
        Autoplants("ap_test", base_url="http://api.autoplants.cloud")


def test_list_walks_every_page(api):
    client, routes, calls = api
    routes["GET /organization/participant"] = [
        (200, {"content": [{"id": "1", "name": "A"}], "last": False}),
        (200, {"content": [{"id": "2", "name": "B"}], "last": True}),
    ]
    assert [o.name for o in client.organizations.list(search="x")] == ["A", "B"]
    assert [c[2] for c in calls] == [
        {"search": "x", "page": "0", "size": "50"},
        {"search": "x", "page": "1", "size": "50"},
    ]
    assert calls[0][4]["X-API-KEY"] == "ap_test"


def test_people_management(api):
    client, routes, calls = api
    routes["POST /organization/o1/send-invite"] = (200, None)
    routes["PUT /organization/o1/member/m1"] = (200, {"id": "m1", "role": "GUEST", "email": "a@x.com"})
    routes["DELETE /organization/o1/member/m1"] = (204, None)

    client.organizations.invite("o1", "a@x.com", "AGRONOMIST")
    member = client.organizations.set_role("o1", "m1", "GUEST")
    client.organizations.remove_member("o1", member)

    assert json.loads(calls[0][3]) == {"email": "a@x.com", "role": "AGRONOMIST"}
    assert json.loads(calls[1][3]) == {"role": "GUEST"}
    assert calls[2][:2] == ("DELETE", "/organization/o1/member/m1")


def test_create_sends_json_as_a_multipart_part(api):
    client, routes, calls = api
    routes["POST /organization/create"] = (200, {"id": "o1", "name": "Ñandú"})
    assert client.organizations.create("Ñandú").id == "o1"
    assert calls[0][4]["Content-Type"].startswith("multipart/form-data")
    assert b'name="request"' in calls[0][3] and b"application/json" in calls[0][3]


def test_bare_device_id_is_looked_up_once(api):
    client, routes, calls = api
    routes["GET /api/devices/gw/d1"] = (200, DEVICE)
    routes["GET /api/devices/gw/d1/sensors"] = (200, [])
    client.devices.sensors("d1")
    client.devices.sensors("d1")
    client.devices.sensors(Device.from_api(DEVICE))
    assert [c[1] for c in calls] == ["/api/devices/aws/d1", "/api/devices/gw/d1"] + ["/api/devices/gw/d1/sensors"] * 3


def test_unknown_device(api):
    with pytest.raises(NotFoundError):
        api[0].devices.latest("nope")


def test_readings_request_and_filter(api):
    client, routes, calls = api
    stat = {"timestamp": "2026-12-27T04:12:00.123456789Z", "sensorType": "AMBIENT", "value": 1.8, "pin": 2}
    routes["GET /api/devices/gw/d1/stats/range"] = (
        200,
        {"stats": [{**stat, "sensorReadType": "TEMPERATURE"}, {**stat, "sensorReadType": "HUMIDITY"}]},
    )
    start = datetime(2026, 12, 20, tzinfo=timezone(timedelta(hours=-3)))
    readings = client.devices.readings(Device.from_api(DEVICE), start, start + timedelta(days=7))
    assert calls[0][2] == {
        "start": "2026-12-20T03:00:00Z",
        "end": "2026-12-27T03:00:00Z",
        "aggregation": "1h",
    }
    assert len(readings) == 2
    only = readings.filter(metric="temperature")
    assert [r.value for r in only] == [1.8]
    assert only[0].timestamp == datetime(2026, 12, 27, 4, 12, 0, 123456, tzinfo=timezone.utc)

    client.devices.readings(Device.from_api(DEVICE), start, start + timedelta(days=7), aggregation="raw")
    assert calls[-1][2]["aggregation"] == "raw"


def test_readings_rejects_bad_arguments(api):
    client, _, calls = api
    now = datetime.now(timezone.utc)
    for kwargs in (
        {"start": datetime(2026, 1, 1)},
        {"start": now, "end": now},
        {"aggregation": "una hora"},
    ):
        with pytest.raises(ValueError):
            client.devices.readings("d1", **kwargs)
    assert calls == []


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (401, {"error": "Unauthorized", "message": "You must log in first"}, AuthenticationError),
        (401, {"error": "INVALID_DEVICE"}, PermissionDeniedError),
        (403, {"error": "Forbidden"}, PermissionDeniedError),
        (400, {"message": "No tienes permisos"}, BadRequestError),
        (500, None, ServerError),
    ],
)
def test_errors(api, status, body, expected):
    client, routes, _ = api
    routes["GET /account/profile"] = (status, body)
    with pytest.raises(expected) as caught:
        client.me()
    assert caught.value.status == status
    assert "ap_test" not in str(caught.value)


def test_retries_reads_but_never_writes(api):
    client, routes, calls = api
    routes["GET /account/profile"] = [(503, None), (200, {"id": "u1"})]
    assert client.me().id == "u1"
    assert len(calls) == 2
    routes["POST /organization/o1/send-invite"] = (503, None)
    with pytest.raises(ServerError):
        client.organizations.invite("o1", "a@x.com")
    assert len(calls) == 3


def test_redirects_are_not_followed(api):
    client, routes, calls = api
    routes["GET /account/profile"] = (302, None, {"Location": "/elsewhere"})
    with pytest.raises(BadRequestError):
        client.me()
    assert len(calls) == 1


def test_ids_cannot_change_the_path(api):
    client, _, calls = api
    with pytest.raises(NotFoundError):
        client.organizations.get("../account/profile")
    assert calls[0][1] == "/organization/..%2Faccount%2Fprofile"
    with pytest.raises(ValueError):
        client.organizations.get("")


def test_aggregation_steps_and_dates():
    assert [_aggregation_for(timedelta(days=d)) for d in (0.1, 1, 7, 30, 365)] == [
        "3m",
        "15m",
        "1h",
        "6h",
        "4d",
    ]
    assert parse_datetime("2026-12-27T01:44:05.949+0000") == parse_datetime("2026-12-27T01:44:05.949Z")
    assert parse_datetime(None) is None
