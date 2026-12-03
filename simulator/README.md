# simulator

Simulierte Kamera, Audio und Akkudaten; noch nicht implementiert.

## Alpha-2-Testserver (Entwurf)

Entwicklungsauftrag und gemeinsame Schnittstelle: [NETWORK_SECURITY_ALPHA2.md](../docs/NETWORK_SECURITY_ALPHA2.md). Python-WSS-Server mit TLS 1.3/mTLS, separater Labor-PKI, DNS-SD, HB/ACK, simulierten Sensor-/Akkudaten und lokal steuerbaren Fehlern. Kein Produktions-Signaling/TURN, keine echten Medien. Umsetzung erfolgt separat; in diesem Branch keine Serverimplementierung.
