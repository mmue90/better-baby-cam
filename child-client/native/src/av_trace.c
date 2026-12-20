// SPDX-License-Identifier: GPL-3.0-or-later
#include "av_trace.h"
#include <gst/gst.h>
#include <string.h>

// Ein Laborprozess pro Verbindung. Nur Messpunkte, niemals Pakete exportieren.
static gint enabled;
static GMutex lock;
static int64_t rows[512][5];
static unsigned used;
static uint64_t last[8], ntp_base;
static struct {
    gboolean known;
    guint32 id, base;
    guint8 cname[255], len;
} tracks[2], outgoing[2];
static guint64 counters[13], session_counts[12];
static struct { guint64 peak, peak_at, count; } gaps[2][80];
static guint64 gap_start, prior[2];

int bc_av_gap(unsigned k, unsigned index, uint64_t *out) {
    if (k > 1 || index >= 80) return 0;
    g_mutex_lock(&lock);
    out[0] = gaps[k][index].count;
    out[1] = gaps[k][index].peak;
    out[2] = gaps[k][index].peak_at;
    out[3] = gap_start;
    g_mutex_unlock(&lock);
    return 1;
}

void bc_av_session_counts(uint64_t *out) {
    g_mutex_lock(&lock);
    memcpy(out, session_counts, sizeof session_counts);
    g_mutex_unlock(&lock);
}
// Reihenfolge wie in av_trace.py. Keine Rohkennungen exportieren.
enum { BUFFERS, LISTS, PACKETS, INVALID, SR, UNKNOWN_SR, SDES, UNKNOWN_NAME,
       VIDEO_SR, AUDIO_SR, VIDEO_RTP, AUDIO_RTP, REWRITES };

void bc_av_counts(uint64_t *out) {
    g_mutex_lock(&lock);
    memcpy(out, counters, sizeof counters);
    g_mutex_unlock(&lock);
}

void bc_av_enable(void) {
    g_mutex_lock(&lock);
    used=0; ntp_base=0; gap_start=0;
    memset(last,0,sizeof last);
    memset(tracks,0,sizeof tracks);
    memset(outgoing,0,sizeof outgoing);
    memset(counters,0,sizeof counters);
    memset(session_counts,0,sizeof session_counts);
    memset(gaps,0,sizeof gaps);
    memset(prior,0,sizeof prior);
    g_atomic_int_set(&enabled, 1);
    g_mutex_unlock(&lock);
}
void bc_av_disable(void) { g_atomic_int_set(&enabled, 0); }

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

static void outgoing_rtp(GstBuffer *buffer) {
    guint8 h[12];
    if (gst_buffer_extract(buffer, 0, h, sizeof h) != sizeof h || h[0] >> 6 != 2) return;
    unsigned k = (h[1] & 127) - 96u;
    if (k > 1) return;
    guint32 id = GST_READ_UINT32_BE(h + 8), ticks = GST_READ_UINT32_BE(h + 4);
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    counters[VIDEO_RTP + k]++;
    if (!gap_start) gap_start = now;
    guint64 bin = (now - gap_start) / GST_SECOND;
    if (bin < 80) {
        gaps[k][bin].count++;
        if (prior[k] && now > prior[k] && now - prior[k] > gaps[k][bin].peak) {
            gaps[k][bin].peak = now - prior[k];
            gaps[k][bin].peak_at = now;
        }
    }
    prior[k] = now;
    gboolean reset = !outgoing[k].known || outgoing[k].id != id;
    if (reset) {
        outgoing[k].known = TRUE;
        outgoing[k].id = id;
        outgoing[k].base = ticks;
        tracks[k].len = 0;
        last[k+3] = 0;
        if (tracks[k].known && tracks[k].id != id) counters[REWRITES]++;
    }
    if (reset || now >= last[k+6] + GST_SECOND)
        record(k+6, now, GST_BUFFER_PTS(buffer), (int32_t)(ticks - outgoing[k].base), reset);
    g_mutex_unlock(&lock);
}

static int track(guint32 id) {
    int found = -1;
    for (int k = 0; k < 2; k++) {
        if (outgoing[k].known ? outgoing[k].id == id :
            (tracks[k].known && tracks[k].id == id)) {
            if (found >= 0) return -1;
            found = k;
        }
    }
    return found;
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
        if (name && k < 0) counters[UNKNOWN_NAME]++;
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
    counters[SR]++;
    if (k < 0) { counters[UNKNOWN_SR]++; return; }
    counters[VIDEO_SR + k]++;
    if (!ntp || (last[k+3] && now < last[k+3] + GST_SECOND)) return;
    if (!ntp_base) ntp_base = ntp;
    // NTP 32.32 relativ zum ersten SR beider Spuren, RTP modulo 2^32.
    int64_t delta = (int64_t)(ntp - ntp_base);
    record(k+3, now, (int64_t)(delta * (1e9 / 4294967296.0)),
           (int32_t)(ticks - (outgoing[k].known ? outgoing[k].base : tracks[k].base)),
           outgoing[k].known);
}

static void inspect(GstBuffer *buffer, gboolean rtp) {
    if (rtp) { outgoing_rtp(buffer); return; }
    GstMapInfo map;
    if (!gst_buffer_map(buffer, &map, GST_MAP_READ)) {
        g_mutex_lock(&lock);
        counters[INVALID]++;
        g_mutex_unlock(&lock);
        return;
    }
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    // Nur ausgehende RTCP-v2-Pakete vor SRTP. Längen in 32-Bit-Worten minus eins.
    counters[BUFFERS]++;
    gsize pos = 0;
    while (map.size - pos >= 4) {
        const guint8 *p = map.data + pos;
        gsize size = 4 * (1u + GST_READ_UINT16_BE(p + 2));
        if ((p[0] >> 6) != 2 || size > map.size - pos) break;
        pos += size;
        if (p[0] & 32) {
            guint8 padding = p[size-1];
            if (!padding || padding > size - 4 || pos != map.size) { counters[INVALID]++; break; }
            size -= padding;
        }
        unsigned count = p[0] & 31;
        counters[PACKETS]++;
        if (p[1] == 202) { counters[SDES]++; sdes(p, size, count); }
        if (p[1] == 200 && size < 28 + 24 * count) counters[INVALID]++;
        if (p[1] == 200 && size >= 28 + 24 * count) sender_report(p, now);
    }
    if (pos != map.size || !pos) counters[INVALID]++;
    g_mutex_unlock(&lock);
    gst_buffer_unmap(buffer, &map);
}

// RTPSession meldet den Sendeversuch vor einer möglichen Unterdrückung.
// FALSE lässt die Entscheidung beim RTP-Stack. Empfang nur zählen.
static void session_packet(GstBuffer *buffer, gboolean incoming) {
    GstMapInfo map;
    if (!gst_buffer_map(buffer, &map, GST_MAP_READ)) return;
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    session_counts[incoming ? 1 : 0]++;
    for (gsize pos = 0; map.size - pos >= 4;) {
        const guint8 *p = map.data + pos;
        gsize n = 4 * (1u + GST_READ_UINT16_BE(p + 2));
        if ((p[0] >> 6) != 2 || n > map.size - pos) { session_counts[9]++; break; }
        pos += n;
        if (p[0] & 32) {
            guint8 pad = p[n-1];
            if (pos != map.size || !pad || pad > n-4) { session_counts[9]++; break; }
            n -= pad;
        }
        unsigned count = p[0] & 31;
        if (incoming) {
            if (p[1] == 201 && n >= 8 + 24*count) session_counts[2]++;
            if (p[1] == 205 || p[1] == 206) session_counts[3]++;
            if (p[1] == 200 && n >= 28 + 24*count) session_counts[10]++;
        } else if (p[1] == 200 && n >= 28 + 24*count) {
            int k = track(GST_READ_UINT32_BE(p+4));
            session_counts[k < 0 ? 6 : 4+k]++;
            guint64 ntp = GST_READ_UINT64_BE(p+8);
            if (k >= 0 && ntp) {
                if (!ntp_base) ntp_base = ntp;
                guint32 base = outgoing[k].known ? outgoing[k].base : tracks[k].base;
                record(8+k, now, (int64_t)((int64_t)(ntp-ntp_base)*(1e9/4294967296.0)),
                       (int32_t)(GST_READ_UINT32_BE(p+16)-base), outgoing[k].known);
            }
        } else if (p[1] == 202) {
            session_counts[7]++;
            guint64 before = counters[UNKNOWN_NAME];
            sdes(p, n, count);
            session_counts[11] += counters[UNKNOWN_NAME] - before;
            counters[UNKNOWN_NAME] = before;
        }
    }
    g_mutex_unlock(&lock);
    gst_buffer_unmap(buffer, &map);
}

static gboolean sending(GObject *obj, GstBuffer *buf, gboolean early, gpointer data) {
    (void)obj; (void)early; (void)data;
    session_packet(buf, FALSE);
    return FALSE;
}

static void receiving(GObject *obj, GstBuffer *buf, gpointer data) {
    (void)obj; (void)data;
    session_packet(buf, TRUE);
}

int bc_av_session(void *bin, unsigned index) {
    GObject *obj = NULL;
    if (!bin || !g_signal_lookup("get-internal-session", G_OBJECT_TYPE(bin))) return 0;
    g_signal_emit_by_name(bin, "get-internal-session", index, &obj);
    if (!obj) return 0;
    g_mutex_lock(&lock);
    session_counts[8]++;
    g_mutex_unlock(&lock);
    int mask = 0;
    if (g_signal_lookup("on-sending-rtcp", G_OBJECT_TYPE(obj))) {
        g_signal_connect(obj, "on-sending-rtcp", G_CALLBACK(sending), NULL);
        mask |= 1;
    }
    if (g_signal_lookup("on-receiving-rtcp", G_OBJECT_TYPE(obj))) {
        g_signal_connect(obj, "on-receiving-rtcp", G_CALLBACK(receiving), NULL);
        mask |= 2;
    }
    // Signale leben mit der Sitzung im einmaligen Laborprozess.
    g_object_unref(obj);
    return mask;
}

static GstPadProbeReturn observe(GstPad *pad, GstPadProbeInfo *info, gpointer data) {
    (void)pad;
    gboolean rtp = data != NULL;
    if (GST_PAD_PROBE_INFO_TYPE(info) & GST_PAD_PROBE_TYPE_BUFFER_LIST) {
        GstBufferList *list = GST_PAD_PROBE_INFO_BUFFER_LIST(info);
        if (!rtp) {
            g_mutex_lock(&lock);
            counters[LISTS]++;
            g_mutex_unlock(&lock);
        }
        for (guint i = 0; i < gst_buffer_list_length(list); i++)
            inspect(gst_buffer_list_get(list, i), rtp);
    } else {
        inspect(GST_PAD_PROBE_INFO_BUFFER(info), rtp);
    }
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
    return gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_BUFFER | GST_PAD_PROBE_TYPE_BUFFER_LIST,
                             observe, g_str_has_prefix(GST_PAD_NAME((GstPad *)pad), "send_rtp_src_")
                                      ? pad : NULL, NULL);
}

void bc_av_opus(uint64_t capture, uint64_t received, uint64_t pts) {
    if (!g_atomic_int_get(&enabled)) return;
    uint64_t now = gst_util_get_timestamp();
    g_mutex_lock(&lock);
    if (now >= last[5] + GST_SECOND || !last[5])
        record(5, now, capture, pts, now - received);
    g_mutex_unlock(&lock);
}
