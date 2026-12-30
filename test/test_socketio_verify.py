"""Unit tests for TLS verification handling in the v4 SocketIO module.

These tests do not need a running Assemblyline instance: the Socket.IO
client is replaced with a fake that records how it was constructed, so we
can assert that the connection's ``verify`` setting (bool or CA bundle
path) is honoured by every listen method instead of being silently
replaced with ``ssl_verify=False``.
"""

import pytest

from assemblyline_client.v4_client.module import socketio as socketio_module
from assemblyline_client.v4_client.module.socketio import SocketIO


class FakeCookies(dict):
    def get(self, key, default=None):
        return super().get(key, default)


class FakeSession:
    """Stand-in for requests.Session used by the module under test."""

    def __init__(self):
        self.cookies = FakeCookies(session="test-session")
        self.verify = True


class FakeConnection:
    def __init__(self, verify):
        self.server = "https://localhost:443"
        self.session = FakeSession()
        self.verify = verify
        self.silence_warnings = True


class FakeSocketIOClient:
    """Records constructor kwargs; every other call is a no-op."""

    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        FakeSocketIOClient.instances.append(self)

    def on(self, *args, **kwargs):
        pass

    def connect(self, *args, **kwargs):
        pass

    def emit(self, *args, **kwargs):
        pass

    def sleep(self, *args, **kwargs):
        pass

    def disconnect(self):
        pass

    def wait(self):
        pass


def _callback(data=None):
    pass


LISTEN_CALLS = [
    lambda sio: sio.listen_on_alerts_messages(
        alert_created_callback=_callback, timeout=0.01, reconnect=False),
    lambda sio: sio.listen_on_status_messages(
        alerter_msg_callback=_callback, timeout=0.01, reconnect=False),
    lambda sio: sio.listen_on_submissions(
        completed_callback=_callback, timeout=0.01, reconnect=False),
    lambda sio: sio.listen_on_watch_queue(
        "test-queue", result_callback=_callback, timeout=0.01, reconnect=False),
]


@pytest.fixture(autouse=True)
def fake_socketio_client(monkeypatch):
    FakeSocketIOClient.instances = []
    monkeypatch.setattr(socketio_module.socketio, "Client", FakeSocketIOClient)
    monkeypatch.setattr(socketio_module.requests, "Session", FakeSession)
    yield


@pytest.mark.parametrize("verify", [True, False])
@pytest.mark.parametrize("listen", LISTEN_CALLS)
def test_listen_honours_bool_verify(verify, listen):
    listen(SocketIO(FakeConnection(verify)))

    assert len(FakeSocketIOClient.instances) == 1
    kwargs = FakeSocketIOClient.instances[0].kwargs
    assert kwargs["ssl_verify"] is verify
    assert kwargs["reconnection"] is False
    assert "http_session" not in kwargs


@pytest.mark.parametrize("listen", LISTEN_CALLS)
def test_listen_honours_ca_bundle_path(listen):
    # A CA bundle path cannot go through ssl_verify (python-socketio only
    # treats it as truthy); it must reach Engine.IO via http_session.verify.
    listen(SocketIO(FakeConnection("/path/to/ca-bundle.pem")))

    assert len(FakeSocketIOClient.instances) == 1
    kwargs = FakeSocketIOClient.instances[0].kwargs
    assert kwargs["ssl_verify"] is True
    assert kwargs["reconnection"] is False
    assert kwargs["http_session"].verify == "/path/to/ca-bundle.pem"
