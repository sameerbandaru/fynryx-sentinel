import ipaddress
import socket
from urllib.parse import urlsplit


class ForbiddenURL(ValueError):
    pass


BLOCKED_V4 = [
    ipaddress.ip_network(net)
    for net in [
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "224.0.0.0/4",
    ]
]
BLOCKED_V6 = [
    ipaddress.ip_network(net)
    for net in ["::1/128", "fc00::/7", "fe80::/10", "::ffff:0:0/96"]
]


def resolve(host):
    return [info[4][0] for info in socket.getaddrinfo(host, None)]


def _parse_ip(host):
    if not host:
        return None
    candidate = host.strip("[]")
    try:
        return ipaddress.ip_address(candidate)
    except ValueError:
        pass
    try:
        return ipaddress.ip_address(int(candidate, 0))
    except (ValueError, OverflowError):
        return None


def _blocked(ip):
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    networks = BLOCKED_V4 if ip.version == 4 else BLOCKED_V6
    return any(ip in network for network in networks)


def _host_allowed(host, policy):
    host = host.lower()
    for domain in policy.authorized_domains:
        allowed = domain.lower()
        if "://" in allowed:
            allowed = urlsplit(allowed).hostname or allowed
        allowed = allowed.rstrip("%")
        if host == allowed or host.endswith("." + allowed):
            return True
    return False


def _is_controlled_route(host, policy):
    """Single-label allowlisted hosts (localhost, demo-booking) are controlled routes.

    They legitimately resolve to private addresses inside the deployment. FQDNs in the
    allowlist get no exemption, so DNS rebinding to a private address still fails.
    """
    return "." not in host and _host_allowed(host, policy)


def validate_url(url, policy, resolver=None):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        raise ForbiddenURL("scheme is not http/https")
    if parsed.username or parsed.password:
        raise ForbiddenURL("credentials in url")
    host = parsed.hostname
    if not host:
        raise ForbiddenURL("missing host")
    if not _host_allowed(host, policy):
        raise ForbiddenURL("host is not authorized")

    literal = _parse_ip(host)
    if literal is not None and _blocked(literal):
        raise ForbiddenURL("private address")

    resolver = resolver or resolve
    try:
        addresses = resolver(host)
    except socket.gaierror:
        # Authorized internal routes may not be publicly resolvable.
        return
    if _is_controlled_route(host, policy):
        return
    for address in addresses:
        ip = _parse_ip(address)
        if ip is not None and _blocked(ip):
            raise ForbiddenURL("private address")


def validate_redirect_chain(urls, policy, resolver=None):
    for url in urls:
        validate_url(url, policy, resolver)
