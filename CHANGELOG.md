# Änderungen

[English](docs/CHANGELOG_EN.md)

## 2.0.2 · 26.12.2026

- Unlesbare Antworten, etwa direkt nach einem Aussetzer, werden genauso kurz überbrückt wie fehlende: höchstens zwei fehlgeschlagene Abfragen, beide Fälle zusammengezählt. Gemeldete Zählerfehler, falsche Kennungen, veraltete Zeitstempel und unplausible Zählerstände sperren weiterhin sofort.

## 2.0.1 · 26.12.2026

- Die Integration heißt jetzt **LAN Meter für Poweropti**. Interne Kennung, Entitäts-IDs, Statistik und selbst vergebene Namen bleiben erhalten. Neue Sensoren behalten das Präfix `sensor.powerfox_lan_`.
- Kurze Aussetzer: Jede Mess- und Kennungsabfrage wird bei einem Verbindungsfehler einmal wiederholt. Antwortet das Gerät nicht oder fehlt seine Kennung, bleiben die letzten Werte höchstens zwei fehlgeschlagene Abfragen lang stehen. Eine falsche Kennung sperrt weiterhin sofort.
- Unplausibel hohe Zählerstände werden verworfen und blockieren die folgenden gültigen Werte nicht mehr.
- Tarifwerte von 0 im Kompaktformat gelten als unbekannt. Sie können in der Statistik keinen Zählerrückgang mehr auslösen.
- Die automatische Erkennung übernimmt eine neue IP-Adresse für ein bereits eingerichtetes Gerät.
- Die manuelle Einrichtung funktioniert auch, solange ein Erkennungsvorschlag offen ist.
- **Neu konfigurieren** behält selbst vergebene Eintragsnamen.
- Eigenes Logo und Symbol mit Variante für dunkle Oberflächen.

## 2.0.0 · 21.12.2026

- Einheitliche ID-Endungen unabhängig von der Anzeigesprache.
- Einmalige, freiwillige Umstellung alter Standard-IDs mit Kollisionsprüfung.
- Apache-2.0-Lizenz für den Code und Anleitung zur Statistikprüfung.

## 1.1.1 · 19.12.2026

- Die Integration heißt jetzt **Powerfox LAN**. Home Assistant, HACS und beide Sprachversionen verwenden den neuen Namen.
- Das Update behält die interne Kennung, bereits registrierte Entitäts-IDs und selbst vergebene Eintragsnamen bei.
- Die Dokumentation nennt die vom Betreiber gemeldete PowerOpti-Firmware 2.02.28.

## 1.1.0 · 19.12.2026

- OBIS-Auswertung mit geprüfter Ersatzabfrage im bisherigen Kompaktformat.
- Bestätigte Erkennung über mDNS und Gerätezuordnung über `box_id`, sofern verfügbar. Die bisherigen drei Sensor-IDs bleiben bei einem Update erhalten.
- Abfrageintervall pro Gerät von 1 bis 3.600 Sekunden, standardmäßig 5 Sekunden.
- Diagnose für Datenqualität und WLAN. Letzte Messung und zwei Tarifzähler lassen sich einzeln aktivieren.
- Zusätzliche Tests für Geräteerkennung, Zuordnung, Register, Formatwechsel und Ausfälle.

## 1.0.0 · 19.12.2026

Erste eigenständige Version der Integration PowerOpti LAN.

- Einrichtung und Adressänderung über die Oberfläche auf Deutsch und Englisch.
- Ein Gerät mit Netzleistung, Netzbezug und Einspeisung pro Eintrag.
- Gemeinsame lokale Abfrage im Fünf-Sekunden-Takt.
- Zeitprüfung, Plausibilitätsprüfung und automatische Wiederverbindung.
- Eigene Gerätekennung pro Eintrag und Prüfung auf doppelt verwendete IP-Adressen.
- Tests für das Protokoll und die Einbindung in Home Assistant.
