package io.github.mmue90.betterbabycam.prototype.core.monitoring

// Nur explizite, redigierte Zustandsmeldungen; keine Adressen, UUIDs, Nachrichten,
// Zertifikate, Schlüssel oder WLAN-Namen. Flüchtig, begrenzt, kein Auto-Upload.
internal class DiagnosticJournal(private val limit: Int = 4096) {
    init { require(limit in 1..4096) }
    private val lines = ArrayDeque<String>()
    private var cached: List<String>? = null
    var dropped: Long = 0
        private set
    fun add(line: String) {
        if (lines.size == limit) { lines.removeFirst(); dropped++ }
        lines.addLast(line.take(512).replace('\n',' ').replace('\r',' '))
        cached = null
    }
    fun clear() { lines.clear(); dropped = 0; cached = null }
    fun snapshot(): List<String> = cached ?: lines.toList().also { cached = it }
}
internal object DiagnosticExport {
    fun format(state: LabRunState, version: String, sdk: Int, category: AlarmCategory): String = buildString {
        appendLine("Better Baby Cam – Laborprotokoll, keine Gerätefreigabe")
        appendLine("App: $version; Android API: $sdk; Ausgabe beim Export: ${category.label}")
        appendLine("Modus: ${if(state.networkMode) "WSS" else "intern"}; aktiv: ${state.running}; Laufzeit: ${state.elapsedMs} ms")
        appendLine("Maximale Tick-Lücke: ${state.maxTickGapMs} ms; verworfene Einträge: ${state.droppedEvents}")
        appendLine("Zeit relativ zum Teststart; keine Medien, Adressen oder Schlüssel.")
        state.log.forEach { appendLine(it) }
    }
}
