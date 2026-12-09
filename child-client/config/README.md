# child-client/config

Validierte lokale Labor-Konfiguration (config_version 1). Feste Kamerageometrie D9c:
1640×1232 bei 25 fps, Lores 320×240, 3 Mbit/s H.264. Keine auswählbaren Profile.
Bei bestehender Installation `/etc/babycam/config.yaml` sichern und ausschließlich
`video.width: 1640` und `video.height: 1232` ändern (Schlüssel width/height im
Abschnitt video). Sonstige Werte einschließlich sound_detection beibehalten.
Der Installer überschreibt eine vorhandene Konfiguration nicht. Explizite alte oder
abweichende Auflösungen werden abgelehnt; fehlende video-Felder verwenden die neuen
festen Standardwerte. Schema und config_version bleiben unverändert.
