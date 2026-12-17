// SPDX-License-Identifier: GPL-3.0-or-later
#include "av_trace.h"
#include <gst/gst.h>
#include <string.h>

// Ein Laborprozess pro Verbindung. Nur Messpunkte, niemals Pakete exportieren.
static gint enabled;
static GMutex lock;
static int64_t rows[512][5];
static unsigned used;
static uint64_t last[6], ntp_base;
static struct {
    gboolean known;
    guint32 id, base;
    guint8 cname[255], len;
} tracks[2];

void bc_av_enable(void) { g_atomic_int_set(&enabled, 1); }

static void record(unsigned type, uint64_t now, int64_t a, int64_t b, int64_t c) {
    if (used >= G_N_ELEMENTS(rows)) return;
    int64_t row[] = {type, now, a, b, c};
    memcpy(rows[used++], row, sizeof row);
    last[type] = now;
}

int bc_av_copy(unsigned index, int64_t *out) {
    g_mutex_lock(&lock);
    int ok = index < used;
    if (ok) memcpy(out, rows[index], sizeof rows[index]);
    g_mutex_unlock(&lock);
    return ok;
}

void bc_av_pcm(uint64_t capture, uint64_t received, uint64_t avail) {
    if (!g_atomic_int_get(&enabled)) return;
    g_mutex_lock(&lock);
    if (received >= last[2] + GST_SECOND || !last[2])
        record(2, received, capture, avail, received - capture);
    g_mutex_unlock(&lock);
}

void bc_av_rtp(unsigned k, uint64_t pts, uint32_t id, uint32_t ticks) {
    if (!g_atomic_int_get(&enabled) || k > 1) return;
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    gboolean changed = !tracks[k].known || tracks[k].id != id;
    if (changed) {
        tracks[k].known = TRUE;
        tracks[k].id = id;
        tracks[k].base = ticks;
        tracks[k].len = 0;
    }
    if (changed || now >= last[k] + GST_SECOND)
        record(k, now, pts, (int32_t)(ticks - tracks[k].base), changed);
    g_mutex_unlock(&lock);
}

static int track(guint32 id) {
    for (int k = 0; k < 2; k++)
        if (tracks[k].known && tracks[k].id == id) return k;
    return -1;
}

// SDES-Chunks sind einzeln auf 32 Bit aufgefüllt. Unabhängig vom
// versionsabhängigen Iterator nur vollständige, lokale CNAME-Einträge übernehmen.
static void sdes(const guint8 *p, gsize size, unsigned count) {
    gsize pos = 4;
    for (unsigned i = 0; i < count && size - pos >= 4; i++) {
        int k = track(GST_READ_UINT32_BE(p + pos));
        pos += 4;
        const guint8 *name = NULL;
        guint8 len = 0;
        while (pos < size && p[pos]) {
            if (size - pos < 2) return;
            guint8 type = p[pos++], n = p[pos++];
            if (n > size - pos) return;
            if (type == 1 && n) {
                name = p + pos;
                len = n;
            }
            pos += n;
        }
        if (pos == size) return;
        pos = (pos + 4) & ~(gsize)3;
        if (pos > size) return;
        if (k >= 0 && name) {
            memcpy(tracks[k].cname, name, len);
            tracks[k].len = len;
        }
    }
}

static void sender_report(const guint8 *p, uint64_t now) {
    int k = track(GST_READ_UINT32_BE(p + 4));
    uint64_t ntp = GST_READ_UINT64_BE(p + 8);
    guint32 ticks = GST_READ_UINT32_BE(p + 16);
    if (k < 0 || !ntp || (last[k+3] && now < last[k+3] + GST_SECOND)) return;
    if (!ntp_base) ntp_base = ntp;
    // NTP 32.32 relativ zum ersten SR beider Spuren, RTP modulo 2^32.
    int64_t delta = (int64_t)(ntp - ntp_base);
    record(k+3, now, (int64_t)(delta * (1e9 / 4294967296.0)),
           (int32_t)(ticks - tracks[k].base), 0);
}

static GstPadProbeReturn observe(GstPad *pad, GstPadProbeInfo *info, gpointer data) {
    (void)pad;
    (void)data;
    GstBuffer *buffer = GST_PAD_PROBE_INFO_BUFFER(info);
    GstMapInfo map;
    if (!gst_buffer_map(buffer, &map, GST_MAP_READ)) return GST_PAD_PROBE_OK;
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    // Nur ausgehende RTCP-v2-Pakete vor SRTP. Längen in 32-Bit-Worten minus eins.
    for (gsize pos = 0; map.size - pos >= 4;) {
        const guint8 *p = map.data + pos;
        gsize size = 4 * (1u + GST_READ_UINT16_BE(p + 2));
        if ((p[0] >> 6) != 2 || size > map.size - pos) break;
        pos += size;
        if (p[0] & 32) {
            guint8 padding = p[size-1];
            if (!padding || padding > size - 4) break;
            size -= padding;
        }
        unsigned count = p[0] & 31;
        if (p[1] == 202) sdes(p, size, count);
        if (p[1] == 200 && size >= 28 + 24 * count) sender_report(p, now);
    }
    g_mutex_unlock(&lock);
    gst_buffer_unmap(buffer, &map);
    return GST_PAD_PROBE_OK;
}

int bc_av_cname(void) {
    g_mutex_lock(&lock);
    int result = !tracks[0].len || !tracks[1].len ? -1 :
        (tracks[0].len == tracks[1].len &&
         memcmp(tracks[0].cname, tracks[1].cname, tracks[0].len) == 0);
    g_mutex_unlock(&lock);
    return result;
}

uint64_t bc_av_watch(void *pad) {
    return gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_BUFFER, observe, NULL, NULL);
}

void bc_av_opus(uint64_t capture, uint64_t received, uint64_t pts) {
    if (!g_atomic_int_get(&enabled)) return;
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    if (now >= last[5] + GST_SECOND || !last[5])
        record(5, now, capture, pts, now - received);
    g_mutex_unlock(&lock);
}
