"""Small IPv4 mDNS responder for one randomized .local A record on wlan0."""
import socket
import struct
import threading
import time

GROUP = ("224.0.0.251", 5353)


def answer(packet, name, ip, legacy=False):
    if len(packet) < 17 or packet[2:6] != b"\0\0\0\1":
        return
    label = b"".join(bytes([len(part)]) + part.encode("ascii") for part in name.split(".")) + b"\0"
    end = 12 + len(label)
    if packet[12:end].lower() != label or len(packet) < end + 4:
        return
    kind, cls = struct.unpack_from("!HH", packet, end)
    if kind not in (1,255) or cls & 32767 != 1:
        return
    header = struct.pack("!HHHHH", 0x8400, int(legacy), 1, 0, 0)
    record = label + struct.pack("!HHIH", 1, 1 if legacy else 32769, 10, 4) + socket.inet_aton(ip)
    return (packet[:2] if legacy else bytes(2)) + header + (packet[12:end+4] if legacy else b"") + record


def start(server):
    def respond():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                addr = socket.inet_aton(server.network.ip)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(GROUP)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, addr)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP[0])+addr)
                sock.settimeout(.5)
                last = 0
                while not server.done.is_set():
                    try:
                        packet, peer = sock.recvfrom(1500)
                    except TimeoutError:
                        continue
                    if time.monotonic()-last < .15 or not server.network.allows(peer[0]):
                        continue
                    reply = answer(packet, server.alias, server.network.ip, peer[1]!=5353)
                    if reply:
                        server.check()
                        sock.sendto(reply, GROUP if peer[1]==5353 else peer)
                        last = time.monotonic()
        except (OSError, ValueError):
            return
    threading.Thread(target=respond, daemon=True).start()
