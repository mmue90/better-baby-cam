package io.github.mmue90.betterbabycam.prototype.core.security

import java.security.cert.CertificateExpiredException
import java.security.cert.CertificateNotYetValidException

// Ausschließlich feste Meldungen, keine Exception-Texte, Pfade oder Schlüssel.
internal enum class ImportStage(val description: String) {
    INPUT("Ungültige Containergröße oder Passwortlänge."),
    READ_P12("client.p12 nicht lesbar."),
    READ_CA("ca.pem nicht lesbar."),
    READ_MANIFEST("peers.json nicht lesbar."),
    CA_PARSE("CA-Datei enthält kein einzelnes gültiges X.509-Zertifikat."),
    MANIFEST("peers.json entspricht nicht dem erwarteten Format."),
    PKCS12_OPEN("PKCS12 konnte nicht geöffnet werden. Passwort, Datei oder Verschlüsselungsverfahren prüfen."),
    KEY_ENTRY("Genau ein privater Client-Schlüssel erforderlich."),
    KEY_READ("Privater Client-Schlüssel konnte nicht gelesen werden."),
    CHAIN("Zertifikatskette oder zusätzliche Einträge passen nicht zur Labor-CA."),
    CA_PIN("CA-Fingerprint stimmt nicht."),
    CA_VALIDATION("Labor-CA ungültig. Gültigkeit, Rolle und Signatur prüfen."),
    CLIENT_PIN("Client-SPKI-Fingerprint stimmt nicht."),
    LEAF_VALIDATION("Client-Zertifikat ungültig. Zeit, Rolle, Identität und Vertrauenskette prüfen."),
    KEY_MATCH("Privater Schlüssel passt nicht zum Client-Zertifikat oder Signaturprüfung fehlgeschlagen."),
}
internal enum class ImportReason(val description: String) {
    EXPIRED("Zertifikat abgelaufen."),
    NOT_YET_VALID("Zertifikat noch nicht gültig. Systemzeit prüfen."),
    OTHER(""),
}
internal class IdentityImportException(val stage: ImportStage, val reason: ImportReason) :
    IllegalArgumentException(stage.description)

internal fun <T> importStage(stage: ImportStage, action: () -> T): T = try {
    action()
} catch (e: IdentityImportException) {
    throw e
} catch (e: Exception) {
    val reason = when(e) {
        is CertificateExpiredException -> ImportReason.EXPIRED
        is CertificateNotYetValidException -> ImportReason.NOT_YET_VALID
        else -> ImportReason.OTHER
    }
    throw IdentityImportException(stage,reason)
}
internal fun identityImportDescription(error: Throwable): String =
    if(error is IdentityImportException) {
        "Import abgelehnt [${error.stage.name}]: ${error.stage.description}" +
            if(error.reason == ImportReason.OTHER) "" else " ${error.reason.description}"
    } else "Import abgelehnt [UNKNOWN]: Prüfung konnte nicht abgeschlossen werden."
