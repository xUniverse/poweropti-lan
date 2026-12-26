# LAN Meter for Poweropti · 2.0.2

A community integration for compatible PowerOpti electricity meters. The sensors share a local measurement, normally every five seconds. The reader ID and Wi-Fi level are checked separately about once a minute at the default interval. The request works without an API key, user account, MQTT broker or YAML configuration.

[Firewall rules](#firewall-rules-for-local-operation) · [Changelog](CHANGELOG_EN.md)

## Upgrade from PowerOpti LAN or Powerfox LAN

New sensors use powerfox_lan with stable German suffixes. Existing IDs stay unchanged unless you select the one-time migration in Options. Back up the database, check for conflicting historical statistics and review dashboard links first. Custom IDs require manual migration. See [NOTICE](../NOTICE) for asset restrictions.

Check that the configured address still belongs to the correct reader. Upgrade the existing installation and restart Home Assistant. The integration binds a supported reader ID to this entry on a successful poll. It does not import history from cloud, YAML or other integrations.

## Install

To install through HACS, add this GitHub repository as a custom repository of type **Integration**. Download **LAN Meter für Poweropti**, restart Home Assistant and continue with step 3 below.

For manual installation, follow all four steps.

1. Choose **Code → Download ZIP** on GitHub. Extract the archive. Copy only `custom_components/poweropti_lan` into the `custom_components` directory next to your Home Assistant `configuration.yaml`, keeping the existing integrations intact. The folder directly inside `custom_components` must be called `poweropti_lan`.
2. On Home Assistant OS, verify that `/config/custom_components/poweropti_lan/manifest.json` exists. Restart Home Assistant when a brief interruption is convenient.
3. Go to **Settings → Devices & services → Add integration → LAN Meter für Poweropti**.
4. Confirm a discovered device if available, or enter the private IPv4 address of the device, for example `192.168.1.50`. Home Assistant verifies a fresh reading before saving the entry.

| Sensor | Unit | Meaning |
| --- | --- | --- |
| Grid power | W | Positive for import, negative for export |
| Grid import | kWh | Cumulative energy received from the grid |
| Grid export | kWh | Cumulative energy delivered to the grid |

Use **Configure** to set a polling interval from 1 to 3,600 whole seconds per reader. **Data quality** reports the active format or indicates a connection error, stale reading, identity problem, invalid reply or decreasing counter. **Wi-Fi signal** reports dBm on supported devices. Optional entities include two tariff import counters (1.8.1 and 1.8.2) and the device timestamp of the last power reading. Enable them under the device if needed. Avoid adding both tariffs and their total to the energy balance.

The power entity also exposes `bezug_kwh` and `einspeisung_kwh`. You can select the energy sensors in the Energy dashboard after checking the readings against your meter. Avoid counting both local and cloud sensors for the same energy. Existing dashboards, billing settings and historical entity data stay unchanged.

## Firewall rules for local operation

**Block the PowerOpti's cloud access while keeping network time (NTP) available.** The integration does not change firewall settings. In [tests with firmware 2.0.2.x](https://github.com/michaelbeyhs/poweropti-local#faq), the local API only started after the reader synchronized its clock following a reboot. This has not been separately verified on the reported version 2.02.28.

### UniFi example

Select only the PowerOpti as the source, for example by reserving its DHCP address. **Allow NTP before blocking Internet access.** Use [ordered firewall policies](https://help.ui.com/hc/en-us/articles/115003173168-Zone-Based-Firewalls-in-UniFi). A separate blanket Internet block on the device can override the exception.

| Order | Source → destination | Destination port | Action |
| --- | --- | --- | --- |
| 1 | PowerOpti → local DNS resolver, e.g. the router | UDP and TCP 53 | Allow |
| 2 | PowerOpti → time servers for `pool.ntp.org` | UDP 123 | Allow |
| 3 | PowerOpti → all other Internet traffic (WAN) | All | Block |

The addresses behind `pool.ntp.org` can change. If the firewall cannot keep them up to date, allow outbound UDP 123 from the PowerOpti to the Internet or use a local DNS override to point the name to a working NTP server on your LAN.

**On the LAN**, allow Home Assistant to reach the PowerOpti on TCP port 80. Across VLANs, allow replies as well. Do not forward ports from the Internet.

**After a reboot**, check **Data quality** and, if enabled, **Last reading** for fresh measurements. If they stop, check DNS, NTP and rule order first. While the block is active, the Powerfox app and portal receive no new cloud readings. Cloud firmware updates may also stop.

## Operation

The owner of the reference PowerOpti reported firmware **2.02.28**. Firmware detection is not automatic. Full hardware validation of this release on that version is still pending.

Home Assistant needs local HTTP access on TCP port 80. Keep the meter off the public internet. The device may contact the manufacturer independently. A clock more than 30 seconds behind or 5 seconds ahead causes readings to be rejected. Check clock synchronization after a power outage.

The interface is unofficial and firmware-dependent. The integration reads signed power and energy from OBIS records or falls back to a validated eight-field snapshot. When the fallback succeeds, OBIS is retried after five minutes. A decrease in total import or export suspends readings until valid data returns. A tariff decrease affects that tariff alone. Reloading resets the counter baseline. The protocol is discussed in [EVCC issue 37009](https://github.com/evcc-io/evcc/issues/37009). The integration does not require EVCC. Automated tests use a simulated meter and Home Assistant Core 2026.2.3 and 2026.12.2.

Discovery applies a new address automatically once the saved box ID is verified. Otherwise, use **Reconfigure** on the existing entry. Discovery requires a compatible mDNS announcement and a usable box ID. This ID identifies the reader, so a meter replacement can go undetected if the reader stays in place. Manual setup also works without a box ID. Reserve the device address in your router and use a separate entry for a replacement meter. Requests are repeated once after a connection failure. After a missing or unreadable reply, the last values are kept for at most two failed polls, then measurements become unavailable. **Data quality** shows the problem immediately. To uninstall, remove any references you have created, remove the entry and delete the integration directory after the last entry is removed.
