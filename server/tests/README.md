# TURN-Integrationstests

Stand 03.12.2026. Teilnachweise zu T03/T05/T06; kein Produktabnahmetest.

## Ausführung

Im Repository-Stamm auf einem Linux-Docker-Host (Docker Engine, OpenSSL, Python 3 auf dem Host):

```bash
docker build -t babycam-relay-ci server
bash server/tests/turn-integration.sh
```

Der Test startet den echten Relay-Container mit den gleichen Ressourcenlimits, schreibgeschütztem Dateisystem und unprivilegiertem Benutzer wie Compose. Ein zweiter Container führt ausschließlich Testcode aus. Ein temporäres internes Docker-Netz (RFC 5737, 192.0.2.0/24) verbindet beide. Es werden keine Ports veröffentlicht, keine Internetziele kontaktiert, keine Produktionsschlüssel oder Medien verwendet. Das Subnetz darf nicht bereits von Docker belegt sein. Temporäre Zertifikate, Container und Netzwerk werden nach dem Test entfernt. Der Testcode wird nicht in das Produkt-Image kopiert.

## Prüfungen

| Teiltest | Erwartung |
|---|---|
| Credential-Ausgabe | WSS mit Zertifikatsprüfung, individuelle Geräteanmeldung und echte TURN-REST-Zugangsdaten |
| Allocate | UDP-Relay über UDP, TCP und TLS als Client-Transport; gültige Antwortintegrität, Port 49160–49259, Lifetime maximal 600 s |
| Fehlende/falsche/abgelaufene Credentials | Allocate-Challenge bzw. Ablehnung (401) auf allen drei Transporten |
| Permission | Unautorisierter Datenverkehr in beide Richtungen wird verworfen; CreatePermission erlaubt den vorgesehenen Peer |
| Send/Data Indication | Zufällige synthetische Nutzdaten bytegenau in beide Richtungen |
| ChannelBind/ChannelData | Zufällige Nutzdaten bytegenau, auch mit TCP/TLS-Padding |
| Refresh/Release | Verlängerung begrenzt, Freigabe mit Lifetime 0, keine Nutzdaten über alte Allocation nach coturn-Löschtimer |
| Gesperrte Zieladressen | CreatePermission und ChannelBind gegen private, Link-local-/Metadaten-, Loopback- und CGNAT-Adressen werden abgewiesen; keine Nutzdaten an diese Ziele |
| Relay zu Relay | Zwei getrennte Allocations mit unterschiedlichen WSS-Credentials, bidirektional UDP/TLS |
| Benutzerquote | Vier Allocations für einen Nutzer, fünfte abgewiesen (486); anderer Nutzer kann weiter allokieren |
| IPv6 | Explizite IPv6-Allocation wird abgewiesen |
| TLS-Hostname | Falscher Servername wird abgewiesen |

Der Testclient implementiert nur einen kleinen RFC-8656/8489-Testadapter (IPv4, klassisches MESSAGE-INTEGRITY, UDP-Relay). Er ist kein Produkt-TURN-Client und wird nicht in die App oder den Kinderclient übernommen. Transport TCP/TLS zum TURN-Server ist nicht gleichbedeutend mit TCP-Relay zum Peer; letzteres bleibt deaktiviert. CI und manueller GHCR-Workflow führen die Tests vor Veröffentlichung aus. Ergebnisse: GitHub Actions, Relay CI; keine Abnahme allein durch diesen Test.

## Nicht abgedeckt

Echter WLAN-Isolations-/NAT-/Hairpin-Test (einschließlich Host-Netzwerkmodus), öffentliches DNS/TLS, 443-only-Fallback, Host-Firewall und öffentliche interne Ziele, globale Quote/Rate-/Lastgrenzen, Ablauf bereits bestehender Allocations, langfristiger Refresh/ICE-Restart, DTLS-SRTP/WebRTC und Geräteauthentifizierung, Lastmessung und Dauerlauf. Keine produktive Netzfreigabe.

Referenzen: [RFC 8656](https://www.rfc-editor.org/rfc/rfc8656.html), [RFC 8489](https://www.rfc-editor.org/rfc/rfc8489.html), [coturn](https://manpages.debian.org/trixie/coturn/turnserver.1.en.html).

## Befund aus dem ersten Testlauf

Coturn 4.6.1-2 verweigerte auch legitime IPv4-Peers. Ursache im 4.6.1-Quellcode: Bereichsanfang :: ist ein Wildcard; IPv4 sortiert vor IPv6, sodass der bisherige IPv6-Sperrbereich auch IPv4 erfasste. Die Korrektur nutzt 16 Bereiche mit Nichtnull-Minima, da diese Version IPv6-Bytes einzeln vergleicht. Die Nulladresse wird bereits von coturn selbst abgewiesen. Keine Freigabe privater Netze. Bei Versionswechsel erneut testen. Refresh(0) nutzt in 4.6.1 einen einsekündigen Löschtimer; Tests berücksichtigen diesen, einschließlich Wiederverwendung der Quote. Erster Lauf: [Relay CI](https://github.com/mmue90/better-baby-cam/actions/runs/47072966612). Korrekturlauf siehe Actions.

Quotentest mit zwei zusätzlichen, ausschließlich für diesen Test verwendeten WSS-Identitäten; damit beeinflussen noch nicht aufgeräumte Sessions vorheriger Negativtests nicht die Viererquote. Das tatsächliche Aufräumverhalten fehlgeschlagener Allokationen bleibt separat zu messen. Bei TCP-Freigabe sind EOF oder Verbindungsreset zulässig (nach bestätigtem Refresh(0)); beides beendet die alte Verbindung. Zweiter Lauf: [Relay CI](https://github.com/mmue90/better-baby-cam/actions/runs/47073470035) – Paketweiterleitung und IP-Sperren erfolgreich, Testanpassungen für TCP-Reset und Quotenisolation nötig.

Dritter Lauf: [Relay CI](https://github.com/mmue90/better-baby-cam/actions/runs/47073724907) – alle Transport-/Daten-, Authentifizierungs-, IPv6-, TLS- und Quotentests bestanden; eine nachfolgende IPv4-Allocation erhielt 437. Der UDP-Testclient bindet deshalb je Sitzung einen eindeutigen Quellport und eröffnet nach Release keine neue unautorisierte Transaktion auf dem alten Socket. Wiederverwendung von 5-Tupeln und Aufräumfristen bleiben ein eigener Wiederverbindungstest.

## Regression coturn 4.19.2

Prüft die tatsächliche Binary-Version im laufenden Container, zusätzlich sind die administrativen TCP-Ports 5766/8080 aus Sicht des Testclients geschlossen. Alle bisherigen TURN-Tests bleiben aktiv. Historische Befunde oben beziehen sich auf 4.6.1-2; für 4.19.2 gilt der vereinfachte IPv6-Nichtnull-Bereich. Reale Host-Firewall und Paket-/CVE-Prüfung weiterhin offen. Ergebnisse siehe Actions.

Seit 05.12.2026 ist AMD64 die einzige Zielarchitektur des Relay-Servers; ARM64-Serverlaufzeittests entfallen auf Nutzerwunsch.
