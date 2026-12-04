import pytest
from starlette.requests import Request

from src.middleware.client_ip import client_ip


def request_from(peer, headers=None):
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/auth/token",
        "headers": [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
        "client": (peer, 50000) if peer is not None else None,
    }
    return Request(scope)


@pytest.mark.parametrize("gateway", ["172.18.0.3", "10.0.0.5", "192.168.1.10", "127.0.0.1", "::1"])
def test_x_real_ip_is_used_when_the_direct_peer_is_the_private_gateway(gateway):
    assert client_ip(request_from(gateway, {"X-Real-IP": "198.51.100.7"})) == "198.51.100.7"
    assert client_ip(request_from(gateway, {"X-Real-IP": "2001:db8::1"})) == "2001:db8::1"


@pytest.mark.parametrize("value", ["", "not-an-ip", "198.51.100.7, 10.0.0.1", "999.1.1.1"])
def test_unusable_x_real_ip_falls_back_to_the_peer(value):
    assert client_ip(request_from("172.18.0.3", {"X-Real-IP": value})) == "172.18.0.3"


@pytest.mark.parametrize("peer", ["203.0.113.20", "8.8.8.8", "100.64.0.1", "169.254.1.1", "2001:db8::5"])
def test_public_peer_cannot_choose_its_bucket_with_headers(peer):
    headers = {"X-Real-IP": "198.51.100.7", "CF-Connecting-IP": "192.0.2.1", "X-Forwarded-For": "192.0.2.2"}
    assert client_ip(request_from(peer, headers)) == peer


def test_ipv4_mapped_addresses_are_normalized():
    assert client_ip(request_from("::ffff:172.18.0.3", {"X-Real-IP": "::ffff:198.51.100.7"})) == "198.51.100.7"
    assert client_ip(request_from("::ffff:8.8.8.8", {"X-Real-IP": "198.51.100.7"})) == "8.8.8.8"


def test_private_peer_without_header_and_non_ip_peers():
    assert client_ip(request_from("172.18.0.3")) == "172.18.0.3"
    assert client_ip(request_from("testclient", {"X-Real-IP": "198.51.100.7"})) == "testclient"
    assert client_ip(request_from(None, {"X-Real-IP": "198.51.100.7"})) == "unknown"
