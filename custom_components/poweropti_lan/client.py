"""Read the eight-field PowerOpti LAN snapshot without external dependencies."""

from __future__ import annotations

import asyncio
import json
import re
import time
from base64 import b64decode
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Network

import aiohttp

_NETWORKS = tuple(
    IPv4Network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
_RPC = {"jsonrpc": "2.0", "id": 1, "method": "getConfig", "params": {"key": "tnerruc"}}
_MAX_BYTES = 2048
_FIELD = re.compile(rb"-?[0-9]{1,16}")


class MeterError(Exception):
    """A read that must never produce a sensor value."""


class Unreachable(MeterError):
    """Connection or transport error."""


class UnsupportedReply(MeterError):
    """Wrong protocol, invalid fields or device error."""


class InvalidTime(MeterError):
    """The reading is too old or too far in the future."""


@dataclass(frozen=True, slots=True)
class Reading:
    """One coherent sample. A ticking device clock is not a measurement change."""

    watts: int
    imported_wh: int
    exported_wh: int
    timestamp: int = field(compare=False)

    @property
    def imported_kwh(self) -> float:
        return self.imported_wh / 1000

    @property
    def exported_kwh(self) -> float:
        return self.exported_wh / 1000


def normalize_host(value: str) -> str:
    """Only allow a literal unicast RFC 1918 IPv4 address, never an arbitrary URL."""
    try:
        addr = IPv4Address(value.strip())
    except (AttributeError, ValueError) as err:
        raise ValueError("Invalid IPv4 address") from err
    if not any(
        addr in net and addr not in (net.network_address, net.broadcast_address)
        for net in _NETWORKS
    ):
        raise ValueError("Use a private LAN address")
    return str(addr)


def decode_reading(payload: bytes, now: float) -> Reading:
    """Validate the format observed on compatible meters before assigning units."""
    if len(payload) > _MAX_BYTES:
        raise UnsupportedReply("Response too long")
    try:
        reply = json.loads(payload)
    except (ValueError, RecursionError) as err:
        raise UnsupportedReply("Invalid JSON") from err
    if (
        not isinstance(reply, dict)
        or reply.get("jsonrpc") != "2.0"
        or type(reply.get("id")) is not int
        or reply["id"] != 1
        or "error" in reply
        or not isinstance(reply.get("result"), str)
    ):
        raise UnsupportedReply("Unexpected JSON-RPC response")
    try:
        fields = b64decode(reply["result"].strip(), validate=True).split()
    except ValueError as err:
        raise UnsupportedReply("Invalid encoded measurement") from err
    if len(fields) != 8 or not all(_FIELD.fullmatch(item) for item in fields):
        raise UnsupportedReply("Unknown measurement format")
    status, timestamp, watts, imported, _, _, exported, _ = map(int, fields)
    if status != 0 or min(imported, exported) < 0:
        raise UnsupportedReply("Invalid meter status or energy")
    if not -5 <= now - timestamp <= 30:
        raise InvalidTime("Meter time is outside the permitted window")
    return Reading(watts, imported, exported, timestamp)


class PowerOptiClient:
    """A read-only endpoint. The caller owns the shared Home Assistant session."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self._session = session
        self._url = f"http://{normalize_host(host)}/rpc"

    async def async_read(self) -> Reading:
        """Fetch all three values in a single request, including chunked replies."""
        try:
            async with asyncio.timeout(3):
                async with self._session.post(
                    self._url,
                    json=_RPC,
                    allow_redirects=False,
                    headers={"Accept-Encoding": "identity"},
                    auto_decompress=False,
                ) as response:
                    if response.status != 200:
                        raise UnsupportedReply(f"HTTP {response.status}")
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(1024):
                        body.extend(chunk)
                        if len(body) > _MAX_BYTES:
                            raise UnsupportedReply("Response too long")
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            raise Unreachable("PowerOpti LAN connection failed") from err
        return decode_reading(bytes(body), time.time())
