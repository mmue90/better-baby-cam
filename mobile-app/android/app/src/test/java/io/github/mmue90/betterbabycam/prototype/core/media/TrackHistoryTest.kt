package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.assertEquals
import org.junit.Test

class TrackHistoryTest {
    @Test fun startupRecoveryAndExpiry() {
        val rows = mutableListOf<String>()
        val trace = TrackHistory { rows.add(it) }
        trace.observe("audio",false,0,"start")
        for(kind in listOf("audio","video")) {
            trace.observe(kind,true,20,"")
            trace.observe(kind,false,100,"rtp")
            trace.observe(kind,false,120,"rtp")
        }
        trace.observe("audio",true,200,"")
        trace.finish(300)
        trace.observe("video",false,400,"start")
        assertEquals(listOf("gap kind=audio reason=rtp","gap kind=video reason=rtp",
            "resume kind=audio duration_ms=100","gap_end kind=video recovered=false duration_ms=200"),rows)
    }
}
