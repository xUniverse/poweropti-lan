# LAN Meter für Poweropti 2.0.2 · Technik und Testumfang

## Datenweg

Ein gemeinsamer `DataUpdateCoordinator` versorgt alle Sensoren eines Lesekopfs. Normalerweise liest er pro Intervall ein Messpaket. Das Intervall lässt sich zwischen 1 und 3.600 Sekunden einstellen. Die Voreinstellung beträgt 5 Sekunden. Ein Abruf braucht höchstens drei Sekunden je HTTP-Anfrage. Bleibt ein Abruf länger beschäftigt, ist das Intervall keine garantierte Echtzeitfrequenz.

Der Client nutzt die HTTP-Sitzung von Home Assistant und ausschließlich `POST /rpc` auf einer privaten IPv4-Adresse an Port 80. Er ruft nur `getConfig` auf und folgt keinen Weiterleitungen. Die unverschlüsselte lokale Schnittstelle erfordert ein vertrauenswürdiges Netz. Das Projekt ist unabhängig von Powerfox und EVCC. Die Protokollbeschreibung stammt aus [Michael Beyhs’ EVCC-Hinweis](https://github.com/evcc-io/evcc/issues/37009) und [seiner Dokumentation](https://github.com/michaelbeyhs/poweropti-local).

## Messformate

Die bevorzugte Antwort auf `atad_tsetal` enthält Base64-kodierte JSON-Datensätze. Die gesamte Antwort ist auf 16 KiB begrenzt. Für jedes unterstützte Register zählt der neueste Zeitstempel. Gleichzeitige widersprüchliche Werte, unbekannte Skalierung und fehlende Pflichtwerte lösen die Ersatzabfrage aus. Das alternative Paket `tnerruc` liefert acht ganze Zahlen, hier ab Position 1 gezählt. Seine Antwort ist auf 2 KiB begrenzt.

| Größe | OBIS | Position im Kompaktformat | Verarbeitung |
| --- | --- | --- | --- |
| Netzleistung | 16.7.0 | 3 | Vorzeichenbehaftete Watt. Nur 1.7.0 allein genügt nicht für die Einspeiserichtung. |
| Netzbezug | 1.8.0 | 4 | Wh in kWh umrechnen |
| Einspeisung | 2.8.0 | 7 | Wh in kWh umrechnen |
| Bezug Tarif 1 | 1.8.1 | 5 | Optional, Wh in kWh |
| Bezug Tarif 2 | 1.8.2 | 6 | Optional, Wh in kWh |

Im Kompaktformat muss Position 1 null sein. Position 2 liefert die Unix-Zeit, Position 8 wird nur auf gültiges Zahlenformat geprüft. Die kompakte Zuordnung der drei Hauptwerte wurde bereits an einem Referenzgerät beobachtet. Andere Firmwarestände und Modellvarianten können abweichen.

Jeder verwendete Zeitstempel darf höchstens 30 Sekunden zurück und 5 Sekunden voraus liegen. Unveränderte Zählerstände mit aktueller Zeit sind gültig. Bei ungültigen oder unvollständigen OBIS-Daten wird das gesamte Paket durch eine separat geprüfte Kompaktmessung ersetzt. Nach erfolgreicher Ersatzabfrage pausiert die OBIS-Abfrage fünf Minuten. Bei Ausfall des Ersatzformats ist der nächste Zyklus wieder für OBIS offen. Bei Transportfehlern wiederholt sie die Anfrage einmal und wartet dann auf den nächsten Zyklus. Tarifwerte von 0 im Kompaktformat gelten als unbekannt. Sie setzt einen Messfehler nie mit 0 W oder 0 kWh gleich.

## Identität und Diagnose

Home Assistant kann einen über mDNS angekündigten HTTP-Dienst mit Namen `powerfox*` erkennen. Für die Erkennung sind eine private IPv4-Adresse, Port 80, gültige Messdaten und eine als MAC-Adresse lesbare `box_id` erforderlich. Die Einrichtung erfolgt nach Bestätigung. Der manuelle Dialog unterstützt auch Geräte ohne verwertbare Kennung. Bei einem Update wird eine bisher fehlende Kennung an den vorhandenen Eintrag gebunden, sobald eine gültige Messung und Kennung vorliegen.

Die Gerätekennung identifiziert den Lesekopf und dient der Zuordnung, nicht der Authentifizierung. Die Geräte- und Sensor-IDs in Home Assistant basieren unverändert auf der Eintrags-ID. Eine per mDNS gemeldete neue Adresse wird nach Prüfung der `box_id` übernommen. Sonst dient **Neu konfigurieren** für einen IP-Wechsel. Für einen anderen Stromzähler sollte ein eigener Eintrag angelegt werden.

Beim Laden, nach einem Fehler und sonst beim ersten Abruf nach mindestens 60 Sekunden prüft die Integration `box_id` und liest `wifi_rssi`. Ein Wechsel zwischen zwei Prüfungen kann zunächst unbemerkt bleiben. Fehlende WLAN-Daten sperren nur das WLAN-Signal. Die gemeldete Firmware des Referenzgeräts ist **2.02.28**. Eine automatische lokale Versionsabfrage ist nicht verifiziert. Die Integration hinterlegt daher keine fest vorgegebene Firmware am Gerät.

| Status Datenqualität | Auswirkung |
| --- | --- |
| `obis` oder `compact` | Gültiges Messpaket aus dem jeweiligen Format |
| `offline`, `invalid`, `stale` | Verbindung, Messformat, Zählersprung oder Zeitstempel fehlerhaft |
| `identity` | Bereits zugeordnete Kennung fehlt, weicht ab oder wird schon verwendet |
| `decreased` | Gesamtbezug oder Einspeisung ist zurückgegangen |
| `tariff` | Nur der betroffene Tarifzähler ist zurückgegangen oder gesprungen und wird ausgeblendet |

Bei Verbindungsfehlern, fehlender Kennung oder unlesbarer Antwort behalten die Sensoren ihre letzten Werte für höchstens zwei fehlgeschlagene Abfragen. Danach und bei allen anderen Fehlern bleiben sie bis zum nächsten gültigen Paket ohne Wert. Der Status meldet die Störung immer sofort. Ein Zähleranstieg gilt als unplausibel, wenn er 1 kWh plus 250 kW über die seit der letzten Messung vergangene Zeit übersteigt. Schlägt bereits die erste Abfrage beim Start fehl, übernimmt Home Assistant die Wiederholungen. Die Prüfung auf Zählerrückgänge gilt während der Laufzeit des Koordinators. Ein Neuladen, auch nach einer Optionsänderung, setzt die Vergleichsbasis zurück.

## Automatisierte Tests

Führe in einer eigenen Python-Umgebung aus dem Projektverzeichnis diese Befehle aus.

```sh
python -m pip install homeassistant==2026.12.2
python -m unittest discover -s tests -v
```

Die Tests verwenden Home Assistant Core 2026.2.3 mit Python 3.13 und Core 2026.12.2 mit Python 3.14. Ein lokaler Testserver liefert synthetische Antworten. Getestet werden unter anderem die Erkennungsdaten im Einrichtungsdialog, die Bestätigung, die Geräte- und Entitätsregistrierung, das Ändern der IP-Adresse und des Intervalls, beide Messformate und deren Wechsel, Zeitfehler, Zählerrückgänge und Wiederverbindung.

Diese Tests prüfen weder echte Multicast-Pakete im Heimnetz noch eine HACS-Installation oder die Kompatibilität aller Leseköpfe. Vor der Umstellung des Energiedashboards die Werte am Gerät verifizieren.
