# Bestehende Installation sicher umstellen

Das Update selbst ändert keine bestehenden Sensor-IDs. Keine Integration löschen oder neu einrichten. Domain und Unique-IDs bleiben gleich. Die Option unter Konfigurieren gilt einmalig für genau dieses Gerät.

## Vor dem Umbenennen

1. Vollständiges Backup einschließlich Recorder-Datenbank erstellen und außerhalb der Instanz sichern. Externe Datenbanken separat sichern. Konfiguration beider Dashboards und Zuordnung der Strompreise dokumentieren.
2. Pro Sensor bisherige ID, Unique-ID und Aktivierungszustand festhalten. Ziel-IDs im Entitätsregister und unter Entwicklerwerkzeuge → Statistik prüfen. Bei vorhandenen Zielstatistiken stoppen, auch wenn dort keine aktive Entität existiert.
3. Für Bezug und Einspeisung in kWh jeweils dieselben abgeschlossenen Stunden vor und nach dem Wechsel vergleichen. Vorher Zeitstempel, state und sum der letzten abgeschlossenen Stunde, eines älteren Tages und eines früheren Monats sichern. Zusätzlich aktuelle Zählerstände mit Uhrzeit und die bisherigen Kosten erfassen. Bei Leistung Mittelwert, Minimum und Maximum in W prüfen.
4. Verwendungen in Energieeinstellungen, Karten, YAML, Automationen und externen Verbrauchern erfassen. Den früheren Wechsel von Cloud zu LAN dokumentiert lassen.

## Umstellung

Unter Konfigurieren die einmalige Umbenennung nur nach dieser Prüfung wählen. Sie ersetzt bei passenden Standard-IDs dieses Geräts poweropti_lan durch powerfox_lan. Sie prüft belegte Entitäts-IDs, aber keine historischen Statistik-IDs. Abweichende eigene IDs einzeln in den Entitätseinstellungen ändern. Keine zweite Zählerquelle hinzufügen. Die Software schreibt keine historischen Messwerte.

| Endung | Messgröße |
|---|---|
| netzleistung | Netzleistung |
| netzbezug | Netzbezug |
| einspeisung | Einspeisung |
| datenqualitat | Datenqualität |
| netzbezug_tarif_1 | Tarif 1 |
| netzbezug_tarif_2 | Tarif 2 |
| letzte_messung | Letzte Messung |
| wlan_signal | WLAN-Signal |

## Nachkontrolle und Rückweg

Die ursprünglichen Unique-IDs, deaktivierten Sensoren und aktuellen Werte kontrollieren. Verweise in beiden Dashboards prüfen und bei Bedarf auf die neuen IDs ändern. Preise unverändert lassen. Dieselben historischen Zeitpunkte einschließlich sum vergleichen. Nach der nächsten abgeschlossenen Stunde erneut prüfen, ob der Zuwachs plausibel ist und keine zweite Reihe oder Kostenspitze entstanden ist.

Bei Lücken oder doppelten Reihen stoppen. Keine Statistik löschen, summieren oder zurücksetzen. Zuerst klären, unter welcher ID die Historie liegt. Bei eindeutiger Zuordnung freie ursprüngliche IDs und Verweise zurücksetzen und Vergleich wiederholen. Ein Software-Downgrade allein setzt die Registry nicht zurück. Vollständiges Backup nur nach Prüfung des möglichen Verlusts neuer Daten wiederherstellen.
