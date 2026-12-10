package io.github.mmue90.betterbabycam.prototype.core.security

import org.junit.Assert.*
import org.junit.Test
import java.io.IOException
import java.security.InvalidKeyException
import java.security.cert.CertificateExpiredException
import java.security.cert.CertificateNotYetValidException
import javax.crypto.AEADBadTagException

class IdentityLoadIssueTest {
    @Test fun distinguishesExpiredFromMissingAndIntegrityFailure() {
        assertEquals(IdentityLoadIssue.EXPIRED,classifyIdentityRead(CertificateExpiredException()))
        assertEquals(IdentityLoadIssue.NOT_YET_VALID,classifyIdentityRead(CertificateNotYetValidException()))
        assertEquals(IdentityLoadIssue.KEY_MISSING,classifyIdentityRead(IdentityReadException(IdentityLoadIssue.KEY_MISSING)))
        assertEquals(IdentityLoadIssue.INTEGRITY,classifyIdentityRead(AEADBadTagException()))
        assertEquals(IdentityLoadIssue.READ_FAILED,classifyIdentityRead(IOException()))
        assertEquals(IdentityLoadIssue.KEY_UNAVAILABLE,classifyIdentityRead(InvalidKeyException()))
    }
    @Test fun safeDescriptionNeverLeaksOriginalException() {
        assertFalse(identityReadDescription(IOException("private test text")).contains("private test text"))
        assertEquals(IdentityLoadIssue.FILE_MISSING.description,
            identityReadDescription(IdentityReadException(IdentityLoadIssue.FILE_MISSING)))
    }
}
