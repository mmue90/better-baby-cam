// SPDX-License-Identifier: GPL-3.0-or-later
package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.assertEquals
import org.junit.Test
import kotlin.io.path.createTempDirectory

class JournalFilesTest {
    @Test fun historySurvivesReopenAndRotatesInOrder() {
        val dir = createTempDirectory().toFile()
        try {
            repeat(1000) { JournalFiles(dir,5).append("$it\n") }
            val files = JournalFiles(dir,5)
            val snapshot = files.snapshot()
            files.clear()
            assertEquals("996\n997\n998\n999\n",snapshot.readText())
            files.append("neu")
            assertEquals("neu",files.snapshot().readText())
        } finally { dir.deleteRecursively() }
    }
}
