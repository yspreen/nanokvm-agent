"""Fixed peer, one-way NanoKVM video. Requires authenticated Tailscale IPv4 interfaces.
Relay expects the stock direct WebSocket's binary messages, one per access unit.
Client yields intact packets for a decoder. Reset decoder on each keyframe.
"""
import ipaddress
import socket
import struct

HEADER = struct.Struct('!IIH')
SIZE = 1152
MAX = 1024 * 1024


def fragments(seq, packet):
    if not 9 < len(packet) <= MAX:
        return
    parity = 0
    for index, start in enumerate(range(0, len(packet), SIZE)):
        part = packet[start:start + SIZE]
        parity ^= int.from_bytes(part, 'little')
        yield HEADER.pack(seq, len(packet), index) + part
    if index:
        yield HEADER.pack(seq, len(packet), index+1) + parity.to_bytes(SIZE, 'little')


class Receiver:
    """At most one incomplete frame. After unrecoverable loss await next IDR."""
    def __init__(self):
        self.seq = -1
        self.parts = None
        self.synced = False

    def accept(self, data):
        if len(data) <= HEADER.size:
            return
        seq, length, idx = HEADER.unpack_from(data)
        if seq < self.seq or not 9 < length <= MAX:
            return
        count = (length + SIZE - 1) // SIZE
        part = data[HEADER.size:]
        if idx > count or len(part) != (length - idx*SIZE if idx == count-1 else SIZE):
            return
        if seq > self.seq:
            if self.parts is not None or seq != self.seq + 1:
                self.synced = False
            self.seq, self.length, self.parts = seq, length, {}
        if self.parts is None or self.length != length:
            return
        self.parts[idx] = part
        if len(self.parts) != count:
            return
        parts, self.parts = self.parts, None
        if count in parts:
            parity = int.from_bytes(parts.pop(count), 'little')
            missing = next(i for i in range(count) if i not in parts)
            for chunk in parts.values():
                parity ^= int.from_bytes(chunk, 'little')
            parts[missing] = parity.to_bytes(SIZE, 'little')
        packet = b''.join(parts[i] for i in range(count))[:length]
        self.synced |= packet[0] == 1
        if self.synced:
            return packet


def peer(local, remote, port=48591):
    net = ipaddress.ip_network('100.64.0.0/10')
    if not all(ipaddress.ip_address(a) in net for a in (local,remote)):
        raise ValueError('only Tailscale IPv4 addresses supported')
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((local, port))
    sock.connect((remote, port))
    return sock


def receive(sock):
    rx = Receiver()
    while True:
        packet = rx.accept(sock.recv(65535))
        if packet:
            yield packet


def send(sock, websocket):
    for seq, packet in enumerate(websocket):
        if isinstance(packet,bytes):
            for datagram in fragments(seq,packet):
                try:
                    sock.send(datagram)
                except ConnectionRefusedError:
                    break
