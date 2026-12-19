# Technik und Testumfang

## Datenweg

Ein gemeinsamer `DataUpdateCoordinator` liest über die HTTP-Sitzung von Home Assistant alle fünf Sekunden einen Datensatz für alle Sensoren. Bei der Einrichtung findet vorab eine einmalige Prüfung statt. Nach dem Entladen endet die regelmäßige Abfrage. Die Integration benötigt keine zusätzlichen Python-Pakete.

Der Client ruft ausschließlich `POST /rpc` auf der eingegebenen privaten IPv4-Adresse auf. Er folgt keinen Weiterleitungen, setzt eine Zeitgrenze von drei Sekunden und verwirft Antworten über 2.048 Byte. Protokollgrundlage ist der [Hinweis von Michael Beyhs im EVCC-Projekt](https://github.com/evcc-io/evcc/issues/37009). Version 1.0.0 unterstützt gezielt die beobachtete JSON-RPC-Methode `getConfig` mit dem Schlüssel `tnerruc`.

Die Integration erwartet acht durch Leerraum getrennte Ganzzahlen im Base64-kodierten Ergebnis. Die Positionen beginnen bei 1.

| Position | Auswertung |
| --- | --- |
| 1 | Nur der beobachtete Wert 0 wird akzeptiert. |
| 2 | Unix-Zeit in Sekunden, höchstens 30 Sekunden alt und höchstens 5 Sekunden voraus |
| 3 | Vorzeichenbehaftete Leistung in Watt |
| 4 | Netzbezug in Wh, für Home Assistant durch 1.000 geteilt |
| 7 | Einspeisung in Wh, für Home Assistant durch 1.000 geteilt |
| 5, 6 und 8 | Formatprüfung ohne inhaltliche Zuordnung |

Die Zuordnung der Register wurde am Referenzgerät anhand der Zählerstände überprüft. Die Bedeutung zusätzlicher Felder und die Kompatibilität anderer Firmwarestände sind offen. Die Integration versucht keine alternativen Endpunkte.

## Fehlerbehandlung

Wenn eine aktive Abfrage scheitert, setzt Home Assistant die drei Sensoren auf **nicht verfügbar**. Der letzte gültige Stand dient weiter zur Prüfung des nächsten Pakets. Der erste fehlerfreie Abruf stellt die Verfügbarkeit wieder her. Beim Start einer bereits konfigurierten Integration übernimmt Home Assistant die Wiederholungsversuche.

Die Prüfung auf fallende Energiezähler gilt während der Laufzeit des jeweiligen Koordinators. Beim Neuladen oder Neustart dient die erste gültige Messung als neue Referenz. Ein echter Zählerwechsel erfordert deshalb einen neuen Eintrag, damit keine unterschiedlichen Zählerhistorien vermischt werden. Ein anfänglicher Einspeisestand von 0 kWh ist zulässig.

Die beiden Zähler melden `energy` und `total_increasing`, die Netzleistung meldet `power` und `measurement`. Die Statistik hängt zusätzlich von der Recorder-Konfiguration ab. Der Dauerbetrieb bei gesperrtem Internetzugang ist geräteabhängig. Diese Integration ändert weder Firmware noch Firewall.

## Automatisierte Tests

Aus dem entpackten Hauptverzeichnis in einer eigenen Python-Umgebung ausführen. Für Core 2026.12.2 wurde Python 3.14.11 verwendet, für Core 2026.2.3 Python 3.13.11.

```sh
python -m pip install homeassistant==2026.12.2
python -m unittest discover -s tests -v
```

Der lokale HTTP-Testserver liefert ausschließlich synthetische Antworten über Loopback. Die Tests laden die Integration über Home Assistant Core mit temporärer Konfiguration. Sie prüfen den Dialog, die Geräte- und Entitätsregistrierung, den periodischen Abruf, IP-Wechsel, zwei Geräte, Formatfehler, Zeitfehler, Rücksprünge und die Erholung nach einer Störung. Die allgemeine Warnung von Home Assistant für selbst installierte Integrationen ist zu erwarten.

Ein Test mit einem simulierten Zähler kann die konkrete Modell- und Firmwareprüfung, einen Langzeittest am Gerät oder die Prüfung der Energiebilanz vor Ort nicht ersetzen.
