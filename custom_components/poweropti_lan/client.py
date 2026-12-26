"""Read only the documented local PowerOpti measurements and device metadata."""

from __future__ import annotations

import asyncio
import json
import re
import time
from base64 import b64decode
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

import aiohttp

_NETWORKS = tuple(
    IPv4Network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
_RPC = {"jsonrpc": "2.0", "id": 1, "method": "getConfig"}
_MAX_BYTES = 2048
_FIELD = re.compile(rb"-?[0-9]{1,16}")


class MeterError(Exception):
    """A read that must never produce a sensor value."""


class Unreachable(MeterError):
    """Connection or transport error."""


class UnsupportedReply(MeterError):
    """Wrong protocol, invalid fields or device error."""


class ImplausibleReply(UnsupportedReply):
    """A readable reply whose content is faulty or contradicts itself."""


class InvalidTime(MeterError):
    """The reading is too old or too far in the future."""


@dataclass(frozen=True, slots=True)
class Reading:
    """A validated reading from exactly one data source."""

    watts: int
    imported_wh: int
    exported_wh: int
    timestamp: int
    t1_wh: int | None = None
    t2_wh: int | None = None
    source: str = "compact"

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


_OBIS = {
    "0100100700ff": "watts",
    "0100010800ff": "imported_wh",
    "0100020800ff": "exported_wh",
    "0100010801ff": "t1_wh",
    "0100010802ff": "t2_wh",
}
_FULL_LIMIT = 16384
_RETRY_OBIS = 300


def _result(payload: bytes, limit: int = _MAX_BYTES) -> bytes:
    if len(payload) > limit:
        raise UnsupportedReply("Response too long")
    try:
        rpc = json.loads(payload)
        if (
            not isinstance(rpc, dict)
            or rpc.get("jsonrpc") != "2.0"
            or type(rpc.get("id")) is not int
            or rpc["id"] != 1
            or "error" in rpc
            or not isinstance(rpc.get("result"), str)
        ):
            raise UnsupportedReply("Unexpected JSON-RPC response")
        return b64decode(rpc["result"].strip(), validate=True)
    except (ValueError, RecursionError) as err:
        raise UnsupportedReply("Cannot decode measurement") from err


def _check_time(timestamp: int, now: float) -> None:
    if not -5 <= now - timestamp <= 30:
        raise InvalidTime("Meter time is outside the permitted window")


def decode_reading(payload: bytes, now: float) -> Reading:
    """Parse the original eight-number format, retaining signed power."""
    fields = _result(payload).split()
    if len(fields) != 8 or not all(_FIELD.fullmatch(item) for item in fields):
        raise UnsupportedReply("Unknown measurement format")
    status, timestamp, watts, imported, t1, t2, exported, _ = map(int, fields)
    if status or min(imported, exported) < 0:
        raise ImplausibleReply("Invalid meter status or energy")
    _check_time(timestamp, now)
    return Reading(
        watts,
        imported,
        exported,
        timestamp,
        # Zero may be a placeholder here. Publishing it would look like a meter reset.
        t1 if t1 > 0 else None,
        t2 if t2 > 0 else None,
    )


def _number(value: object) -> int:
    if type(value) not in (int, str) or not re.fullmatch(r"-?[0-9]{1,16}", str(value)):
        raise UnsupportedReply("Expected an integer")
    return int(value)


def decode_obis(payload: bytes, now: float) -> Reading:
    """Use only the most recent occurrence of each supported OBIS register."""
    try:
        frames = json.loads(_result(payload, _FULL_LIMIT))
    except (ValueError, RecursionError) as err:
        raise UnsupportedReply("Invalid OBIS document") from err
    if not isinstance(frames, list):
        raise UnsupportedReply("Expected OBIS frames")
    latest: dict[str, tuple[int, int]] = {}
    for frame in frames:
        if not isinstance(frame, dict) or not isinstance(frame.get("d"), list):
            raise UnsupportedReply("Invalid frame")
        for item in frame["d"]:
            if not isinstance(item, dict):
                raise UnsupportedReply("Invalid OBIS item")
            key = _OBIS.get(str(item.get("o")).lower())
            if key is None:
                continue
            if _number(frame.get("div", 0)) != 0:
                raise UnsupportedReply("Unsupported scaling")
            timestamp = _number(frame.get("t"))
            value = _number(item.get("v"))
            if key != "watts" and value < 0:
                raise ImplausibleReply("Negative energy")
            previous = latest.get(key)
            if previous and previous[0] == timestamp and previous[1] != value:
                raise ImplausibleReply("Conflicting readings")
            if previous is None or timestamp > previous[0]:
                latest[key] = timestamp, value
    if not {"watts", "imported_wh", "exported_wh"} <= latest.keys():
        raise UnsupportedReply("Missing grid measurement")
    for timestamp, _ in latest.values():
        _check_time(timestamp, now)
    return Reading(
        timestamp=latest["watts"][0],
        source="obis",
        **{key: sample[1] for key, sample in latest.items()},
    )


class PowerOptiClient:
    """Share HA's HTTP session. Never follow redirects or write to the reader."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self._session = session
        self._url = f"http://{normalize_host(host)}/rpc"
        self._retry_at = 0.0

    async def _get(self, key: str, limit: int = _MAX_BYTES) -> bytes:
        """Repeat a request once if the connection fails."""
        try:
            return await self._request(key, limit)
        except Unreachable:
            return await self._request(key, limit)

    async def _request(self, key: str, limit: int = _MAX_BYTES) -> bytes:
        try:
            async with asyncio.timeout(3):
                async with self._session.post(
                    self._url,
                    json={**_RPC, "params": {"key": key}},
                    allow_redirects=False,
                    headers={"Accept-Encoding": "identity"},
                    auto_decompress=False,
                ) as response:
                    if response.status != 200:
                        raise UnsupportedReply(f"HTTP {response.status}")
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(1024):
                        body.extend(chunk)
                        if len(body) > limit:
                            raise UnsupportedReply("Response too long")
                    return bytes(body)
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            raise Unreachable("PowerOpti connection failed") from err

    async def async_read(self) -> Reading:
        """Back off unsupported OBIS queries. Never mix registers from both calls."""
        if time.monotonic() >= self._retry_at:
            try:
                payload = await self._get("atad_tsetal", _FULL_LIMIT)
                return decode_obis(payload, time.time())
            except (UnsupportedReply, InvalidTime):
                self._retry_at = time.monotonic() + _RETRY_OBIS
        try:
            payload = await self._get("tnerruc")
            return decode_reading(payload, time.time())
        except MeterError:
            # Back off only when the alternative actually supplies valid data.
            self._retry_at = 0.0
            raise

    async def async_box_id(self) -> str | None:
        """Accept only a plausible MAC address. Legacy readers may lack this key."""
        try:
            raw = _result(await self._get("box_id")).strip().lower()
        except UnsupportedReply:
            return None
        if not re.fullmatch(rb"[0-9a-f]{2}(?:[:-]?[0-9a-f]{2}){5}", raw):
            return None
        identifier = raw.replace(b":", b"").replace(b"-", b"")
        if identifier in (b"0" * 12, b"f" * 12):
            return None
        return identifier.decode("ascii")

    async def async_signal(self) -> int | None:
        """A missing diagnostic must never invalidate a usable measurement."""
        try:
            raw = _result(await self._request("wifi_rssi")).strip()
            if _FIELD.fullmatch(raw) and -127 <= int(raw) < 0:
                return int(raw)
        except MeterError:
            pass
        return None
