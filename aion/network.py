"""Network predicates shared by loopback-only AION boundaries."""

from __future__ import annotations

import ipaddress


def is_loopback_host(host: str | None) -> bool:
    """Accept IPv4, IPv6, and IPv4-mapped loopback client addresses."""
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
        return address.is_loopback or bool(
            isinstance(address, ipaddress.IPv6Address)
            and address.ipv4_mapped
            and address.ipv4_mapped.is_loopback
        )
    except ValueError:
        return False
