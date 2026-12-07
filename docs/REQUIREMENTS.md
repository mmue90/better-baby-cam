# Anforderungen

Version 0.1.0 -- verbindlich gemäß Projektanweisungen.

  ------------------------------------------------------------------------------------------------------
  ID                                  Anforderung
  ----------------------------------- ------------------------------------------------------------------
  R01                                 Full-HD 1920 × 1080

  R02                                 Bild und Ton über WLAN

  R03                                 Lokale direkte Kommunikation ohne externe Server bevorzugen

  R04                                 Externer Signaling-/TURN-Fallback bei Client Isolation

  R05                                 Direkt-WLAN ohne Router

  R06                                 Authentifizierte Ende-zu-Ende-Verschlüsselung

  R07                                 Sichere Gerätekopplung

  R08                                 Kontinuierliche Verbindungsüberwachung und Alarm am Elternclient

  R09                                 Lokale Bewegungs- und Geräuscherkennung

  R10                                 Ereignisgesteuerte Bild- und Tonübertragung

  R11                                 Automatische IR-Nachtsicht

  R12                                 Akkubetrieb beider Clients

  R13                                 USB-C-Laden bei gleichzeitigem Betrieb

  R14                                 Anzeige aller verbundenen Akkustände

  R15                                 Mehrere Kinderclients je Elternclient

  R16                                 Optionale Smartphone-App

  R17                                 Möglichst geringe Hardwarekosten bei Vorrang der Sicherheit

  R18                                 Keine standardmäßige Medienaufzeichnung

  R19                                 Elektrische, thermische und photobiologische Sicherheit
  ------------------------------------------------------------------------------------------------------

## Vorgeschlagene Zielwerte (nicht verbindlich bestätigt)

1080p25, H.264 2--4 Mbit/s, Opus mono 48 kHz/32 kbit/s; Nachtlaufzeit ≥8 h; Heartbeat 2 s, Warnung 4 s, Alarm 6 s; Ereignisnachlauf 30 s; Startlatenz \<1 s bei bestehender Sitzung. Siehe TESTPLAN.md.

## Ergänzung 04.12.2026 (durch Nutzer bestätigt)

**R20 – Fehlertolerante Medienüberwachung:** Bei einem isolierten Ausfall des Audio- oder Videopfads bleibt der jeweils funktionsfähige Medienpfad zur Überwachung verfügbar und wird bei autorisierter Verbindung weiter übertragen. Ein isolierter Medienfehler darf keine gemeinsame Abschaltung erzwingen. Eingeschränkte Überwachung muss eindeutig angezeigt und gemeldet werden; R06/R07/R08/R18/R19 gelten unverändert. Kontinuierliche Übertragung des verbliebenen Mediums als Rückfallstrategie zu R10 vorgeschlagen. Technische Umsetzung und Abnahme offen; siehe CHILD_MEDIA_RESILIENCE.md.

Ergänzung zu R09/R10 (Nutzerwunsch, 04.12.2026): Normales Atmen und leichtes Bettdeckenrascheln sollen keine akustische Ereignisauslösung verursachen. Relevante Geräusche sollen auch bei niedriger Lautstärke erkannt werden. Kalibrierung bei vorgesehenem Mikrofonabstand erforderlich; keine medizinische Atemüberwachung. Geräusch- und Bewegungserkennung bleiben getrennte Auslöser, Fehleralarme unverändert. Abnahme offen.

## Ergänzung 07.12.2026 (durch Nutzer bestätigt)

**R21 – Mehrere Elternclients je Kinderclient:** Ein Kinderclient muss wahlweise mit einem oder mit zwei unabhängig und sicher gekoppelten Elternclients gleichzeitig zur Überwachung betrieben werden können. Beide Elternclients müssen gleichzeitig Ereignisse, Bild und Ton gemäß R01/R02/R09/R10, Zustands- und Akkuinformationen sowie Verbindungs- und Medienfehler gemäß R08/R14/R20 empfangen können. Ein Verbindungsverlust, Abmelden oder Widerruf eines Elternclients darf die Überwachung durch den anderen autorisierten und weiterhin verbundenen Elternclient nicht unterbrechen. R03–R07, R15 und R18 bleiben unverändert. Zwei gleichzeitige Elternclients sind die verbindliche Mindestkapazität im Mehr-Empfänger-Betrieb; mehr als zwei sowie die Kombination mit Smartphone-Apps über diese Mindestkapazität hinaus sind noch nicht festgelegt. Implementierung und Abnahme offen.
