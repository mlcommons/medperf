# The compute-node half of the Slurm API relay (api_relay.py is the login-node
# half). A Slurm job runs it next to the container as
#
#     python3 api_relay_proxy.py <relay_dir>
#
# with the compute node's python3, so it must only use the standard library and
# run on Python 3.6 or later. Do not import MedPerf from here.
#
# The container's HTTPS clients use it as their proxy (HTTPS_PROXY). For each
# CONNECT request it creates a connection directory in <relay_dir>, which MedPerf
# opens on the login node. The two sides then exchange the raw bytes of the
# connection, which stay TLS-encrypted end to end, through files:
#
#     <conn>/target     host:port the container asked for
#     <conn>/status     "ok" or "error: <reason>", written by MedPerf
#     <conn>/up         bytes from the container to the server
#     <conn>/down       bytes from the server to the container
#     <conn>/up.eof     the container closed its side of the connection
#     <conn>/down.eof   the server closed its side of the connection
#     <conn>/done       the proxy is finished with the connection
#
# up and down are only appended to. Every other file, and the connection
# directory itself, appears complete (written under a temporary name, then
# renamed), so the other node never reads it half-written.

import base64
import hmac
import itertools
import os
import re
import secrets
import socket
import socketserver
import sys
import threading
import time

ADDRESS_FILENAME = "proxy_address"
TARGET_FILENAME = "target"
STATUS_FILENAME = "status"
UP_FILENAME = "up"
DOWN_FILENAME = "down"
EOF_SUFFIX = ".eof"
DONE_FILENAME = "done"
STATUS_OK = "ok"
STATUS_ERROR_PREFIX = "error: "

# Same as job_script.LOG_PREFIX, so relay messages stand out in the job log.
LOG_PREFIX = "MEDPERF-SLURM:"

CHUNK_SIZE = 64 * 1024
MAX_REQUEST_HEAD_SIZE = 64 * 1024
# Delays between checks of a file written on the other node: short while data
# flows, growing up to POLL_MAX while the connection is idle.
POLL_MIN = 0.01
POLL_MAX = 0.1
# Seconds to wait for MedPerf to open a connection on the login node.
STATUS_TIMEOUT = 120

_TARGET_RE = re.compile(r"^(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9_.\-]+):(\d{1,5})$")


def log(message):
    print("{} API relay: {}".format(LOG_PREFIX, message), file=sys.stderr, flush=True)


def write_file_atomically(path, content):
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        f.write(content)
    os.replace(tmp_path, path)


def parse_target(target):
    # "host:port" or "[ipv6]:port" -> (host, port), or None if invalid
    match = _TARGET_RE.match(target)
    if match is None or not 0 < int(match.group(2)) < 65536:
        return None
    return match.group(1).strip("[]"), int(match.group(2))


class Poller:
    """Waits between checks of a file written on the other node."""

    def __init__(self):
        self.delay = POLL_MIN
        self._woken = threading.Event()

    def active(self):
        self.delay = POLL_MIN

    def wake(self):
        # Called when data was sent the other way: an answer may come soon
        self.delay = POLL_MIN
        self._woken.set()

    def idle(self):
        if self._woken.wait(self.delay):
            self._woken.clear()
        else:
            self.delay = min(POLL_MAX, self.delay * 2)


class StreamWriter:
    """Appends to a stream file that is read on the other node."""

    def __init__(self, path):
        self.path = path
        self.fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)

    def write(self, data):
        while data:
            written = os.write(self.fd, data)
            data = data[written:]
        # Push the data to the shared filesystem so the other node can read it
        os.fsync(self.fd)

    def close(self):
        if self.fd is None:
            return
        os.close(self.fd)
        self.fd = None
        try:
            write_file_atomically(self.path + EOF_SUFFIX, "")
        except FileNotFoundError:
            # MedPerf already removed the connection: nobody reads the stream
            pass


class StreamReader:
    """Reads a stream file that is appended to on the other node."""

    def __init__(self, path):
        self.path = path
        self.offset = 0

    def read(self):
        # Returns the next bytes, b"" if none arrived yet, or None once the writer
        # closed the stream and everything was read. The end marker is checked
        # before reading: the writer creates it only after its last write.
        ended = os.path.exists(self.path + EOF_SUFFIX)
        try:
            with open(self.path, "rb") as f:
                f.seek(self.offset)
                data = f.read(CHUNK_SIZE)
        except FileNotFoundError:
            if not os.path.isdir(os.path.dirname(self.path)):
                # MedPerf removed the connection when it stopped relaying
                return None
            data = b""
        self.offset += len(data)
        if not data and ended:
            return None
        return data


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class ClientGone(Exception):
    pass


def read_request_head(sock):
    # Returns the request line and headers, and any bytes the client sent after them
    data = b""
    while b"\r\n\r\n" not in data:
        if len(data) > MAX_REQUEST_HEAD_SIZE:
            raise RequestError(
                "431 Request Header Fields Too Large", "request too large"
            )
        chunk = sock.recv(CHUNK_SIZE)
        if not chunk:
            raise ClientGone()
        data += chunk
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.decode("latin-1"), rest


def is_authorized(header, token):
    scheme, _, credentials = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        decoded = base64.b64decode(credentials.strip(), validate=True).decode("utf-8")
    except ValueError:
        return False
    _, _, password = decoded.partition(":")
    return hmac.compare_digest(password.encode("utf-8"), token.encode("utf-8"))


def parse_connect_request(head, token):
    # Returns the target of a CONNECT request from an authorized client
    lines = head.split("\r\n")
    parts = lines[0].split()
    if len(parts) != 3 or parts[0].upper() != "CONNECT":
        raise RequestError(
            "405 Method Not Allowed",
            "only HTTPS connections can be relayed, not plain HTTP requests "
            "({})".format(lines[0][:200]),
        )
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    if not is_authorized(headers.get("proxy-authorization", ""), token):
        raise RequestError(
            "407 Proxy Authentication Required", "missing or wrong proxy credentials"
        )
    target = parts[1]
    if parse_target(target) is None:
        raise RequestError(
            "400 Bad Request", "invalid target {!r}".format(target[:200])
        )
    return target


def send_error(sock, error):
    body = "MedPerf API relay: {}\n".format(error).encode("utf-8")
    head = "HTTP/1.1 {}\r\nContent-Type: text/plain\r\nContent-Length: {}\r\n".format(
        error.status, len(body)
    )
    if error.status.startswith("407"):
        head += 'Proxy-Authenticate: Basic realm="medperf"\r\n'
    head += "Connection: close\r\n\r\n"
    try:
        sock.sendall(head.encode("latin-1") + body)
    except OSError:
        pass


def shutdown_quietly(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def wait_for_status(conn_dir):
    path = os.path.join(conn_dir, STATUS_FILENAME)
    deadline = time.monotonic() + STATUS_TIMEOUT
    poller = Poller()
    while time.monotonic() < deadline:
        try:
            with open(path) as f:
                status = f.read().strip()
        except FileNotFoundError:
            poller.idle()
            continue
        if status == STATUS_OK:
            return
        if status.startswith(STATUS_ERROR_PREFIX):
            status = status[len(STATUS_ERROR_PREFIX) :]  # noqa
        raise RequestError("502 Bad Gateway", status)
    raise RequestError(
        "504 Gateway Timeout",
        "MedPerf did not open the connection within {} seconds; it may no longer "
        "be running on the login node".format(STATUS_TIMEOUT),
    )


def copy_client_to_file(client, up, data, down_poller):
    try:
        while True:
            if data:
                up.write(data)
                down_poller.wake()
            data = client.recv(CHUNK_SIZE)
            if not data:
                return
    except OSError:
        return
    finally:
        up.close()


def copy_file_to_client(down, client, poller):
    while True:
        data = down.read()
        if data is None:
            return
        if data:
            client.sendall(data)
            poller.active()
        else:
            poller.idle()


class ProxyHandler(socketserver.BaseRequestHandler):
    def handle(self):
        client = self.request
        conn_dir = None
        try:
            head, early_data = read_request_head(client)
            target = parse_connect_request(head, self.server.token)
            conn_dir = self.server.open_connection(target)
            wait_for_status(conn_dir)
            client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        except RequestError as e:
            log("could not relay a connection: {}".format(e))
            send_error(client, e)
            self.server.finish_connection(conn_dir)
            return
        except (ClientGone, OSError):
            self.server.finish_connection(conn_dir)
            return

        up = StreamWriter(os.path.join(conn_dir, UP_FILENAME))
        down = StreamReader(os.path.join(conn_dir, DOWN_FILENAME))
        down_poller = Poller()
        sender = threading.Thread(
            target=copy_client_to_file,
            args=(client, up, early_data, down_poller),
            daemon=True,
        )
        sender.start()
        try:
            copy_file_to_client(down, client, down_poller)
        except OSError:
            pass
        finally:
            # The server's side is over: nothing the client sends now can be answered
            shutdown_quietly(client)
            sender.join()
            self.server.finish_connection(conn_dir)


class ProxyServer(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, relay_dir, token):
        # Only reachable from this node; other users' jobs may share the node,
        # so clients must also present the token.
        super().__init__(("127.0.0.1", 0), ProxyHandler)
        self.relay_dir = relay_dir
        self.token = token
        self._ids = itertools.count(1)
        self._ids_lock = threading.Lock()

    def open_connection(self, target):
        with self._ids_lock:
            conn_id = "c{:06d}".format(next(self._ids))
        conn_dir = os.path.join(self.relay_dir, conn_id)
        tmp_dir = os.path.join(self.relay_dir, ".{}.tmp".format(conn_id))
        os.mkdir(tmp_dir, 0o700)
        with open(os.path.join(tmp_dir, TARGET_FILENAME), "w") as f:
            f.write(target)
        os.rename(tmp_dir, conn_dir)
        return conn_dir

    def finish_connection(self, conn_dir):
        if conn_dir is None:
            return
        try:
            write_file_atomically(os.path.join(conn_dir, DONE_FILENAME), "")
        except OSError:
            pass


def main(relay_dir):
    token = secrets.token_hex(16)
    server = ProxyServer(relay_dir, token)
    port = server.server_address[1]
    write_file_atomically(
        os.path.join(relay_dir, ADDRESS_FILENAME), "{} {}\n".format(port, token)
    )
    server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1])
