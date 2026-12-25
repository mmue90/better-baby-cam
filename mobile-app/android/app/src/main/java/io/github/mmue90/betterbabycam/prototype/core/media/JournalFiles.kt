// SPDX-License-Identifier: GPL-3.0-or-later
package io.github.mmue90.betterbabycam.prototype.core.media

import java.io.File

// Ein einzelner Schreiber rotiert nur zwischen vollständigen Blöcken.
internal class JournalFiles(private val root: File, private val limit: Long = 8L * 1024 * 1024) {
    private fun part(i: Int) = File(root,"journal-$i.txt")

    fun append(text: String) {
        check(root.isDirectory || root.mkdirs())
        val bytes = text.toByteArray()
        if(part(0).length() + bytes.size > limit) {
            if(part(3).exists()) check(part(3).delete())
            for(i in 2 downTo 0) if(part(i).exists()) check(part(i).renameTo(part(i+1)))
        }
        part(0).appendBytes(bytes)
    }

    fun snapshot(): File {
        check(root.isDirectory || root.mkdirs())
        val copy = File.createTempFile("export-", ".tmp",root)
        try {
            copy.outputStream().buffered().use { out ->
                for(i in 3 downTo 0) if(part(i).exists()) part(i).inputStream().use { it.copyTo(out) }
            }
            return copy
        } catch(e: Exception) {
            copy.delete()
            throw e
        }
    }

    fun clear() {
        for(i in 0..3) if(part(i).exists()) check(part(i).delete())
    }
}
