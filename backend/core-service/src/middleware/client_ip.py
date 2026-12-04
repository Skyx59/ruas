from ipaddress import ip_address, ip_network

from fastapi import Request

FORWARDED_IP_HEADER = "x-real-ip"

# Networks a gateway in front of the core can come from: loopback, RFC 1918 (Docker bridges)
# and IPv6 unique-local. Kept explicit and in step with set_real_ip_from in the Nginx config;
# ipaddress.is_private is broader (it also covers documentation and other reserved ranges).
TRUSTED_PROXY_NETWORKS = tuple(
    ip_network(network)
    for network in (
        "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7",
    )
)


def _parse(value: str | None):
    try:
        address = ip_address(value.strip()) if value else None
    except ValueError:
        return None
    if address is not None and address.version == 6 and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _is_trusted_proxy(address) -> bool:
    return any(address in network for network in TRUSTED_PROXY_NETWORKS if address.version == network.version)


def client_ip(request: Request) -> str:
    """Return the address of the end client for per-client limits.

    Behind the Compose gateway every request reaches the core from the Nginx container, so the
    direct peer is a private address and Nginx supplies the real client in X-Real-IP (it
    overwrites any value sent by the client). That header is only trusted when the direct peer
    is in TRUSTED_PROXY_NETWORKS; any other peer is used as-is so callers cannot choose their
    own bucket by sending the header.
    """
    peer_text = request.client.host if request.client else ""
    peer = _parse(peer_text)
    if peer is not None and _is_trusted_proxy(peer):
        forwarded = _parse(request.headers.get(FORWARDED_IP_HEADER))
        if forwarded is not None:
            return str(forwarded)
    return str(peer) if peer is not None else (peer_text or "unknown")
