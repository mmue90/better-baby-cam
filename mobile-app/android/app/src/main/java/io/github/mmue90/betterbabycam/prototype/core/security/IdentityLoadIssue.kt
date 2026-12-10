package io.github.mmue90.betterbabycam.prototype.core.security

import java.io.IOException
import java.security.UnrecoverableKeyException
import java.security.cert.CertPathValidatorException
import java.security.cert.CertificateExpiredException
import java.security.cert.CertificateNotYetValidException
import javax.crypto.AEADBadTagException

// Keine Rohfehler, Zertifikatsinhalte, Schlüssel oder Pfade in der Diagnose.
internal enum class IdentityLoadIssue(val description: String) {
    MISSING("Keine Laboridentität gespeichert."),
    FILE_MISSING("Identitätsdatei fehlt, obwohl eine frühere Speicherung erkennbar ist."),
    INCOMPLETE("Unvollständiger Speichervorgang. Vorhandene Datei nicht automatisch ersetzt."),
    KEY_MISSING("Verschlüsselter Identitätsspeicher vorhanden, aber Keystore-Schlüssel fehlt."),
    KEY_UNAVAILABLE("Android-Keystore-Schlüssel momentan nicht nutzbar."),
    EXPIRED("Gespeichertes Client- oder CA-Zertifikat abgelaufen."),
    NOT_YET_VALID("Gespeichertes Zertifikat noch nicht gültig. Systemzeit prüfen."),
    INTEGRITY("Authentifizierte Entschlüsselung fehlgeschlagen."),
    READ_FAILED("Identitätsdatei nicht lesbar."),
    VALIDATION("Gespeicherte Identität konnte nicht validiert werden.")
}
internal class IdentityReadException(val issue: IdentityLoadIssue) : IllegalStateException(issue.description)

internal fun classifyIdentityRead(error: Exception): IdentityLoadIssue = when(error) {
    is IdentityReadException -> error.issue
    is CertificateExpiredException -> IdentityLoadIssue.EXPIRED
    is CertificateNotYetValidException -> IdentityLoadIssue.NOT_YET_VALID
    is CertPathValidatorException -> when(error.reason) {
        CertPathValidatorException.BasicReason.EXPIRED -> IdentityLoadIssue.EXPIRED
        CertPathValidatorException.BasicReason.NOT_YET_VALID -> IdentityLoadIssue.NOT_YET_VALID
        else -> IdentityLoadIssue.VALIDATION
    }
    is AEADBadTagException -> IdentityLoadIssue.INTEGRITY
    is UnrecoverableKeyException, is java.security.InvalidKeyException -> IdentityLoadIssue.KEY_UNAVAILABLE
    is IOException -> IdentityLoadIssue.READ_FAILED
    else -> IdentityLoadIssue.VALIDATION
}
internal fun identityReadDescription(error: Throwable): String =
    if(error is IdentityReadException) error.issue.description else "Laboridentität oder gespeicherte Einstellungen nicht lesbar."
