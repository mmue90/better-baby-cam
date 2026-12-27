package io.github.mmue90.betterbabycam.prototype.core.protocol

import org.junit.Assert.*
import org.junit.Test

class MessageCodecTest {
    private val parent = "11111111-1111-4111-8111-111111111111"
    private val camera = "22222222-2222-4222-8222-222222222222"
    private val boot = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    private val session = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    private val request = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
    private val health = Health(true,true,true,true,20,10)
    private val nonce = "01".repeat(32)
    private val hb = LabMessage(Envelope(camera,boot,session),LabBody.Heartbeat(1,2000,"monitoring",health))
    private fun text(m: LabMessage = hb, role: LabRole = LabRole.SIMULATOR) =
        MessageCodec.encode(m,role).toString(Charsets.UTF_8)
    private fun reject(raw: String, role: LabRole = LabRole.SIMULATOR, code: Int = 1002) {
        try { MessageCodec.decode(raw.toByteArray(),role); fail("Nachricht angenommen") }
        catch (e: ProtocolException) { assertEquals(code,e.closeCode) }
    }
    @Test fun childRequiresRealStatusAndMatchingHealth() {
        val simulated = text(LabMessage(Envelope(camera,boot,session),
            LabBody.Status(null,health,Battery(null,false,null,null),LabEvent(false,false))))
        val real = simulated.replace("\"simulated\":true","\"simulated\":false,\"supervision\":\"MONITORING\"")
        fun child(raw: String) = MessageCodec.decode(raw.toByteArray(),LabRole.SIMULATOR,true)
        val withBattery = real.replace("\"percent\":null","\"percent\":62")
            .replace("\"measurement_valid\":false","\"measurement_valid\":true")
        assertEquals(Battery(62,true,null,null),(child(withBattery).body as LabBody.Status).battery)
        reject(real)
        val both = child(real.replace("\"motion\":false","\"motion\":true")
            .replace("\"sound\":false","\"sound\":true")).body as LabBody.Status
        assertEquals("Bewegung und Geräusch", both.event.windowLabel(true))
        assertEquals("nicht bestätigt", both.event.windowLabel(false))
        assertEquals("kein Ereignis", LabEvent(false,false).windowLabel(true))
        assertEquals("MONITORING",(child(real).body as LabBody.Status).supervision)
        for (invalid in listOf(simulated,real.replace("MONITORING","IPC_LOST"))) {
            try { child(invalid); fail("Fremder oder inkonsistenter Status") }
            catch (_: ProtocolException) { }
        }
    }
    @Test fun allMessageTypesRoundTrip() {
        val p = Envelope(parent,boot,session)
        val c = Envelope(camera,boot,session)
        val cases = listOf(
            LabRole.PARENT to LabMessage(p.copy(sessionId=null),LabBody.HelloRequest(camera,nonce)),
            LabRole.SIMULATOR to LabMessage(c,LabBody.HelloResponse(parent,nonce)),
            LabRole.PARENT to LabMessage(p,LabBody.Heartbeat(1,2000,"monitoring",null)),
            LabRole.SIMULATOR to hb,
            LabRole.PARENT to LabMessage(p,LabBody.Ack(1)),
            LabRole.SIMULATOR to LabMessage(c,LabBody.Ack(1)),
            LabRole.PARENT to LabMessage(p,LabBody.GetStatus(request)),
            LabRole.SIMULATOR to LabMessage(c,LabBody.Status(null,health,Battery(null,false,null,null),LabEvent(false,false))),
            LabRole.SIMULATOR to LabMessage(c,LabBody.Status(request,health,Battery(76,true,true,true),LabEvent(true,false))),
            LabRole.SIMULATOR to LabMessage(c,LabBody.Error("busy",null)),
        )
        for ((role,m) in cases) assertEquals(m,MessageCodec.decode(MessageCodec.encode(m,role),role))
    }
    @Test fun rejectsDuplicateRootAndNestedKeys() {
        reject(text().replace("\"version\":1","\"version\":1,\"version\":1"))
        reject(text().replace("\"camera\":true","\"camera\":true,\"camera\":true"))
        reject(text().replace("\"camera\":true","\"camera\":true,\"\\u0063amera\":true"))
    }
    @Test fun rejectsUnknownMissingAndWrongRoleFields() {
        reject(text().replace("\"version\":1","\"version\":1,\"extra\":null"))
        reject(text().replace("\"camera\":true,",""))
        reject(text(),LabRole.PARENT)
    }
    @Test fun rejectsCoercionsAndOutOfRangeIntegers() {
        for (v in listOf("true","\"1\"","1.0","1e0","-1","0","9007199254740992","NaN","Infinity"))
            reject(text().replace("\"sequence\":1","\"sequence\":$v"))
        reject(text().replace("\"version\":1","\"version\":2"))
    }
    @Test fun rejectsIdentityAndHealthMismatch() {
        reject(text().replace(camera,camera.replace("4222","1222")))
        reject(text().replace("\"camera\":true","\"camera\":false"))
        reject(text().replace("\"last_frame_age_ms\":20","\"last_frame_age_ms\":2001"))
    }
    @Test fun rejectsInvalidStatusCombinations() {
        val m = LabMessage(Envelope(camera,boot,session),
            LabBody.Status(null,health,Battery(76,true,true,true),LabEvent(false,false)))
        val s = text(m)
        reject(s.replace("\"percent\":76","\"percent\":101"))
        reject(s.replace("\"measurement_valid\":true","\"measurement_valid\":false"))
        reject(s.replace("\"external_power\":true","\"external_power\":false"))
        reject(s.replace("\"simulated\":true","\"simulated\":false"))
        reject(s.replace("\"request_id\":null,",""))
    }
    @Test fun rejectsMalformedSizeAndDepth() {
        reject(text()+" {}")
        reject("["+text()+"]")
        reject(text().replace("\"sequence\":1","\"sequence\":1 /* Kommentar */"))
        reject(" ".repeat(MAX_MESSAGE_BYTES+1),code=1009)
        reject("{\"a\":".repeat(7)+"null"+"}".repeat(7))
        try { MessageCodec.decode(byteArrayOf(0xc3.toByte(),0x28),LabRole.SIMULATOR); fail() }
        catch (e: ProtocolException) { assertEquals(1007,e.closeCode) }
    }
    @Test fun exactByteLimitAndSafeIntegerAccepted() {
        val s = text().replace("\"sequence\":1","\"sequence\":9007199254740991")
        val padded = s + " ".repeat(MAX_MESSAGE_BYTES-s.toByteArray().size)
        val m = MessageCodec.decode(padded.toByteArray(),LabRole.SIMULATOR)
        assertEquals(MAX_INTEGER,(m.body as LabBody.Heartbeat).sequence)
    }
}
