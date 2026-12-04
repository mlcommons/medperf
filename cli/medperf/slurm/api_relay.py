import ipaddress
import logging
import os
import shutil
import socket
import threading
import time
from typing import List, Optional

from .api_relay_proxy import (
    CHUNK_SIZE,
    DONE_FILENAME,
    DOWN_FILENAME,
    STATUS_ERROR_PREFIX,
    STATUS_FILENAME,
    STATUS_OK,
    TARGET_FILENAME,
    UP_FILENAME,
    Poller,
    StreamReader,
    StreamWriter,
    parse_target,
    write_file_atomically,
)

# Seconds to wait for a server to accept a connection.
CONNECT_TIMEOUT = 30
# Seconds a server has to finish its reply once the container closed its side.
CLOSE_TIMEOUT = 30
# Seconds stop() waits for each connection's thread to end.
STOP_TIMEOUT = 5


class RelayRefused(Exception):
    pass


def is_public_address(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_global
    except ValueError:
        return False


def open_connection(target: str) -> socket.socket:
    # Connects from this (login) node to a public internet address. Containers are
    # not trusted with the login node's own services or the cluster's network.
    parsed = parse_target(target)
    if parsed is None:
        raise RelayRefused(f"invalid target {target!r}")
    host, port = parsed
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise RelayRefused(f"could not resolve {host}: {e}")
    addresses = [a for a in addresses if is_public_address(a[4][0])]
    if not addresses:
        raise RelayRefused(f"{host} is not a public internet address")

    error = None
    for family, type_, proto, _, address in addresses:
        sock = socket.socket(family, type_, proto)
        sock.settimeout(CONNECT_TIMEOUT)
        try:
            sock.connect(address)
        except OSError as e:
            sock.close()
            error = e
            continue
        sock.settimeout(None)
        return sock
    raise RelayRefused(f"could not connect to {target}: {error}")


def shutdown_quietly(sock: socket.socket):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class RelayedConnection:
    def __init__(self, conn_dir: str):
        self.conn_dir = conn_dir
        self.target = None
        self.sock: Optional[socket.socket] = None
        self.sent = 0
        self.received = 0
        self.server_closed = threading.Event()
        self.up_poller = Poller()

    def path(self, filename: str) -> str:
        return os.path.join(self.conn_dir, filename)

    def proxy_done(self) -> bool:
        return os.path.exists(self.path(DONE_FILENAME))


class ApiRelay:
    """Opens on the login node the connections that a Slurm job's container asks
    the proxy on its compute node for, and copies their bytes between the network
    and the job's relay directory. See api_relay_proxy.py for the protocol."""

    def __init__(self, relay_dir: str):
        self.relay_dir = relay_dir
        self._stopping = threading.Event()
        self._watcher: Optional[threading.Thread] = None
        self._threads: List[threading.Thread] = []
        self._connections: List[RelayedConnection] = []
        self._lock = threading.Lock()
        self._seen = set()

    def start(self):
        self._watcher = threading.Thread(
            target=self._watch, name="medperf-api-relay", daemon=True
        )
        self._watcher.start()

    def stop(self):
        # Closes the relayed connections and removes the relay directory. The job
        # is over (or MedPerf stops following it), so nothing is still using them.
        self._stopping.set()
        if self._watcher is not None:
            self._watcher.join()
        with self._lock:
            for connection in self._connections:
                if connection.sock is not None:
                    shutdown_quietly(connection.sock)
            threads = list(self._threads)
        for thread in threads:
            thread.join(STOP_TIMEOUT)
        shutil.rmtree(self.relay_dir, ignore_errors=True)

    def _watch(self):
        poller = Poller()
        while not self._stopping.is_set():
            new_dirs = self._new_connection_dirs()
            for conn_dir in new_dirs:
                connection = RelayedConnection(conn_dir)
                thread = threading.Thread(
                    target=self._serve, args=(connection,), daemon=True
                )
                with self._lock:
                    self._connections.append(connection)
                    self._threads.append(thread)
                thread.start()
            if new_dirs:
                poller.active()
            else:
                poller.idle()

    def _new_connection_dirs(self) -> List[str]:
        try:
            names = sorted(os.listdir(self.relay_dir))
        except OSError:
            return []
        new_dirs = []
        for name in names:
            # Hidden entries are connections the proxy is still creating
            if name.startswith(".") or name in self._seen:
                continue
            path = os.path.join(self.relay_dir, name)
            if os.path.isdir(path):
                self._seen.add(name)
                new_dirs.append(path)
        return new_dirs

    def _serve(self, connection: RelayedConnection):
        try:
            self._relay(connection)
        except Exception:
            # A broken connection must not take down the job's monitoring
            logging.exception(f"API relay: error in {connection.conn_dir}")
        finally:
            self._wait_for_proxy(connection)
            shutil.rmtree(connection.conn_dir, ignore_errors=True)

    def _relay(self, connection: RelayedConnection):
        with open(connection.path(TARGET_FILENAME)) as f:
            connection.target = f.read().strip()
        try:
            connection.sock = open_connection(connection.target)
        except RelayRefused as e:
            logging.warning(f"API relay: refused {connection.target}: {e}")
            write_file_atomically(
                connection.path(STATUS_FILENAME), f"{STATUS_ERROR_PREFIX}{e}"
            )
            return
        if self._stopping.is_set():
            # stop() may have run before the socket existed
            shutdown_quietly(connection.sock)
        logging.info(f"API relay: connected to {connection.target}")
        write_file_atomically(connection.path(STATUS_FILENAME), STATUS_OK)

        sender = threading.Thread(
            target=self._copy_container_to_server, args=(connection,), daemon=True
        )
        sender.start()
        try:
            self._copy_server_to_container(connection)
        finally:
            sender.join()
            connection.sock.close()
        logging.info(
            f"API relay: closed connection to {connection.target} "
            f"({connection.sent} bytes sent, {connection.received} received)"
        )

    def _copy_server_to_container(self, connection: RelayedConnection):
        down = StreamWriter(connection.path(DOWN_FILENAME))
        try:
            while True:
                data = connection.sock.recv(CHUNK_SIZE)
                if not data:
                    return
                down.write(data)
                connection.received += len(data)
                connection.up_poller.wake()
        except OSError:
            return
        finally:
            down.close()
            connection.server_closed.set()

    def _copy_container_to_server(self, connection: RelayedConnection):
        up = StreamReader(connection.path(UP_FILENAME))
        poller = connection.up_poller
        container_closed_at = None
        try:
            while not (
                self._stopping.is_set()
                or connection.server_closed.is_set()
                or connection.proxy_done()
            ):
                if container_closed_at is not None:
                    if time.monotonic() - container_closed_at > CLOSE_TIMEOUT:
                        return
                    poller.idle()
                    continue
                data = up.read()
                if data is None:
                    # The container closed its side: let the server finish its reply
                    connection.sock.shutdown(socket.SHUT_WR)
                    container_closed_at = time.monotonic()
                elif data:
                    connection.sock.sendall(data)
                    connection.sent += len(data)
                    poller.active()
                else:
                    poller.idle()
        except OSError:
            return
        finally:
            # Ends the server-to-container copy if the server is still sending
            shutdown_quietly(connection.sock)

    def _wait_for_proxy(self, connection: RelayedConnection):
        # The proxy may still be reading the connection's files until it is done
        poller = Poller()
        while not (self._stopping.is_set() or connection.proxy_done()):
            poller.idle()
