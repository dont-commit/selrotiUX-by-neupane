"""Android network lease. No packets are sent by the UDP route probe."""
from dataclasses import dataclass
from ipaddress import IPv4Network, IPv4Address
import socket
import struct
import time


def uptime():
    # Include Android deep sleep in grants, idle expiry and foreground leases.
    if hasattr(time, "CLOCK_BOOTTIME"):
        return time.clock_gettime(time.CLOCK_BOOTTIME)
    return time.monotonic()


PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


@dataclass(frozen=True)
class Network:
    ip: str
    mask: str
    net_id: int

    def __post_init__(self):
        subnet = self.subnet
        if (not self.net_id or not any(subnet.subnet_of(block) for block in PRIVATE)
                or not 16 <= subnet.prefixlen <= 30 or not self.allows(self.ip)):
            raise ValueError("Connect to a private Wi-Fi network.")

    @property
    def subnet(self):
        return IPv4Network((self.ip, self.mask), strict=False)

    def allows(self, ip):
        addr = IPv4Address(ip)
        net = self.subnet
        return addr in net and addr not in (net.network_address, net.broadcast_address)


def current():
    import fcntl
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        def query(request):
            return fcntl.ioctl(sock, request, struct.pack("256s", b"wlan0"))

        ip = socket.inet_ntoa(query(0x8915)[20:24])  # SIOCGIFADDR
        mask = socket.inet_ntoa(query(0x891b)[20:24])
        sock.connect(("192.0.2.1", 9))
        # Android fwmark contains the active network ID in its lower 16 bits.
        net_id = sock.getsockopt(socket.SOL_SOCKET, 36) & 0xffff
        if sock.getsockname()[0] != ip:
            raise ValueError("Wi-Fi is not the default network.")
        return Network(ip, mask, net_id)
