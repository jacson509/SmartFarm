from ipaddress import ip_address, ip_network

from django.conf import settings


def local_network():
    value = getattr(settings, "SMARTFARM_LOCAL_NETWORK", "")
    if not value:
        return None
    try:
        network = ip_network(value, strict=True)
    except ValueError:
        return None
    private = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    if network.version == 4 and any(network.subnet_of(ip_network(block)) for block in private):
        return network
    return None


def request_mode(request):
    if request.is_secure():
        return "secure"
    network = local_network()
    if network is None:
        return None
    try:
        source = ip_address(request.META.get("REMOTE_ADDR", ""))
    except ValueError:
        return None
    return "local" if source in network else None
