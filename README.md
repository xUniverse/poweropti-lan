<img align="right" width="84" height="84" alt="PowerOpti LAN" src="custom_components/poweropti_lan/brand/icon.png">

# PowerOpti LAN

**Home Assistant · Version 1.0.0 · Deutsch und Englisch**

Trage die lokale IP-Adresse deines PowerOpti ein. Home Assistant legt ein Gerät mit drei Sensoren an. Alle fünf Sekunden liest die Integration mit einer einzigen Anfrage die Momentanleistung und beide Zählerstände. Du brauchst weder ein Powerfox-Konto noch einen API-Schlüssel für diese Abfrage.

[English guide](docs/EN.md) · [Technische Hinweise und Tests](docs/TECHNIK.md) · [Änderungen](CHANGELOG.md)

## Installation

### Über HACS

1. Kopiere die URL dieses GitHub-Repositorys. Öffne in HACS das Menü oben rechts und wähle **Benutzerdefinierte Repositorys**.
2. Füge die URL als Typ **Integration** hinzu. Suche **PowerOpti LAN** und lade die Integration herunter.
3. Starte Home Assistant neu, sobald eine kurze Unterbrechung der Automationen möglich ist. Fahre mit [Einrichtung](#einrichtung) fort.

### Manuell

1. Wähle auf GitHub **Code → Download ZIP**. Entpacke das Archiv und öffne darin den Ordner `custom_components`.
2. Kopiere **nur den Unterordner `poweropti_lan`** in den Ordner `custom_components` deiner Home-Assistant-Konfiguration. Falls er fehlt, lege `custom_components` neben `configuration.yaml` an. Andere Integrationen bleiben erhalten.
3. Kontrolliere den Pfad. Unter Home Assistant OS muss die Datei `/config/custom_components/poweropti_lan/manifest.json` vorhanden sein.
4. Starte Home Assistant neu. Das unterbricht Automationen kurz.

## Einrichtung

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**.
2. Suche nach **PowerOpti LAN**. Gib die private IPv4-Adresse ein, zum Beispiel `192.168.1.50`. Bestätige die Eingabe.

Home Assistant prüft vor dem Speichern, ob das Gerät ein unterstütztes Messpaket liefert. Danach findest du die drei Sensoren direkt am Gerät. Es sind keine YAML-Einträge, Helfer, MQTT-Themen oder zusätzlichen Apps erforderlich.

## Messwerte

| Sensor | Einheit | Bedeutung |
| --- | --- | --- |
| Netzleistung | W | Positiv bei Bezug, negativ bei Einspeisung. 0 W ist ein gültiger Wert. |
| Netzbezug | kWh | Fortlaufender Zählerstand für die aus dem Netz bezogene Energie |
| Einspeisung | kWh | Fortlaufender Zählerstand für die ins Netz abgegebene Energie |

Die Energiezähler haben eine Auflösung von 0,001 kWh. Beide Zählerstände stehen zusätzlich als Attribute `bezug_kwh` und `einspeisung_kwh` an der Netzleistung zur Verfügung.

## Energiedashboard

Prüfe zuerst die Zählerstände und die Richtung der Leistung am Stromzähler. Wähle bei Bedarf in der Energiekonfiguration **Netzbezug** für den Strom aus dem Netz und **Einspeisung** für die Rückgabe ins Netz. **Netzleistung** ist die aktuelle Leistung.

Die Integration lässt deine bestehenden Datenquellen und Preise unverändert. Hinterlege dieselbe Energiemenge nur einmal. Falls bereits ein Cloud-Zähler aktiv ist, prüfe die lokalen Werte zunächst parallel. Vorhandene Statistiken bleiben bei den ursprünglichen Entitäten. Die neuen Sensoren starten ihre eigene Historie.

## Kompatibilität

- Die Integration nutzt einen inoffiziellen lokalen Lesezugriff für PowerOpti-Stromzähler. Ein funktionierendes Antwortformat wurde an einem realen Gerät beobachtet. Andere Firmwarestände und Zählertypen können abweichen. Es gibt keine Garantie für alle Modelle.
- Der Dialog akzeptiert private IPv4-Adressen aus den Bereichen 10.x.x.x, 172.16.x.x bis 172.31.x.x und 192.168.x.x. Home Assistant muss den PowerOpti im lokalen Netz über TCP-Port 80 erreichen. Gib die Adresse ohne `http://`, Port oder Pfad ein.
- Die Abfrage läuft über unverschlüsseltes HTTP im eigenen Netz. Gib diesen Port nicht im Internet frei. Die Integration selbst kontaktiert weder den Hersteller noch einen anderen Cloud-Dienst. Das Gerät kann unabhängig davon eigene Verbindungen aufbauen.
- Die Geräteuhr muss stimmen. Ob ein PowerOpti nach einem Neustart ohne Internet seine Zeit synchronisieren kann, hängt von seiner Firmware und der Netzkonfiguration ab.
- Die Software wurde mit Home Assistant Core 2026.2.3 und 2026.12.2 in getrennten Testumgebungen geprüft. Für die automatisierten Tests antwortet ein simuliertes Gerät.

## Probleme beheben

| Beobachtung | Was du prüfen kannst |
| --- | --- |
| Die Integration fehlt in der Liste | Prüfe den Ordnerpfad, starte Home Assistant vollständig neu und lade die Oberfläche neu. |
| Verbindung fehlgeschlagen | Prüfe die Adresse im Router, die WLAN-Verbindung und die Freigabe von Home Assistant zum Gerät. |
| Antwort nicht unterstützt | Prüfe, ob die IP-Adresse tatsächlich zum PowerOpti gehört. Die Firmware muss das unterstützte Format liefern. |
| Zeitstempel ungültig | Prüfe die Systemzeit und warte nach dem Einschalten auf die Zeitsynchronisation des Geräts. |
| Messwerte vorübergehend nicht verfügbar | Die Integration versucht es automatisch erneut. Prüfe bei anhaltenden Fehlern die Protokolle von Home Assistant. |
| IP-Adresse geändert | Wähle am bestehenden Integrationseintrag **Neu konfigurieren**. Verwende diese Option für denselben Zähler. Eine reservierte DHCP-Adresse vermeidet häufige Änderungen. |

Der Zähler sendet in diesem Messpaket keine verifizierbare Seriennummer. Prüfe die Gerätezuordnung bei Adressänderungen. Für einen anderen physischen Zähler erstelle einen eigenen Integrationseintrag. Mehrere PowerOptis lassen sich einzeln einrichten und in Home Assistant umbenennen.

## Entfernen

Entferne zuerst bei Bedarf Verweise im Energiedashboard und in eigenen Automationen. Entferne anschließend den Eintrag unter **Geräte & Dienste**. Wenn kein Eintrag mehr benötigt wird, kannst du den Ordner `custom_components/poweropti_lan` löschen und Home Assistant neu starten.

## Hintergrund

PowerOpti LAN ist ein eigenständiges Community-Projekt. Die [Beschreibung des lokalen Messzugriffs im EVCC-Issue 37009](https://github.com/evcc-io/evcc/issues/37009) geht auf Michael Beyhs zurück. Die Integration hat keine Abhängigkeit von EVCC. Die technische Dokumentation erläutert das unterstützte Format und die Grenzen der Messprüfung.
