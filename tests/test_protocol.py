"""Protocol tests with synthetic, reproducible readings. No physical device needed."""

import base64
import json
from unittest import TestCase

from custom_components.poweropti_lan.client import (
    InvalidTime,
    UnsupportedReply,
    decode_reading,
    normalize_host,
)

NOW = 1_800_000_000


def packet(line: str) -> bytes:
    return json.dumps(
        {"id": 1, "jsonrpc": "2.0", "result": base64.b64encode(line.encode()).decode()}
    ).encode()


class ProtocolTests(TestCase):
    def test_signed_power_and_kwh(self):
        for power in (0, -631, 3298):
            with self.subTest(power=power):
                r = decode_reading(packet(f"0 {NOW} {power} 1234567 0 0 99901 87"), NOW)
                self.assertEqual(
                    (r.watts, r.imported_kwh, r.exported_kwh), (power, 1234.567, 99.901)
                )

    def test_zero_counter_and_whitespace(self):
        raw = packet(f" 0  {NOW}\t0  450 0 0 0 101\n")
        self.assertEqual(decode_reading(raw, NOW).exported_kwh, 0)
        self.assertEqual(decode_reading(raw, NOW).imported_kwh, 0.45)

    def test_invalid_reply(self):
        for message in (
            b"<!DOCTYPE html>",
            b"[]",
            b"{}",
            b"x" * 2049,
            b"\xff",
            b"false",
            b'{"jsonrpc":"2.0","id":1,"error":{"code":-1}}',
            b'{"jsonrpc":"2.0","id":1,"result":"%wrong%"}',
            b'{"jsonrpc":"2.0","id":1,"result":42}',
            packet(f"0 {NOW} 1 11 0 0 2 4").replace(b'"id": 1', b'"id": 2'),
            packet(f"0 {NOW} 1 11 0 0 2 4").replace(b'"id": 1', b'"id": true'),
            packet(f"1 {NOW} 1 11 0 0 2 4"),
            packet(f"0 {NOW} 1 -11 0 0 2 4"),
            packet(f"0 {NOW} 1 11 0 0 -2 4"),
            packet(f"0 {NOW} 1 11 0 0 2"),
            packet(f"0 {NOW} 1 11 0 0 2 4 5"),
            packet(f"0 {NOW} --5 11 0 0 2 4"),
            packet(f"0 {NOW} NaN 11 0 0 2 4"),
        ):
            with (
                self.subTest(message=message[:55]),
                self.assertRaises(UnsupportedReply),
            ):
                decode_reading(message, NOW)

    def test_time_bounds(self):
        sample = packet(f"0 {NOW} 1 11 0 0 2 4")
        for dt in (-5, 0, 30):
            self.assertEqual(decode_reading(sample, NOW + dt).timestamp, NOW)
        for dt in (-6, 31, 86_400):
            with self.assertRaises(InvalidTime):
                decode_reading(sample, NOW + dt)

    def test_lan_only(self):
        for host in ("192.168.1.50", "10.0.0.12", "172.16.0.1", "172.31.64.5"):
            self.assertEqual(normalize_host(f" {host} "), host)
        for host in (
            "",
            "127.0.0.1",
            "169.254.1.3",
            "172.32.0.1",
            "8.8.8.8",
            "::1",
            "localhost",
            "http://192.168.1.50",
            "192.168.1.50:80",
            "192.168.1.50?a",
            "192.168.1.50/path",
            "192.168.1.50@localhost",
            "foo.local",
            "0.0.0.0",
            "224.0.0.1",
            "10.255.255.255",
        ):
            with self.subTest(host=host), self.assertRaises(ValueError):
                normalize_host(host)
