package io.github.mmue90.betterbabycam.prototype.core.media

// libwebrtc AdapterType-Bits. UNKNOWN ist 0 und daher nicht über diese Maske filterbar.
// ANY bezeichnet den Fallback bei fehlender Enumeration auf die OS-Standardroute.
internal const val ICE_ADAPTER_WIFI = 1 shl 1
internal const val ICE_ADAPTER_ANY = 1 shl 5

internal fun mediaIceIgnoreMask(allowDefaultRoute: Boolean): Int {
    val allowed = ICE_ADAPTER_WIFI or (if(allowDefaultRoute) ICE_ADAPTER_ANY else 0)
    return Int.MAX_VALUE and allowed.inv()
}
