<img align="right" width="84" height="84" alt="LAN Meter für Poweropti" src="custom_components/poweropti_lan/brand/icon.png">

# LAN Meter für Poweropti

**Home Assistant · Version 2.0.2 · Deutsch und Englisch**

Bestätige deinen automatisch erkannten PowerOpti oder gib seine lokale IP-Adresse ein. Home Assistant zeigt Netzleistung, Bezug und Einspeisung in einem Gerät. Alle Messwerte kommen aus dem lokalen Netz. Die Integration benötigt weder Powerfox-Konto noch API-Schlüssel, MQTT oder YAML.

[English guide](docs/EN.md) · [Firewall-Regeln](#firewall-regeln-für-den-lokalen-betrieb) · [Technische Hinweise und Tests](docs/TECHNIK.md) · [Änderungen](CHANGELOG.md)

## Update von PowerOpti LAN oder Powerfox LAN

Bei der Ersteinrichtung lautet das Präfix standardmäßig `sensor.powerfox_lan_`. Bereits registrierte IDs bleiben erhalten. [Optionale Migration und Statistikprüfung](docs/MIGRATION.md) · [Herstellerhinweise](DISCLAIMER.md) · [Lizenz und Bildrechte](NOTICE)

Aktualisiere den bestehenden Eintrag über HACS oder ersetze den Ordner `custom_components/poweropti_lan` und starte Home Assistant neu. **Behalte den bisherigen Integrationseintrag.** Prüfe beim Wechsel von 1.0.0 die IP-Zuordnung. Ab 1.1.0 ordnet die Integration den Lesekopf nach der ersten erfolgreichen Abfrage anhand seiner Gerätekennung zu, sofern verfügbar.

Bereits vorhandene YAML-Sensoren, Powerfox-Cloud-Sensoren oder andere Integrationen bleiben separat. Es gibt keine automatische Übernahme ihrer Statistik.

## Installation

### Über HACS

1. Kopiere die URL dieses GitHub-Repositorys. Öffne in HACS das Menü oben rechts und wähle **Benutzerdefinierte Repositorys**.
2. Füge die URL als Typ **Integration** hinzu. Suche **LAN Meter für Poweropti** und lade die Integration herunter.
3. Starte Home Assistant neu, sobald eine kurze Unterbrechung der Automationen möglich ist. Fahre mit [Einrichtung](#einrichtung) fort.

### Manuell

1. Wähle auf GitHub **Code → Download ZIP**. Entpacke das Archiv und öffne darin den Ordner `custom_components`.
2. Kopiere **nur den Unterordner `poweropti_lan`** in den Ordner `custom_components` deiner Home-Assistant-Konfiguration. Falls er fehlt, lege `custom_components` neben `configuration.yaml` an. Andere Integrationen bleiben erhalten.
3. Kontrolliere den Pfad. Unter Home Assistant OS muss die Datei `/config/custom_components/poweropti_lan/manifest.json` vorhanden sein.
4. Starte Home Assistant neu. Das unterbricht Automationen kurz.

## Einrichtung

1. Öffne **Einstellungen → Geräte & Dienste**. Wenn Home Assistant den PowerOpti über mDNS findet, prüfe die vorgeschlagene Adresse und bestätige die Einrichtung.
2. Fehlt der Vorschlag, wähle **Integration hinzufügen → LAN Meter für Poweropti**. Gib die private IPv4-Adresse ein, zum Beispiel `192.168.1.50`. Diese Variante funktioniert auch über getrennte Netze, sofern die HTTP-Verbindung erlaubt ist.
3. Unter **Konfigurieren** kannst du das Abfrageintervall pro Gerät auf 1 bis 3.600 ganze Sekunden setzen. Standard sind 5 Sekunden. Häufigere Abfragen erzeugen mehr Netzwerkverkehr und liefern nur dann neue Werte, wenn der Zähler sie bereitstellt.

## Firewall-Regeln für den lokalen Betrieb

**Sperre die Powerfox-Cloud nur für den PowerOpti und lasse die Zeitsynchronisation (NTP) zu.** Die Integration selbst ändert keine Firewall-Regeln. Bei [Tests mit Firmware 2.0.2.x](https://github.com/michaelbeyhs/poweropti-local#faq) startete die lokale Schnittstelle nach einem Neustart erst, als der Lesekopf seine Uhr synchronisieren konnte. Für die gemeldete Version 2.02.28 ist das noch nicht separat bestätigt.

### Beispiel für UniFi

Wähle den PowerOpti als Quelle, etwa über eine reservierte DHCP-Adresse. **Die NTP-Freigabe muss vor der Internetsperre greifen.** Verwende dafür [geordnete Firewall-Regeln](https://help.ui.com/hc/en-us/articles/115003173168-Zone-Based-Firewalls-in-UniFi). Eine zusätzliche pauschale Internetsperre für das Gerät kann die Ausnahme unwirksam machen.

| Reihenfolge | Quelle → Ziel | Zielport | Aktion |
| --- | --- | --- | --- |
| 1 | PowerOpti → lokaler DNS-Server, z. B. Router | UDP und TCP 53 | Erlauben |
| 2 | PowerOpti → Zeitserver für `pool.ntp.org` | UDP 123 | Erlauben |
| 3 | PowerOpti → übriges Internet (WAN) | Alle | Blockieren |

Die IP-Adressen von `pool.ntp.org` können wechseln. Wenn die Firewall den Namen nicht laufend auflöst, erlaube dem PowerOpti ausgehend UDP 123 ins Internet oder leite den Namen per lokalem DNS auf einen funktionierenden NTP-Server im LAN um.

**Im LAN** muss Home Assistant den PowerOpti auf TCP-Port 80 erreichen können. Bei getrennten VLANs auch den Antwortverkehr zulassen. Keine Portweiterleitung aus dem Internet einrichten.

**Nach einem Neustart** prüfst du am Sensor **Datenqualität** und bei Bedarf an **Letzte Messung**, ob frische Werte eintreffen. Bleiben sie aus, prüfe zuerst DNS, NTP und die Reihenfolge der Regeln. Bei aktiver Sperre erhalten Powerfox-App und Portal keine neuen Cloud-Messwerte. Auch Firmwareupdates über die Cloud können ausbleiben.

## Messwerte

| Sensor | Einheit | Standard | Bedeutung |
| --- | --- | --- | --- |
| Netzleistung | W | Aktiv | Positiv bei Bezug, negativ bei Einspeisung. 0 W ist gültig. |
| Netzbezug | kWh | Aktiv | Bezug insgesamt (1.8.0) |
| Einspeisung | kWh | Aktiv | Ins Netz abgegebene Energie (2.8.0) |
| Datenqualität | Status | Aktiv | Messformat oder Ursache einer Störung |
| WLAN-Signal | dBm | Aktiv | Empfang des PowerOpti, falls unterstützt |
| Netzbezug Tarif 1 und 2 | kWh | Optional, zwei Sensoren | Teilzähler 1.8.1 und 1.8.2, sofern geliefert |
| Letzte Messung | Zeit | Optional | Gerätezeit der letzten Leistungsmessung |

Optionale Sensoren kannst du am Gerät unter **Entitäten** aktivieren. Der Zeitstempel ändert sich häufig und kann viele Recorder-Einträge erzeugen. Bei einem Eintarifzähler bleiben die Tarifwerte möglicherweise bei null oder sind nicht verfügbar. Verwende für die Gesamtbilanz nur den Gesamtbezug oder die passenden Teilzähler. Die Summe beider Varianten würde den Bezug doppelt zählen.

Die Energiezähler haben eine Auflösung von 0,001 kWh. Beide Zählerstände stehen zusätzlich als Attribute `bezug_kwh` und `einspeisung_kwh` an der Netzleistung zur Verfügung.

## Energiedashboard

Prüfe zuerst die Zählerstände und die Richtung der Leistung am Stromzähler. Wähle bei Bedarf in der Energiekonfiguration **Netzbezug** für den Strom aus dem Netz und **Einspeisung** für die Rückgabe ins Netz. **Netzleistung** ist die aktuelle Leistung.

Die Integration lässt deine bestehenden Datenquellen und Preise unverändert. Hinterlege dieselbe Energiemenge nur einmal. Falls bereits ein Cloud-Zähler aktiv ist, prüfe die lokalen Werte zunächst parallel. Vorhandene Statistiken bleiben bei den ursprünglichen Entitäten. Die neuen Sensoren starten ihre eigene Historie.

## Kompatibilität

Für den PowerOpti wurde die Firmware **2.02.28** gemeldet. Die Versionsangabe stammt vom Betreiber des Referenzgeräts. Die Integration liest die Firmwareversion nicht automatisch aus. Ein vollständiger Praxistest aller Funktionen auf diesem Firmwarestand steht noch aus.

- Die Integration nutzt einen inoffiziellen lokalen Lesezugriff für PowerOpti-Stromzähler. Ein funktionierendes Antwortformat wurde an einem realen Gerät beobachtet. Andere Firmwarestände und Zählertypen können abweichen. Es gibt keine Garantie für alle Modelle.
- Der Dialog akzeptiert private IPv4-Adressen aus den Bereichen 10.x.x.x, 172.16.x.x bis 172.31.x.x und 192.168.x.x. Home Assistant muss den PowerOpti im lokalen Netz über TCP-Port 80 erreichen. Gib die Adresse ohne `http://`, Port oder Pfad ein.
- Die Abfrage läuft über unverschlüsseltes HTTP im eigenen Netz. Gib diesen Port nicht im Internet frei. Die Integration selbst kontaktiert weder den Hersteller noch einen anderen Cloud-Dienst. Das Gerät kann unabhängig davon eigene Verbindungen aufbauen.
- Die Geräteuhr muss stimmen. Die Integration kann den Lesekopf nur dann automatisch erkennen, wenn seine mDNS-Ankündigung das Home-Assistant-Netz erreicht und eine gültige Gerätekennung vorliegt.
- Die Software wurde mit Home Assistant Core 2026.2.3 und 2026.12.2 in getrennten Testumgebungen geprüft. Für die automatisierten Tests antwortet ein simuliertes Gerät.

## Probleme beheben

| Beobachtung | Was du prüfen kannst |
| --- | --- |
| Die Integration fehlt in der Liste | Prüfe den Ordnerpfad, starte Home Assistant vollständig neu und lade die Oberfläche neu. |
| Verbindung fehlgeschlagen | Prüfe die Adresse im Router, die WLAN-Verbindung und die Freigabe von Home Assistant zum Gerät. |
| Antwort nicht unterstützt | Prüfe, ob die IP-Adresse tatsächlich zum PowerOpti gehört. Die Firmware muss das unterstützte Format liefern. |
| Zeitstempel ungültig | Prüfe die Systemzeit und warte nach dem Einschalten auf die Zeitsynchronisation des Geräts. |
| Messwerte vorübergehend nicht verfügbar | Kurze Aussetzer und unlesbare Antworten überbrückt die Integration mit den letzten Werten, höchstens zwei fehlgeschlagene Abfragen lang. **Datenqualität** zeigt die Störung sofort. Danach versucht sie es automatisch weiter. Prüfe bei anhaltenden Fehlern die Protokolle von Home Assistant. |
| IP-Adresse geändert | Erreicht die mDNS-Ankündigung Home Assistant und ist die Gerätekennung gespeichert, wird die neue Adresse automatisch übernommen. Sonst wähle am bestehenden Integrationseintrag **Neu konfigurieren**. Verwende diese Option für denselben Zähler. Eine reservierte DHCP-Adresse vermeidet häufige Änderungen. |
| Datenqualität meldet Kompaktformat | Gültige alternative Messung. Nach fünf Minuten versucht die Integration erneut das OBIS-Format. |
| Gerätekennung fehlt oder weicht ab | Prüfe die DHCP-Zuordnung. Bei gespeicherter Kennung verwirft die Integration neue Messungen, wenn die Prüfung fehlschlägt. Fehlt die Kennung nur kurz, bleiben die letzten Werte stehen. |
| Zählerrückgang | Vergleiche die Stände am Stromzähler. Der Schutz für Gesamtzähler gilt bis zum Neuladen oder Neustart. |
| Tarifzähler zurückgegangen | Nur der betroffene Tarif ist gesperrt. Die Gesamtwerte bleiben nutzbar. |

Die Gerätekennung gehört zum PowerOpti-Lesekopf. Ein Wechsel des physischen Stromzählers bei gleichem Lesekopf ist damit nicht automatisch erkennbar. Für einen anderen physischen Zähler erstelle einen eigenen Integrationseintrag. Mehrere PowerOptis lassen sich einzeln einrichten und in Home Assistant umbenennen.

## Entfernen

Entferne zuerst bei Bedarf Verweise im Energiedashboard und in eigenen Automationen. Entferne anschließend den Eintrag unter **Geräte & Dienste**. Wenn kein Eintrag mehr benötigt wird, kannst du den Ordner `custom_components/poweropti_lan` löschen und Home Assistant neu starten.

## Hintergrund

LAN Meter für Poweropti ist ein eigenständiges Community-Projekt. Die [Beschreibung des lokalen Messzugriffs im EVCC-Issue 37009](https://github.com/evcc-io/evcc/issues/37009) geht auf Michael Beyhs zurück. Danke auch für seine [Dokumentation der lokalen Schnittstelle und der OBIS-Felder](https://github.com/michaelbeyhs/poweropti-local). Beide Integrationen sind eigenständig. LAN Meter für Poweropti hat keine Abhängigkeit von EVCC. Die technische Dokumentation erläutert das unterstützte Format und die Grenzen der Messprüfung.
