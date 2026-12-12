"""Native ICE-Ownership-Regression; keine Gegenstelle oder Netzwerkübertragung."""

import gc

from babycam.media.webrtc_lab import load_gst, normalize_default_ice_reference


def main():
    gst, _, _, _ = load_gst(True)
    for index in range(3):
        webrtc = gst.ElementFactory.make("webrtcbin", f"ownership-{index}")
        assert webrtc is not None
        corrected = normalize_default_ice_reference(gst, webrtc)
        # Bereits normalisierte Referenz darf nicht erneut erhöht werden.
        assert normalize_default_ice_reference(gst, webrtc) is False
        ice = webrtc.get_property("ice-agent")
        assert ice is not None and not ice.is_floating()
        ice.set_property("ice-tcp", False)
        weak = ice.weak_ref()
        del ice
        gc.collect()
        # Der ICE-Agent muss nach Freigabe des Python-Wrappers weiterhin
        # unter dem lebenden webrtcbin verfügbar bleiben.
        ice = weak()
        assert ice is not None and ice.get_property("ice-tcp") is False
        del ice
        assert webrtc.set_state(gst.State.NULL) != gst.StateChangeReturn.FAILURE
        del webrtc
        gc.collect()
        # Keine zusätzliche permanente Referenz als Workaround hinterlassen.
        assert weak() is None, "ICE-Agent nach webrtcbin-Freigabe noch lebend"
        print(f"ICE-Ownership Lauf {index + 1}: floating korrigiert={corrected}, freigegeben",
              flush=True)


if __name__ == "__main__":
    main()
