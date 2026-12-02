# Tests of the API relay with real sockets, files and TLS: the proxy that runs on
# the compute node and the relay that runs in MedPerf on the login node share a
# directory here, as they share the jobs directory on a cluster.

import base64
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

import httpx
import pytest
import requests

from medperf.slurm import api_relay, api_relay_proxy
from medperf.slurm.api_relay import ApiRelay, is_public_address
from medperf.slurm.api_relay_proxy import (
    ADDRESS_FILENAME,
    ProxyServer,
    StreamReader,
    StreamWriter,
    is_authorized,
    parse_target,
)
from medperf.tests.slurm.https_server import HTTPSServer

TOKEN = "test-token"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX")


@pytest.fixture(autouse=True)
def package_init():
    # Overrides conftest's package_init, which puts every test on a fake filesystem
    yield


@pytest.fixture
def relay_dir(tmp_path):
    path = tmp_path / "relay"
    path.mkdir()
    return str(path)


@pytest.fixture
def allow_local_targets(monkeypatch):
    # The test servers listen on 127.0.0.1, which the relay refuses otherwise
    monkeypatch.setattr(api_relay, "is_public_address", lambda address: True)


@pytest.fixture
def proxy(relay_dir):
    server = ProxyServer(relay_dir, TOKEN)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://medperf:{TOKEN}@127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def relay(relay_dir):
    relay = ApiRelay(relay_dir)
    relay.start()
    yield relay
    relay.stop()


@pytest.fixture
def https_server(tmp_path):
    with HTTPSServer(tmp_path) as server:
        yield server


def connection_dirs(relay_dir):
    if not os.path.isdir(relay_dir):
        return []
    return [
        d for d in os.listdir(relay_dir) if os.path.isdir(os.path.join(relay_dir, d))
    ]


def wait_until(condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("condition not met in time")
        time.sleep(0.05)


def proxy_port(proxy_url):
    return int(proxy_url.rsplit(":", 1)[1])


def send_raw(proxy_url, request: bytes) -> bytes:
    # Sends a request to the proxy and returns everything it answers
    with socket.create_connection(
        ("127.0.0.1", proxy_port(proxy_url)), timeout=30
    ) as s:
        s.sendall(request)
        response = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                return response
            response += chunk


def connect_request(target, password=TOKEN):
    credentials = base64.b64encode(f"medperf:{password}".encode()).decode()
    return (
        f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
        f"Proxy-Authorization: Basic {credentials}\r\n\r\n"
    ).encode()


@pytest.mark.usefixtures("allow_local_targets", "relay")
def test_sdk_request_reaches_server_with_its_api_key(proxy, https_server):
    # httpx is the HTTP client of the OpenAI and Anthropic SDKs
    with httpx.Client(proxy=proxy, verify=https_server.client_context) as client:
        response = client.post(
            f"{https_server.url}/v1/chat/completions",
            json={"prompt": "hi"},
            headers={"Authorization": "Bearer sk-test"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "path": "/v1/chat/completions",
        "authorization": "Bearer sk-test",
        "body": '{"prompt":"hi"}',
    }


@pytest.mark.usefixtures("allow_local_targets", "relay")
def test_https_proxy_variable_is_enough_for_unmodified_code(
    proxy, https_server, monkeypatch
):
    # Code with a hardcoded URL and no proxy settings, as found in containers
    monkeypatch.setenv("HTTPS_PROXY", proxy)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)

    response = requests.Session().post(
        f"{https_server.url}/v1/messages",
        data="question",
        verify=https_server.cert_path,
    )

    assert response.json()["body"] == "question"


@pytest.mark.usefixtures("allow_local_targets", "relay")
def test_large_responses_and_reused_connections(proxy, https_server):
    size = 3 * 1024 * 1024
    expected = bytes(i % 251 for i in range(size))

    with httpx.Client(proxy=proxy, verify=https_server.client_context) as client:
        first = client.get(f"{https_server.url}/bytes/{size}")
        second = client.get(f"{https_server.url}/bytes/10")

    assert first.content == expected
    assert second.content == expected[:10]


@pytest.mark.usefixtures("allow_local_targets", "relay")
def test_concurrent_requests(proxy, https_server):
    results = {}

    def call(i):
        with httpx.Client(proxy=proxy, verify=https_server.client_context) as client:
            results[i] = client.post(https_server.url, content=f"request {i}").json()

    threads = [threading.Thread(target=call, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert {i: r["body"] for i, r in results.items()} == {
        i: f"request {i}" for i in range(8)
    }


@pytest.mark.usefixtures("allow_local_targets", "relay")
def test_finished_connections_are_removed(proxy, https_server, relay_dir):
    with httpx.Client(proxy=proxy, verify=https_server.client_context) as client:
        client.post(https_server.url, content="x")

    wait_until(lambda: connection_dirs(relay_dir) == [])


@pytest.mark.usefixtures("relay")
def test_wrong_proxy_credentials_are_rejected(proxy, relay_dir):
    response = send_raw(proxy, connect_request("api.openai.com:443", password="nope"))

    assert response.startswith(b"HTTP/1.1 407")
    assert connection_dirs(relay_dir) == []


@pytest.mark.usefixtures("relay")
def test_plain_http_requests_are_rejected(proxy):
    response = send_raw(proxy, b"GET http://example.com/ HTTP/1.1\r\nHost: x\r\n\r\n")

    assert response.startswith(b"HTTP/1.1 405")
    assert b"only HTTPS" in response


@pytest.mark.usefixtures("relay")
def test_login_node_and_cluster_addresses_are_refused(proxy, https_server, relay_dir):
    # A container must not reach services on the login node (e.g. a local MedPerf
    # server) or the cluster's internal network through the relay.
    target = https_server.url.replace("https://localhost", "127.0.0.1")

    response = send_raw(proxy, connect_request(target))

    assert response.startswith(b"HTTP/1.1 502")
    assert b"not a public internet address" in response
    wait_until(lambda: connection_dirs(relay_dir) == [])


@pytest.mark.usefixtures("relay")
def test_unresolvable_hosts_are_reported(proxy):
    response = send_raw(proxy, connect_request("no-such-host.invalid:443"))

    assert response.startswith(b"HTTP/1.1 502")
    assert b"could not resolve no-such-host.invalid" in response


def test_proxy_gives_up_when_medperf_does_not_answer(proxy, monkeypatch):
    # No relay is running, as when MedPerf stopped following the job
    monkeypatch.setattr(api_relay_proxy, "STATUS_TIMEOUT", 0.5)

    response = send_raw(proxy, connect_request("api.openai.com:443"))

    assert response.startswith(b"HTTP/1.1 504")


@pytest.mark.usefixtures("allow_local_targets")
def test_stopping_the_relay_closes_open_connections(proxy, relay_dir, https_server):
    relay = ApiRelay(relay_dir)
    relay.start()
    target = https_server.url.replace("https://localhost", "127.0.0.1")
    with socket.create_connection(("127.0.0.1", proxy_port(proxy)), timeout=30) as s:
        s.sendall(connect_request(target))
        assert s.recv(1024).startswith(b"HTTP/1.1 200")

        relay.stop()

        # The tunnel ends: the client sees the end of the connection
        assert s.recv(1024) == b""
    assert not os.path.exists(relay_dir)


@pytest.mark.usefixtures("allow_local_targets", "relay")
def test_proxy_runs_standalone_with_the_standard_library(
    tmp_path, relay_dir, https_server
):
    # The compute node runs a copy of the proxy with its own python3, without
    # MedPerf or its dependencies.
    script = tmp_path / "copy" / "api_relay_proxy.py"
    script.parent.mkdir()
    shutil.copyfile(api_relay_proxy.__file__, script)
    process = subprocess.Popen(
        [sys.executable, "-I", "-S", str(script), relay_dir],
        cwd=str(tmp_path / "copy"),
        env={"PATH": os.environ["PATH"]},
    )
    try:
        address_file = os.path.join(relay_dir, ADDRESS_FILENAME)
        wait_until(lambda: os.path.exists(address_file))
        with open(address_file) as f:
            port, token = f.read().split()
        proxy_url = f"http://medperf:{token}@127.0.0.1:{port}"

        with httpx.Client(
            proxy=proxy_url, verify=https_server.client_context
        ) as client:
            response = client.post(https_server.url, content="from the node")
    finally:
        process.terminate()
        process.wait()

    assert response.json()["body"] == "from the node"


def test_stream_files_carry_bytes_in_order(tmp_path):
    path = str(tmp_path / "up")
    writer = StreamWriter(path)
    reader = StreamReader(path)

    writer.write(b"abc")
    first = reader.read()
    nothing_yet = reader.read()
    writer.write(b"def")
    writer.close()

    assert first == b"abc"
    assert nothing_yet == b""
    assert reader.read() == b"def"
    assert reader.read() is None


def test_stream_reader_waits_for_a_stream_not_created_yet(tmp_path):
    assert StreamReader(str(tmp_path / "down")).read() == b""


def test_stream_ends_when_its_connection_is_removed(tmp_path):
    assert StreamReader(str(tmp_path / "removed" / "down")).read() is None


@pytest.mark.parametrize(
    "target,expected",
    [
        ("api.openai.com:443", ("api.openai.com", 443)),
        ("[2001:db8::1]:8443", ("2001:db8::1", 8443)),
        ("api.openai.com", None),
        ("api.openai.com:0", None),
        ("api.openai.com:65536", None),
        ("host/../x:443", None),
        ("a b:443", None),
    ],
)
def test_parse_target(target, expected):
    assert parse_target(target) == expected


@pytest.mark.parametrize(
    "address,expected",
    [
        ("104.18.33.45", True),
        ("2606:4700::6812:212d", True),
        ("127.0.0.1", False),
        ("10.1.2.3", False),
        ("192.168.0.1", False),
        ("169.254.169.254", False),
        ("::1", False),
        ("fe80::1", False),
        ("0.0.0.0", False),
    ],
)
def test_only_public_addresses_are_relayed(address, expected):
    assert is_public_address(address) is expected


def test_is_authorized():
    good = "Basic " + base64.b64encode(f"medperf:{TOKEN}".encode()).decode()
    wrong = "Basic " + base64.b64encode(b"medperf:other").decode()

    assert is_authorized(good, TOKEN)
    assert not is_authorized(wrong, TOKEN)
    assert not is_authorized("", TOKEN)
    assert not is_authorized("Basic !!!", TOKEN)
    assert not is_authorized(f"Bearer {TOKEN}", TOKEN)
