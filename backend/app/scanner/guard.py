import ipaddress
import socket
from urllib.parse import urlsplit

from app.errors import BlockedAddress, InvalidURL, PageUnreachable

DEFAULT_PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443}
NAT64 = ipaddress.ip_network("64:ff9b::/96")


def host_and_port(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    return parts.hostname or "", parts.port or DEFAULT_PORTS.get(parts.scheme, 443)


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 6:
        # These forms carry an IPv4 address, which is what actually gets reached.
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip in NAT64:
            ip = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not ip.is_multicast


def resolve(host: str, port: int, allow_private: bool) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise PageUnreachable(f"Could not resolve the host '{host}'.") from None
    addresses = list(dict.fromkeys(info[4][0] for info in infos))
    if not allow_private and not all(is_public(a) for a in addresses):
        raise BlockedAddress(
            f"'{host}' points to a local or private network address, "
            "which is not allowed."
        )
    return addresses


def validate_url(url: str, allow_private: bool) -> None:
    try:
        parts = urlsplit(url)
        host, port = host_and_port(url)
    except ValueError:
        raise InvalidURL("The URL is malformed.") from None
    if parts.scheme not in ("http", "https"):
        raise InvalidURL("The URL must start with http:// or https://.")
    if not host or any(c.isspace() for c in url):
        raise InvalidURL("The URL needs a valid host name and no spaces.")
    if parts.username or parts.password:
        raise InvalidURL("URLs containing a username or password are not supported.")
    resolve(host, port, allow_private)
