"""The real client IP behind proxies (CloudFront -> NLB -> Envoy -> pod).

Every proxy appends the address it received the request from to
X-Forwarded-For. A client can put anything at the start of that header, so we
only walk it from the right, and only while the hop we stand on is a proxy we
trust. The first untrusted address is the client.
"""

import ipaddress


def _parse(value):
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def get_client_ip(request, trusted_networks):
    remote = request.META.get("REMOTE_ADDR", "")
    hops = [h for h in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if h.strip()]

    current = remote
    while hops:
        address = _parse(current)
        # Stop at the first hop we do not trust: everything left of it could be faked
        if address is None or not any(address in net for net in trusted_networks):
            break
        current = hops.pop().strip()
    return current
