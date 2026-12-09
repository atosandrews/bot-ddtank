"""Opaque game TCP through the existing private auxiliary. No game parsing.
Production listen is loopback only; no credentials, payloads or errors logged.
"""
import base64
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import stat
import threading
import time

APP = 'ddbot-formigueiro2'
LISTEN = ('127.0.0.1', 11407)
PROXY = ('ddbot-login-formigueiro2.flycast', 3128)
TARGETS = {'2': '40.160.19.110:1503', '4': '40.160.19.110:1407'}
CREDS = Path('/tmp/cfg/auth-proxy-credentials.json')
CAP = 65536
MAX_CLIENTS = 8
CONNECT_TIMEOUT = 10
IDLE_TIMEOUT = 300


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('configuration_invalid')
        result[key] = value
    return result


def credentials(path=CREDS):
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0
            or stat.S_IMODE(before.st_mode) != 0o600 or before.st_size > 4096):
        raise ValueError('configuration_invalid')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not os.path.samestat(before, info) or info.st_size > 4096
                or not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError('configuration_invalid')
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError('configuration_invalid')
    value = json.loads(raw, object_pairs_hook=unique)
    if (type(value) is not dict or set(value) != {'username', 'password'}
            or value['username'] != 'ddbot' or type(value['password']) is not str
            or not 16 <= len(value['password']) <= 512
            or not all(32 <= ord(char) <= 126 for char in value['password'])):
        raise ValueError('configuration_invalid')
    return value


def tunnel(value, channel, endpoint=PROXY):
    if channel not in TARGETS:
        raise ValueError('channel_invalid')
    target = TARGETS[channel]
    token = base64.b64encode((value['username'] + ':' + value['password']).encode('ascii'))
    upstream = socket.create_connection(endpoint, timeout=CONNECT_TIMEOUT)
    try:
        upstream.settimeout(CONNECT_TIMEOUT)
        request = ('CONNECT ' + target + ' HTTP/1.1\r\nHost: ' + target
                   + '\r\nProxy-Authorization: Basic ').encode('ascii') + token + b'\r\n\r\n'
        upstream.sendall(request)
        response = b''
        while b'\r\n\r\n' not in response:
            chunk = upstream.recv(4096)
            if not chunk:
                raise ConnectionError('proxy_refused')
            response += chunk
            if len(response) > 12288:
                raise ConnectionError('proxy_response_invalid')
        head, remaining = response.split(b'\r\n\r\n', 1)
        status = head.split(b'\r\n', 1)[0].split(b' ')
        if (len(head) > 8192 or len(status) < 2 or status[0] not in (b'HTTP/1.0', b'HTTP/1.1')
                or status[1] != b'200' or len(remaining) > CAP):
            raise ConnectionError('proxy_refused')
        return upstream, remaining
    except BaseException:
        upstream.close()
        raise


def pump(client, upstream, remaining=b'', stop=None):
    stop = stop or threading.Event()
    peers = {client: upstream, upstream: client}
    buffers = {client: bytearray(remaining), upstream: bytearray()}
    ended, shut = set(), set()
    last = time.monotonic()
    with selectors.DefaultSelector() as selector:
        for peer in peers:
            peer.setblocking(False)
        while not stop.is_set():
            for source, destination in peers.items():
                if source in ended and not buffers[destination] and destination not in shut:
                    try:
                        destination.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                    shut.add(destination)
            if len(ended) == 2 and not any(buffers.values()):
                return
            for peer, other in peers.items():
                mask = (selectors.EVENT_READ if peer not in ended and len(buffers[other]) < CAP else 0)
                if buffers[peer]:
                    mask |= selectors.EVENT_WRITE
                try:
                    selector.get_key(peer)
                    if mask:
                        selector.modify(peer, mask)
                    else:
                        selector.unregister(peer)
                except KeyError:
                    if mask:
                        selector.register(peer, mask)
            if time.monotonic() - last >= IDLE_TIMEOUT:
                raise TimeoutError('connection_idle')
            for key, mask in selector.select(timeout=1):
                peer, other = key.fileobj, peers[key.fileobj]
                if mask & selectors.EVENT_READ:
                    try:
                        chunk = peer.recv(min(16384, CAP - len(buffers[other])))
                    except BlockingIOError:
                        chunk = None
                    if chunk:
                        buffers[other].extend(chunk); last = time.monotonic()
                    elif chunk == b'':
                        ended.add(peer)
                if mask & selectors.EVENT_WRITE and buffers[peer]:
                    try:
                        count = peer.send(buffers[peer])
                    except BlockingIOError:
                        count = 0
                    if count:
                        del buffers[peer][:count]; last = time.monotonic()


def serve(listener, value, channel, stop, endpoint=PROXY, limit=MAX_CLIENTS):
    if channel not in TARGETS or not 1 <= limit <= MAX_CLIENTS:
        raise ValueError('configuration_invalid')
    slots, lock = threading.BoundedSemaphore(limit), threading.Lock()
    active, workers = set(), set()
    counts = {'accepted': 0, 'capacity_rejected': 0, 'ended': 0, 'failed': 0}

    def worker(client):
        upstream = None
        try:
            upstream, remaining = tunnel(value, channel, endpoint)
            with lock:
                active.add(upstream)
            pump(client, upstream, remaining, stop)
        except (OSError, ValueError):
            with lock:
                counts['failed'] += 1
        finally:
            with lock:
                for peer in (client, upstream):
                    if peer is not None:
                        active.discard(peer); peer.close()
                counts['ended'] += 1
                workers.discard(threading.current_thread())
            slots.release()

    listener.settimeout(0.5)
    try:
        while not stop.is_set():
            try:
                client, _ = listener.accept()
            except socket.timeout:
                continue
            if not slots.acquire(blocking=False):
                client.close(); counts['capacity_rejected'] += 1
                continue
            client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32768)
            client.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 32768)
            thread = threading.Thread(target=worker, args=(client,), daemon=True)
            with lock:
                active.add(client); workers.add(thread); counts['accepted'] += 1
            thread.start()
    finally:
        stop.set(); listener.close()
        with lock:
            sockets, threads = list(active), list(workers)
        for peer in sockets:
            try:
                peer.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            peer.close()
        deadline = time.monotonic() + CONNECT_TIMEOUT + 1
        for thread in threads:
            thread.join(max(0, deadline - time.monotonic()))
    return counts


def main():
    if os.name != 'posix' or os.geteuid() != 0 or os.environ.get('FLY_APP_NAME') != APP:
        raise ValueError('runtime_scope')
    channel = os.environ.get('DD_GAME_CHANNEL', '4')
    if channel not in TARGETS:
        raise ValueError('channel_invalid')
    value, stop = credentials(), threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(LISTEN); listener.listen(MAX_CLIENTS)
    print(json.dumps({'status': 'game_bridge_ready', 'channel': int(channel), 'loopback_only': True}), flush=True)
    serve(listener, value, channel, stop)


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        # Never stringify a socket, header, credential or payload exception.
        print('{"status":"game_bridge_failed"}', flush=True)
        raise SystemExit(1)
