# Changelog

[Deutsch](../CHANGELOG.md)

## 2.0.2 · 2026-12-26

- Unreadable replies, for example right after an outage, are now bridged just as briefly as missing ones: for at most two failed polls, counting both cases together. Reported meter faults, wrong box IDs, outdated timestamps and implausible counters still block immediately.

## 2.0.1 · 2026-12-26

- The integration is now called **LAN Meter for Poweropti**. The internal domain, entity IDs, statistics and custom names are kept. New sensors keep the prefix `sensor.powerfox_lan_`.
- Short outages: every measurement and box ID request is repeated once after a connection failure. If the device does not answer or its box ID is missing, the last values are kept for at most two failed polls. A wrong box ID still blocks immediately.
- Implausibly high counters are rejected and no longer block the valid values that follow.
- Tariff values of 0 in the compact format are treated as unknown. They can no longer look like a meter reset in the statistics.
- Discovery applies a new IP address to a device that is already set up.
- Manual setup also works while a discovery suggestion is pending.
- **Reconfigure** keeps custom entry names.
- New original logo and icon, with a variant for dark interfaces.

## 2.0.0 · 2026-12-21

- Consistent ID suffixes regardless of the display language.
- One-time, optional migration of old default IDs with a collision check.
- Apache 2.0 license for the code and a guide to checking statistics.

## 1.1.1 · 2026-12-19

- The integration is now called **Powerfox LAN**. Home Assistant, HACS and both language versions use the new name.
- The update keeps the internal domain, registered entity IDs and custom entry names.
- The documentation lists PowerOpti firmware 2.02.28, as reported by the operator.

## 1.1.0 · 2026-12-19

- OBIS support with a verified fallback to the previous compact format.
- Confirmed discovery via mDNS and device matching via `box_id`, where available. The three existing sensor IDs are kept when updating.
- Polling interval per device from 1 to 3,600 seconds, 5 seconds by default.
- Diagnostics for data quality and Wi-Fi. The last measurement and two tariff counters can be enabled individually.
- Additional tests for discovery, device matching, registers, format changes and outages.

## 1.0.0 · 2026-12-19

First independent version of the PowerOpti LAN integration.

- Setup and address changes through the user interface in German and English.
- One device per entry with grid power, grid import and export.
- Shared local polling every five seconds.
- Time checks, plausibility checks and automatic reconnection.
- A separate device identifier per entry and a check for duplicate IP addresses.
- Tests for the protocol and the Home Assistant integration.
