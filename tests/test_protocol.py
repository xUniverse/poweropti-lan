"""Protocol tests with synthetic, reproducible readings. No physical device needed."""

import base64
import json
from unittest import TestCase

from custom_components.poweropti_lan.client import (
    InvalidTime,
    UnsupportedReply,
    decode_obis,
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

    def frames(self):
        return [
            {
                "t": NOW - 1,
                "div": 0,
                "d": [
                    {"o": "0100010800ff", "v": "1234567"},
                    {"o": "0100020800FF", "v": "321"},
                    {"o": "0100010801ff", "v": "251000"},
                    {"o": "0100010802ff", "v": "983567"},
                ],
            },
            {"t": NOW, "d": [{"o": "0100100700ff", "v": "-520"}]},
        ]

    def test_obis_and_compact_agree(self):
        obis = decode_obis(packet(json.dumps(self.frames())), NOW)
        compact = decode_reading(
            packet(f"0 {NOW} -520 1234567 251000 983567 321 0"), NOW
        )
        for key in (
            "watts",
            "imported_wh",
            "exported_wh",
            "t1_wh",
            "t2_wh",
            "timestamp",
        ):
            self.assertEqual(getattr(obis, key), getattr(compact, key))
        self.assertEqual(obis.source, "obis")
        self.assertEqual(compact.source, "compact")

    def test_missing_optional_tariffs_and_older_frames(self):
        frames = self.frames()
        frames[0]["d"] = frames[0]["d"][:2]
        frames.append({"t": NOW - 90, "d": [{"o": "0100100700ff", "v": 200}]})
        result = decode_obis(packet(json.dumps(frames)), NOW)
        self.assertEqual(result.watts, -520)
        self.assertIsNone(result.t1_wh)
        self.assertIsNone(result.t2_wh)

    def test_check_each_register_time(self):
        for index in (0, 1):
            for ts in (NOW - 31, NOW + 6):
                frames = self.frames()
                frames[index]["t"] = ts
                with self.assertRaises(InvalidTime):
                    decode_obis(packet(json.dumps(frames)), NOW)

    def test_malformed_obis(self):
        for data in (
            {},
            [],
            [None],
            [{"d": None}],
            self.frames()[:1],
            self.frames()[1:],
        ):
            with self.assertRaises(UnsupportedReply):
                decode_obis(packet(json.dumps(data)), NOW)
        for value in (False, 42.5, "1.7", -1, {}, None, ["5"], "1" * 20):
            frames = self.frames()
            frames[0]["d"][0]["v"] = value
            with self.assertRaises(UnsupportedReply):
                decode_obis(packet(json.dumps(frames)), NOW)
        frames = self.frames()
        frames[1]["d"].append({"o": "0100100700ff", "v": 250})
        with self.assertRaises(UnsupportedReply):
            decode_obis(packet(json.dumps(frames)), NOW)
        frames = self.frames()
        frames[0]["div"] = 2
        with self.assertRaises(UnsupportedReply):
            decode_obis(packet(json.dumps(frames)), NOW)

    def test_missing_tariff_sentinel_is_not_negative_energy(self):
        reading = decode_reading(packet(f"0 {NOW} -50 110 -1 60 41 80"), NOW)
        self.assertIsNone(reading.t1_wh)
        self.assertEqual(reading.t2_wh, 60)
        self.assertEqual(reading.imported_wh, 110)
