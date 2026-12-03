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
| Refresh/Release | Verlängerung begrenzt, Freigabe mit Lifetime 0, keine gültige alte Allocation |
| Gesperrte Zieladressen | CreatePermission und ChannelBind gegen private, Link-local-/Metadaten-, Loopback- und CGNAT-Adressen werden abgewiesen; keine Nutzdaten an diese Ziele |
| Relay zu Relay | Zwei getrennte Allocations mit unterschiedlichen WSS-Credentials, bidirektional UDP/TLS |
| Benutzerquote | Vier Allocations für einen Nutzer, fünfte abgewiesen (486); anderer Nutzer kann weiter allokieren |
| TLS-Hostname | Falscher Servername wird abgewiesen |

Der Testclient implementiert nur einen kleinen RFC-8656/8489-Testadapter (IPv4, klassisches MESSAGE-INTEGRITY, UDP-Relay). Er ist kein Produkt-TURN-Client und wird nicht in die App oder den Kinderclient übernommen. Transport TCP/TLS zum TURN-Server ist nicht gleichbedeutend mit TCP-Relay zum Peer; letzteres bleibt deaktiviert. CI und manueller GHCR-Workflow führen die Tests vor Veröffentlichung aus. Ergebnisse: GitHub Actions, Relay CI; keine Abnahme allein durch diesen Test.

## Nicht abgedeckt

Echter WLAN-Isolations-/NAT-/Hairpin-Test (einschließlich Host-Netzwerkmodus), öffentliches DNS/TLS, 443-only-Fallback, Host-Firewall und öffentliche interne Ziele, globale Quote/Rate-/Lastgrenzen, Ablauf bereits bestehender Allocations, langfristiger Refresh/ICE-Restart, DTLS-SRTP/WebRTC und Geräteauthentifizierung, ARM64-Laufzeit, Lastmessung und Dauerlauf. Keine produktive Netzfreigabe.

Referenzen: [RFC 8656](https://www.rfc-editor.org/rfc/rfc8656.html), [RFC 8489](https://www.rfc-editor.org/rfc/rfc8489.html), [coturn](https://manpages.debian.org/trixie/coturn/turnserver.1.en.html).
