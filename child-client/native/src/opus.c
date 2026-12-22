// SPDX-License-Identifier: GPL-3.0-or-later
#include "av_trace.h"
#include "babycam_audio.h"
#include "babycam_rtp_gate.h"
#include <gst/app/gstappsrc.h>
#include <gst/app/gstappsink.h>

// Feste Fehlercodes. Keine Debugtexte oder Nutzdaten über die Sprachgrenze.
static int check_bus(GstBus *bus) {
    for (int i = 0; i < 64; i++) {
        GstMessage *msg = gst_bus_pop(bus);
        if (!msg) break;
        GstMessageType type = GST_MESSAGE_TYPE(msg);
        gst_message_unref(msg);
        if (type == GST_MESSAGE_ERROR) return -2;
        if (type == GST_MESSAGE_EOS) return -3;
    }
    return 0;
}

static int submit(GstAppSrc *src, const void *data, size_t size, uint64_t pts, gboolean live) {
    GstBuffer *buffer = gst_buffer_new_allocate(NULL, size, NULL);
    if (!buffer) return -4;
    if (gst_buffer_fill(buffer, 0, data, size) != size) {
        gst_buffer_unref(buffer);
        return -4;
    }
    GST_BUFFER_PTS(buffer) = pts;
    if (live) GST_BUFFER_DTS(buffer) = pts;
    GST_BUFFER_DURATION(buffer) = BC_FRAME_NS;
    if (live && bc_stat(1, 6)) {
        gst_buffer_unref(buffer);
        return 0;
    }
    // gst_app_src_push_buffer übernimmt die Referenz auch bei einem Fehler.
    return gst_app_src_push_buffer(src, buffer) == GST_FLOW_OK ? 1 : -5;
}

int bc_opus_push(void *src, void *bus, const BcPcm *pcm, uint64_t origin, uint64_t *level) {
    if (!GST_IS_APP_SRC(src) || !GST_IS_BUS(bus) || !pcm || !level ||
        pcm->index % BC_FRAMES || pcm->index / BC_FRAMES > INT64_MAX / BC_FRAME_NS)
        return -1;
    int error = check_bus(bus);
    if (error) return error;
    *level = gst_app_src_get_current_level_buffers(src);
    // Nur einen kurzen Scheduler-Versatz ausgleichen, niemals unbegrenzt warten.
    if (*level >= 2) {
        gint64 end=g_get_monotonic_time()+20000;
        do {
            g_usleep(250);
            *level=gst_app_src_get_current_level_buffers(src);
        } while (*level>=2 && g_get_monotonic_time()<end);
        if (*level>=2) return -6;
    }
    uint64_t pts = pcm->index / BC_FRAMES * BC_FRAME_NS;
    if (pts < origin) return -1;
    bc_av_opus(pcm->capture, pcm->received, pts - origin);
    return submit(src, pcm->mono, sizeof(pcm->mono), pts - origin, FALSE);
}

int bc_opus_pull(void *sink, void *bus, BcPacket *packet, uint64_t timeout_ns) {
    if (!GST_IS_APP_SINK(sink) || !GST_IS_BUS(bus) || !packet || timeout_ns > GST_SECOND)
        return -1;
    int error = check_bus(bus);
    if (error) return error;
    GstSample *sample = gst_app_sink_try_pull_sample(sink, timeout_ns);
    if (!sample) return gst_app_sink_is_eos(sink) ? -3 : 0;
    GstCaps *caps = gst_sample_get_caps(sample);
    GstBuffer *buffer = gst_sample_get_buffer(sample);
    int channels = 0;
    int rc = -7;
    if (!caps || !gst_caps_is_fixed(caps)) goto done;
    const GstStructure *format = gst_caps_get_structure(caps, 0);
    if (!gst_structure_has_name(format, "audio/x-opus") ||
        !gst_structure_get_int(format, "channels", &channels) || channels != 1) goto done;
    rc = -8;
    if (!buffer) goto done;
    packet->pts = GST_BUFFER_PTS(buffer);
    packet->duration = GST_BUFFER_DURATION(buffer);
    packet->size = gst_buffer_get_size(buffer);
    if (packet->pts > INT64_MAX || !packet->duration || packet->duration > BC_FRAME_NS ||
        !packet->size || packet->size > BC_PACKET) goto done;
    if (gst_buffer_extract(buffer, 0, packet->data, packet->size) != packet->size) goto done;
    rc = 1;
done:
    gst_sample_unref(sample);
    return rc;
}

// Nach Freigabe und PTS-Registrierung. Das RTP-Gate bleibt letzte Instanz.
int bc_audio_submit(void *src, const unsigned char *data, uint64_t size, uint64_t pts) {
    if (!GST_IS_APP_SRC(src) || !data || !size || size > BC_PACKET || pts > INT64_MAX)
        return -1;
    return submit(src, data, size, pts, TRUE);
}

int bc_video_submit(void *src,const unsigned char *data,uint64_t size,uint64_t pts,
                    uint64_t duration,uint64_t key) {
    if(!GST_IS_APP_SRC(src) || !data || !size || size>4194304 || pts>INT64_MAX) return -1;
    GstBuffer *b=gst_buffer_new_allocate(NULL,size,NULL);
    if(!b) return -4;
    if(gst_buffer_fill(b,0,data,size)!=size || bc_stat(0,6)) {
        gst_buffer_unref(b);
        return -4;
    }
    GST_BUFFER_PTS(b)=GST_BUFFER_DTS(b)=pts;
    GST_BUFFER_DURATION(b)=duration;
    if(!key) GST_BUFFER_FLAG_SET(b,GST_BUFFER_FLAG_DELTA_UNIT);
    return gst_app_src_push_buffer(src,b)==GST_FLOW_OK ? 1 : -5;
}

// Pro Generation genau ein Leser. Er speist ausschließlich die lokale
// Opus-Pipeline und besitzt weder Netzrechte noch eine RTP-Freigabe.
typedef struct {
    BcQueue *queue;
    GstAppSrc *src;
    GstBus *bus;
    GThread *thread;
    GMutex lock;
    int error;
    uint64_t origin, capture, received, pushes, peak, max_us, gap_us;
} Feed;

static gpointer feed_pcm(gpointer data) {
    Feed *f = data;
    gint64 previous = 0;
    int rc = 0;
    while (!bc_pcm_stat(f->queue, 0) && !bc_pcm_stat(f->queue, 1)) {
        BcPcm pcm;
        rc = bc_pcm_take(f->queue, &pcm, BC_FRAME_NS);
        if (rc < 0) break;
        if (!rc) continue;
        gint64 start = g_get_monotonic_time();
        uint64_t level = 0;
        g_mutex_lock(&f->lock);
        if (!f->pushes) {
            f->origin = pcm.index / BC_FRAMES * BC_FRAME_NS;
            f->capture = pcm.capture;
        }
        f->received = pcm.received;
        g_mutex_unlock(&f->lock);
        if (bc_pcm_stat(f->queue, 0)) break;
        rc = bc_opus_push(f->src, f->bus, &pcm, f->origin, &level);
        uint64_t elapsed = g_get_monotonic_time() - start;
        g_mutex_lock(&f->lock);
        f->peak = MAX(f->peak, level);
        f->max_us = MAX(f->max_us, elapsed);
        if (previous) f->gap_us = MAX(f->gap_us, (uint64_t)(start - previous));
        previous = start;
        if (rc > 0) f->pushes++;
        g_mutex_unlock(&f->lock);
        if (rc < 0) break;
    }
    if (rc < 0) {
        g_mutex_lock(&f->lock);
        f->error = rc;
        g_mutex_unlock(&f->lock);
    }
    return NULL;
}

void *bc_feed_start(BcQueue *q, GstAppSrc *src, GstBus *bus, GstAppSink *sink) {
    if (!q || !GST_IS_APP_SRC(src) || !GST_IS_BUS(bus) || !GST_IS_APP_SINK(sink))
        return NULL;
    Feed *f = g_new0(Feed, 1);
    f->queue = q;
    f->src = src;
    f->bus = bus;
    // Reserve bei verspäteter Python-Abholung. Kein Vorfüllen und kein Dropping.
    gst_app_sink_set_max_buffers(sink, BC_DEPTH);
    g_mutex_init(&f->lock);
    f->thread = g_thread_try_new("bc-opus-feed", feed_pcm, f, NULL);
    if (!f->thread) {
        g_mutex_clear(&f->lock);
        g_free(f);
        return NULL;
    }
    return f;
}

int bc_feed_stats(Feed *f, uint64_t out[7]) {
    g_mutex_lock(&f->lock);
    out[0] = f->origin;
    out[1] = f->capture;
    out[2] = f->received;
    out[3] = f->pushes;
    out[4] = f->peak;
    out[5] = f->max_us;
    out[6] = f->gap_us;
    int error = f->error;
    g_mutex_unlock(&f->lock);
    return error;
}

// Vor dem Freigeben der Pipeline und der PCM-Queue auf den Leser warten.
void bc_feed_stop(Feed *f) {
    bc_pcm_close(f->queue);
    g_thread_join(f->thread);
    g_mutex_clear(&f->lock);
    g_free(f);
}
