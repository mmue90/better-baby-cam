package io.github.mmue90.betterbabycam.prototype.core.monitoring

// Reine Entscheidungslogik, gemeinsam für alle Überwachungsmodi.
// Verfügbarkeit bedeutet hier nicht, dass die physische Ausgabe bewiesen ist.
internal data class AlarmAvailability(
    val notificationsAllowed: Boolean,
    val toneEnabled: Boolean,
    val vibrationIssue: String?,
) {
    val blockingIssue: String? get() = when {
        !notificationsAllowed -> "Benachrichtigungen oder Alarmkanal deaktiviert."
        !toneEnabled && vibrationIssue != null -> "Kein Alarmweg verfügbar: Ton stumm. $vibrationIssue"
        else -> null
    }

    val description: String get() = when {
        blockingIssue != null -> blockingIssue!!
        !toneEnabled -> "Vibrationsmodus: Ton stumm. Vibration mit Testalarm prüfen."
        vibrationIssue != null -> "Ton aktiv. Vibration eingeschränkt – Testalarm prüfen."
        else -> "Ton und Vibration mit Testalarm prüfen."
    }
}
