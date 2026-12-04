package io.github.mmue90.betterbabycam.prototype.core.network

import io.github.mmue90.betterbabycam.prototype.core.protocol.*
import io.github.mmue90.betterbabycam.prototype.core.security.LabIdentity
import io.github.mmue90.betterbabycam.prototype.core.security.LabPeer
import io.github.mmue90.betterbabycam.prototype.core.security.TlsContextFactory
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.ByteBuffer
import java.security.GeneralSecurityException
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import javax.net.ssl.SSLException
import javax.net.ssl.SSLHandshakeException
import org.java_websocket.WebSocket
import org.java_websocket.WebSocketAdapter
import org.java_websocket.WebSocketImpl
import org.java_websocket.drafts.Draft_6455
import org.java_websocket.drafts.Draft
import org.java_websocket.enums.HandshakeState
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityException
import org.java_websocket.exceptions.InvalidDataException
import org.java_websocket.exceptions.InvalidHandshakeException
import org.java_websocket.handshake.ClientHandshake
import org.java_websocket.handshake.HandshakeImpl1Client
import org.java_websocket.handshake.Handshakedata
import org.java_websocket.handshake.ServerHandshake
import org.java_websocket.protocols.Protocol
import org.java_websocket.framing.Framedata
import org.java_websocket.enums.Opcode

// RFC-6455-Engine aus Java-WebSocket. TLS und Netzwerkpfad werden vorher separat geprüft.
// Engine-Zugriffe serialisiert, Socket-I/O auf eigenen Threads, kein I/O im Monitortick.
internal class WebSocketTransport(
    private val identity: LabIdentity,
    private val peer: LabPeer,
    private val address: InetAddress,
    private val routeFactory: () -> LocalRoute,
    private val clock: () -> Long,
) : CameraTransport {
    override val confirmsWrites = true
    private var current: Attempt? = null
    override fun open(generation: Long, now: Long) {
        close(1000)
        current = Attempt(generation,now).also { it.start() }
    }
    override fun poll(now: Long): List<TransportEvent> = current?.poll() ?: emptyList()
    override fun send(bytes: ByteArray, now: Long): Boolean = current?.send(bytes,now) ?: false
    override fun close(code: Int) { current?.stop(code); current = null }

    // Antwortstatus auswerten, bevor die Bibliothek ein ungültiges Upgrade verwirft.
    private class LabDraft(private val reject: (Int) -> Unit) :
        Draft_6455(emptyList(),listOf(Protocol("babycam.lab.v1")),MAX_MESSAGE_BYTES) {
        private var fragments = 0
        override fun copyInstance(): Draft = LabDraft(reject)
        override fun translateFrame(buffer: ByteBuffer): List<Framedata> {
            // Zusätzliche Fragmentanzahlgrenze, auch für leere Fortsetzungsframes.
            val frames = super.translateFrame(buffer)
            for (frame in frames) {
                if (frame.opcode == Opcode.TEXT || frame.opcode == Opcode.BINARY || frame.opcode == Opcode.CONTINUOUS) {
                    if (frame.opcode != Opcode.CONTINUOUS) fragments = 0
                    if (++fragments > 128) throw InvalidDataException(1008,"Zu viele Fragmente")
                    if (frame.isFin) fragments = 0
                }
            }
            return frames
        }
        override fun translateHandshake(buffer: ByteBuffer): Handshakedata {
            // Die Bibliothek verwirft nicht-101 bereits beim HTTP-Parsing. Nur die
            // begrenzte Statuszeile vorab klassifizieren; 101-Upgrade vollständig
            // durch die Bibliothek prüfen lassen. Keine Header/Antworttexte loggen.
            val probe = buffer.asReadOnlyBuffer()
            val line = StringBuilder()
            var complete = false
            while (probe.hasRemaining() && line.length <= 512) {
                val b = probe.get().toInt() and 255
                if (b == 10) { complete = true; break }
                line.append(b.toChar())
            }
            if (line.length > 512) {
                reject(0); throw InvalidHandshakeException("Ungültige Statuszeile")
            }
            if (complete) {
                val match = Regex("HTTP/1\\.1 ([0-9]{3})(?: [^\\r\\n]*)?\\r").matchEntire(line.toString())
                val status = match?.groupValues?.get(1)?.toIntOrNull() ?: 0
                if (status != 101) {
                    reject(status); throw InvalidHandshakeException("Upgrade abgelehnt")
                }
            }
            return super.translateHandshake(buffer)
        }
        override fun acceptHandshakeAsClient(request: ClientHandshake,response: ServerHandshake): HandshakeState {
            val status = response.httpStatus.toInt()
            if (status != 101 || response.getFieldValue("Sec-WebSocket-Protocol") != "babycam.lab.v1" ||
                response.getFieldValue("Sec-WebSocket-Extensions").isNotEmpty()) {
                reject(status); return HandshakeState.NOT_MATCHED
            }
            return super.acceptHandshakeAsClient(request,response)
        }
    }

    private data class Pending(val bytes: ByteArray, val at: Long, val seq: Long?)
    private inner class Attempt(private val generation: Long, private val began: Long) {
        private val dead = AtomicBoolean(false)
        private val terminal = AtomicReference<TransportEvent?>(null)
        private val incoming = ArrayBlockingQueue<TransportEvent>(32)
        private val outgoing = ArrayBlockingQueue<Pending>(8)
        private val sendLock = Any()
        private val engineLock = Any()
        @Volatile private var raw: Socket? = null
        @Volatile private var route: LocalRoute? = null
        @Volatile private var ready = false
        @Volatile private var everOpened = false
        @Volatile private var inFlight: Pending? = null
        @Volatile private var writeAt: Long? = null
        @Volatile private var closeCode: Int? = null
        @Volatile private var closeAt = 0L
        @Volatile private var wirePendingAt: Long? = null
        private var outgoingTokens = 16.0
        private var tokenAt = began

        private fun emit(event: TransportEvent) {
            if (!dead.get() && !incoming.offer(event)) terminate(TransportEvent.Closed(generation,1008))
        }
        private fun terminate(event: TransportEvent?) {
            if (dead.compareAndSet(false,true)) {
                terminal.set(event)
                incoming.clear(); outgoing.clear()
                runCatching { raw?.close() }
            }
        }
        fun stop(code: Int) {
            // Der Schreibthread versucht den Close-Frame nur bei freiem Sendepfad.
            if (ready && !dead.get() && outgoing.isEmpty() && inFlight == null && writeAt == null) {
                closeAt = clock(); closeCode = code
            } else terminate(null)
        }
        fun poll(): List<TransportEvent> {
            terminal.getAndSet(null)?.let { return listOf(it) }
            val result = mutableListOf<TransportEvent>()
            incoming.drainTo(result)
            terminal.getAndSet(null)?.let { return listOf(it) }
            return if (dead.get()) emptyList() else result
        }
        fun send(bytes: ByteArray, now: Long): Boolean = synchronized(sendLock) {
            if (dead.get() || !ready || closeCode != null || bytes.size !in 1..MAX_MESSAGE_BYTES) return false
            if (outgoing.size + (if (inFlight != null) 1 else 0) >= 8) return false
            outgoingTokens = (outgoingTokens + (now-tokenAt).coerceAtLeast(0)*0.008).coerceAtMost(16.0)
            tokenAt = now
            if (outgoingTokens < 1) return false
            outgoingTokens -= 1
            val body = MessageCodec.decode(bytes,LabRole.PARENT).body
            outgoing.offer(Pending(bytes.copyOf(),now,(body as? LabBody.Heartbeat)?.sequence))
        }
        fun start() {
            Thread({ readLoop() },"babycam-wss-read").apply { isDaemon = true; start() }
            Thread({ watch() },"babycam-wss-watch").apply { isDaemon = true; start() }
        }
        private fun watch() {
            var nextRouteCheck = began
            try {
                while (!dead.get()) {
                    val now = clock()
                    val closing = closeCode
                    if (closing != null && now-closeAt >= 500) { terminate(null); return }
                    val oldest = listOfNotNull(outgoing.peek()?.at,inFlight?.at,writeAt,wirePendingAt).minOrNull()
                    if (oldest != null && now-oldest >= 2000) {
                        terminate(TransportEvent.Closed(generation,1011)); return
                    }
                    if (!ready && closing == null && now-began >= 5000) { terminate(TransportEvent.Closed(generation)); return }
                    if (now >= nextRouteCheck) {
                        nextRouteCheck = now + 500
                        if (route?.stillValid() == false) { terminate(TransportEvent.Closed(generation,routeChanged = true)); return }
                    }
                    Thread.sleep(100)
                }
            } catch (_: Exception) { terminate(TransportEvent.Closed(generation)) }
        }
        private fun listener() = object : WebSocketAdapter() {
            override fun getLocalSocketAddress(conn: WebSocket) = raw?.localSocketAddress as? InetSocketAddress
            override fun getRemoteSocketAddress(conn: WebSocket) = raw?.remoteSocketAddress as? InetSocketAddress
            override fun onWebsocketHandshakeReceivedAsClient(conn: WebSocket, request: ClientHandshake, response: ServerHandshake) {
                if (response.httpStatus.toInt() != 101 ||
                    response.getFieldValue("Sec-WebSocket-Protocol") != "babycam.lab.v1" ||
                    response.getFieldValue("Sec-WebSocket-Extensions").isNotEmpty()) {
                    terminate(TransportEvent.AuthFailure(generation))
                    throw InvalidDataException(1002,"Labor-Upgrade abgelehnt")
                }
            }
            override fun onWebsocketOpen(conn: WebSocket,d: Handshakedata) {
                if (!dead.get()) { everOpened = true; ready = true; emit(TransportEvent.Open(generation)) }
            }
            override fun onWebsocketMessage(conn: WebSocket,message: String) {
                val bytes = message.toByteArray(Charsets.UTF_8)
                if (bytes.size > MAX_MESSAGE_BYTES) terminate(TransportEvent.Closed(generation,1009))
                else emit(TransportEvent.Frame(generation,bytes,clock()))
            }
            override fun onWebsocketMessage(conn: WebSocket,blob: ByteBuffer) {
                terminate(TransportEvent.Closed(generation,1002))
            }
            override fun onWebsocketClose(conn: WebSocket,code: Int,reason: String,remote: Boolean) {
                terminate(if (code == 1008 && !everOpened) TransportEvent.AuthFailure(generation)
                    else TransportEvent.Closed(generation,code))
            }
            override fun onWebsocketCloseInitiated(conn: WebSocket,code: Int,reason: String) = Unit
            override fun onWebsocketClosing(conn: WebSocket,code: Int,reason: String,remote: Boolean) {
                if (closeCode == null) {
                    // Close-Code soweit möglich zurückgeben; keine Anwendungsdaten mehr.
                    ready = false; outgoing.clear(); closeAt = clock(); closeCode = code
                }
            }
            override fun onWebsocketError(conn: WebSocket,ex: Exception) {
                // Bei InvalidDataException schließt die RFC-6455-Engine mit dem zugehörigen Code.
                if (ex !is InvalidDataException) terminate(TransportEvent.Closed(generation,1011))
            }
            override fun onWriteDemand(conn: WebSocket) {
                val n = (conn as WebSocketImpl).outQueue.size
                if (n > 8) terminate(TransportEvent.Closed(generation,1008))
                else if (wirePendingAt == null) wirePendingAt = clock()
            }
        }
        private fun readLoop() {
            try {
                val selected = routeFactory()
                route = selected
                val socket = selected.socket()
                raw = socket
                if (dead.get()) { socket.close(); return }
                socket.tcpNoDelay = true
                socket.connect(InetSocketAddress(address,peer.port),5000)
                val tls = TlsContextFactory.create(identity,peer.id).authenticate(socket)
                if (dead.get() || !selected.stillValid()) { tls.close(); terminate(TransportEvent.Closed(generation)); return }
                tls.soTimeout = 0
                val ws = WebSocketImpl(listener(),LabDraft { status ->
                    // 409/503 sind vorübergehende Serverzustände, 403 erfordert neue Zulassung.
                    terminate(if (status == 409 || status == 503) TransportEvent.Closed(generation)
                        else TransportEvent.AuthFailure(generation))
                })
                synchronized(engineLock) {
                    ws.startHandshake(HandshakeImpl1Client().apply {
                        resourceDescriptor = "/lab/v1"
                        put("Host","${peer.dnsName}:${peer.port}")
                    })
                }
                Thread({ writeLoop(ws,tls.getOutputStream()) },"babycam-wss-write").apply { isDaemon = true; start() }
                val input = tls.getInputStream()
                val buffer = ByteArray(4096)
                var handshakeBytes = 0
                while (!dead.get()) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (!ready) {
                        handshakeBytes += count
                        if (handshakeBytes > MAX_MESSAGE_BYTES) { terminate(TransportEvent.Closed(generation,1009)); return }
                    }
                    synchronized(engineLock) { if (!dead.get()) ws.decode(ByteBuffer.wrap(buffer,0,count)) }
                }
                terminate(TransportEvent.Closed(generation))
            } catch (_: SSLHandshakeException) { terminate(TransportEvent.AuthFailure(generation)) }
            catch (_: IdentityException) { terminate(TransportEvent.AuthFailure(generation)) }
            catch (_: GeneralSecurityException) { terminate(TransportEvent.AuthFailure(generation)) }
            catch (_: SSLException) { terminate(if (everOpened) TransportEvent.Closed(generation) else TransportEvent.AuthFailure(generation)) }
            catch (_: Exception) { terminate(TransportEvent.Closed(generation)) }
            finally { runCatching { raw?.close() } }
        }
        private fun writeLoop(ws: WebSocketImpl, output: java.io.OutputStream) {
            fun drain(target: ByteBuffer? = null, sequence: Long? = null) {
                while (!dead.get()) {
                    val frame = synchronized(engineLock) {
                        ws.outQueue.poll().also {
                            if (it != null) writeAt = clock()
                            if (ws.outQueue.isEmpty()) wirePendingAt = null
                        }
                    } ?: break
                    val bytes = ByteArray(frame.remaining())
                    frame.get(bytes)
                    val started = clock()
                    output.write(bytes); output.flush()
                    if (frame === target && sequence != null && !dead.get())
                        emit(TransportEvent.Sent(generation,sequence,started,clock()))
                    writeAt = null
                }
            }
            try {
                while (!dead.get()) {
                    drain()
                    val closing = closeCode
                    if (closing != null) {
                        synchronized(engineLock) { if (ws.isOpen) ws.close(closing,"") }
                        drain()
                        terminate(TransportEvent.Closed(generation,closing)); return
                    }
                    val p = synchronized(sendLock) { outgoing.poll()?.also { inFlight = it } }
                    if (p == null) { Thread.sleep(10); continue }
                    val started = clock()
                    if (started-p.at >= 2000) { terminate(TransportEvent.Closed(generation,1011)); return }
                    val target = synchronized(engineLock) {
                        if (dead.get() || !ws.isOpen) throw java.io.IOException()
                        val size = ws.outQueue.size
                        ws.send(p.bytes.toString(Charsets.UTF_8))
                        check(ws.outQueue.size == size+1)
                        ws.outQueue.last()
                    }
                    drain(target,p.seq)
                    synchronized(sendLock) { inFlight = null }
                }
            } catch (_: Exception) { terminate(TransportEvent.Closed(generation,1011)) }
        }
    }
}
