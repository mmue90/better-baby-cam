"""Native D10c-Vorlaufregression mit künstlichen Quellen, ohne Medienempfänger."""

from babycam.media.real_media_profile import sender_pipeline
from babycam.media.real_media_sources import prime_rtp, probe_audio_prime
from babycam.media.real_rtp_gate import RealRtpGate, install_rtp_gate, prime_diagnostics
from babycam.media.webrtc_lab import Peer


def synthetic_idr(gst):
    pipeline = gst.parse_launch(
        "videotestsrc num-buffers=1 pattern=black ! "
        "video/x-raw,format=I420,width=320,height=240,framerate=25/1 ! "
        "openh264enc gop-size=1 ! h264parse ! "
        "video/x-h264,stream-format=byte-stream,alignment=au ! "
        "appsink name=encoded sync=false"
    )
    try:
        assert pipeline.set_state(gst.State.PLAYING) != gst.StateChangeReturn.FAILURE
        sample = pipeline.get_by_name("encoded").emit("try-pull-sample", 5 * gst.SECOND)
        assert sample is not None
        buffer = sample.get_buffer()
        return buffer.extract_dup(0, buffer.get_size())
    finally:
        assert pipeline.set_state(gst.State.NULL) != gst.StateChangeReturn.FAILURE


def main():
    # Profilargument prüft nur das Laborprofil; Caps stammen vom echten Payloader.
    # Das kleine künstliche CI-Bild ist kein Test des Pi-SPS-Level-4.0.
    peer = Peer(True, sender_pipeline=sender_pipeline("42c028"))
    gate = RealRtpGate()
    probes = []
    try:
        install_rtp_gate(peer, gate, probes)
        video = synthetic_idr(peer.gst)
        audio = probe_audio_prime()
        peer.start()
        prime_rtp(peer, gate, video, audio)
        peer.wait(
            lambda: all(
                peer.peer.get_static_pad(f"sink_{i}").get_current_caps() is not None
                for i in range(2)
            ),
            8,
            "CI_RTP_CAPS_MISSING",
        )
        report = prime_diagnostics(peer, gate)
        assert report["prime_complete"] == {"video": True, "audio": True}, report
        assert report["admitted_buffer_events"] == {"video": 0, "audio": 0}, report
        assert not gate.is_set()
        assert all(path["rtp_src_caps"] and path["webrtc_sink_caps"]
                   for path in report["paths"].values()), report
        print("D10c native RTP prime: Vorlauf verworfen, beide RTP-Caps vorhanden", flush=True)
    finally:
        gate.clear()
        peer.close()
        for pad, probe_id in probes:
            pad.remove_probe(probe_id)


if __name__ == "__main__":
    main()
