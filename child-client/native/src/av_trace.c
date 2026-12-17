// SPDX-License-Identifier: GPL-3.0-or-later
#include "av_trace.h"
#include <gst/rtp/gstrtcpbuffer.h>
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

static void sdes(GstRTCPPacket *p) {
    if (!gst_rtcp_packet_sdes_first_item(p)) return;
    do {
        int k = track(gst_rtcp_packet_sdes_get_ssrc(p));
        if (k < 0 || !gst_rtcp_packet_sdes_first_entry(p)) continue;
        do {
            GstRTCPSDESType type;
            guint8 len, *value;
            if (gst_rtcp_packet_sdes_get_entry(p, &type, &len, &value) &&
                    type == GST_RTCP_SDES_CNAME && len) {
                memcpy(tracks[k].cname, value, len);
                tracks[k].len = len;
            }
        } while (gst_rtcp_packet_sdes_next_entry(p));
    } while (gst_rtcp_packet_sdes_next_item(p));
}

static GstPadProbeReturn observe(GstPad *pad, GstPadProbeInfo *info, gpointer data) {
    (void)pad;
    (void)data;
    GstRTCPBuffer buffer = GST_RTCP_BUFFER_INIT;
    GstRTCPPacket packet;
    if (!gst_rtcp_buffer_map(GST_PAD_PROBE_INFO_BUFFER(info), GST_MAP_READ, &buffer))
        return GST_PAD_PROBE_OK;
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    if (gst_rtcp_buffer_get_first_packet(&buffer, &packet)) do {
        if (gst_rtcp_packet_get_type(&packet) == GST_RTCP_TYPE_SDES) sdes(&packet);
        if (gst_rtcp_packet_get_type(&packet) != GST_RTCP_TYPE_SR) continue;
        guint32 id, ticks, packets, bytes;
        guint64 ntp;
        gst_rtcp_packet_sr_get_sender_info(&packet, &id, &ntp, &ticks, &packets, &bytes);
        int k = track(id);
        if (k < 0 || !ntp || (last[k+3] && now < last[k+3] + GST_SECOND)) continue;
        if (!ntp_base) ntp_base = ntp;
        // NTP 32.32 relativ zum ersten SR beider Spuren, RTP modulo 2^32.
        int64_t delta = (int64_t)(ntp - ntp_base);
        record(k+3, now, (int64_t)(delta * (1e9 / 4294967296.0)),
               (int32_t)(ticks - tracks[k].base), 0);
    } while (gst_rtcp_packet_move_to_next(&packet));
    g_mutex_unlock(&lock);
    gst_rtcp_buffer_unmap(&buffer);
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
