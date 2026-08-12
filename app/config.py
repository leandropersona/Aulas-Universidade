"""Central configuration and local-network helpers."""
from pathlib import Path
import fcntl
import ipaddress
import socket
import struct

BASE_DIR = Path(__file__).resolve().parents[1]
APP_DIR = BASE_DIR / "app"
PDF_DIR = BASE_DIR / "data" / "pdfs"
PDF_PATH = PDF_DIR / "presentation.pdf"
HOST = "0.0.0.0"
PORT = 8000


def interface_ipv4_addresses() -> list[str]:
    """Return IPv4 addresses assigned to network interfaces on Linux."""
    addresses = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            if name == "lo":
                continue
            try:
                request = struct.pack("256s", name.encode()[:15])
                response = fcntl.ioctl(sock.fileno(), 0x8915, request)  # SIOCGIFADDR
                addresses.append(socket.inet_ntoa(response[20:24]))
            except OSError:
                continue
    return addresses


def is_private_network_address(address: str) -> bool:
    """Whether an IPv4 address can be advertised to devices on this network.

    Universities commonly assign carrier-grade NAT addresses (100.64.0.0/10),
    which are neither RFC1918 private addresses nor loopback addresses.  Any
    configured, routable IPv4 address can be the correct address for students
    connected to the same Wi-Fi.
    """
    try:
        candidate = ipaddress.IPv4Address(address)
    except ipaddress.AddressValueError:
        return False
    return not (candidate.is_loopback or candidate.is_unspecified or candidate.is_multicast or candidate.is_link_local)


def local_network_addresses() -> list[str]:
    """Return private interface addresses that students may be connected to."""
    try:
        addresses = interface_ipv4_addresses()
    except OSError:
        addresses = []

    private_addresses = []
    for address in addresses:
        if is_private_network_address(address) and address not in private_addresses:
            private_addresses.append(address)

    # Put the usual NetworkManager hotspot address first.  The teacher can
    # still choose another interface when students use the institution's Wi-Fi.
    return sorted(private_addresses, key=lambda address: address != "10.42.0.1")


def local_ip() -> str:
    """Return the IPv4 address to be advertised to Classync clients."""

    # Ubuntu's NetworkManager hotspot normally assigns 10.42.0.1.  It may not
    # be the default route, so inspect interfaces before trying route discovery.
    addresses = local_network_addresses()
    if "10.42.0.1" in addresses:
        return "10.42.0.1"

    # Ask the OS which interface it would use for a LAN connection.  UDP's
    # connect only selects a route; it does not send traffic.  This works when
    # the hostname is mapped only to 127.0.1.1 (the usual Ubuntu default).
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            address = sock.getsockname()[0]
            if is_private_network_address(address):
                return address
    except OSError:
        pass

    # If there is no default route (a common hotspot-only setup), advertise
    # any private address found directly on an active interface.
    if addresses:
        return addresses[0]

    # Verifica as interfaces de rede disponíveis.
    try:
        for info in socket.getaddrinfo(
            socket.gethostname(),
            None,
            socket.AF_INET
        ):
            ip = info[4][0]

            # Ignora localhost.
            if ip.startswith("127."):
                continue

            if is_private_network_address(ip):
                return ip

    except OSError:
        pass

    return "127.0.0.1"
