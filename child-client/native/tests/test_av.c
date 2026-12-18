// SPDX-License-Identifier: GPL-3.0-or-later
#include "av_trace.h"
#include <gst/gst.h>

static GstFlowReturn consume(GstPad *pad, GstObject *parent, GstBuffer *buffer) {
    (void)pad;
    (void)parent;
    gst_buffer_unref(buffer);
    return GST_FLOW_OK;
}

int main(int argc, char **argv) {
    gst_init(&argc, &argv);
    int64_t row[5];
    bc_av_rtp(0, 10, 1, 0);
    g_assert_false(bc_av_copy(0, row));
    bc_av_enable();
    bc_av_rtp(0, 10, 1, 0xfffffff0);
    bc_av_rtp(1, 20, 2, 0);
    g_assert_cmpint(bc_av_cname(), ==, -1);

    GstPad *src = gst_pad_new("send_rtcp_src_0", GST_PAD_SRC);
    GstPad *sink = gst_pad_new("sink", GST_PAD_SINK);
    gst_pad_set_chain_function(sink, consume);
    gst_pad_set_active(src, TRUE);
    gst_pad_set_active(sink, TRUE);
    g_assert_cmpint(gst_pad_link(src, sink), ==, GST_PAD_LINK_OK);
    g_assert_true(bc_av_watch(src) != 0);
    gst_pad_push_event(src, gst_event_new_stream_start("test"));
    GstSegment segment;
    gst_segment_init(&segment, GST_FORMAT_TIME);
    gst_pad_push_event(src, gst_event_new_segment(&segment));

    // SR mit Überlauf und zwei SDES-Einträgen mit demselben CNAME.
    guint8 bytes[] = {
        0x80,200,0,6, 0,0,0,1, 0,0,0,1, 0,0,0,0,
        0,0,0,16, 0,0,0,1, 0,0,0,4,
        0x82,202,0,4, 0,0,0,1, 1,1,65,0, 0,0,0,2, 1,1,65,0
    };
    GstBuffer *buffer = gst_buffer_new_memdup(bytes, sizeof bytes);
    g_assert_cmpint(gst_pad_push(src, buffer), ==, GST_FLOW_OK);
    g_assert_true(bc_av_copy(2, row));
    g_assert_cmpint(row[0], ==, 3);
    g_assert_cmpint(row[2], ==, 0);
    g_assert_cmpint(row[3], ==, 32);
    g_assert_cmpint(bc_av_cname(), ==, 1);
    // Abgeschnittener zweiter Eintrag darf die Zuordnung nicht verändern.
    bytes[45] = 50;
    bytes[46] = 66;
    buffer = gst_buffer_new_memdup(bytes, sizeof bytes);
    g_assert_cmpint(gst_pad_push(src, buffer), ==, GST_FLOW_OK);
    g_assert_cmpint(bc_av_cname(), ==, 1);
    bytes[45] = 1;
    buffer = gst_buffer_new_memdup(bytes, sizeof bytes);
    g_assert_cmpint(gst_pad_push(src, buffer), ==, GST_FLOW_OK);
    g_assert_cmpint(bc_av_cname(), ==, 0);
    bc_av_rtp(1, 30, 3, 5);
    g_assert_cmpint(bc_av_cname(), ==, -1);
    // Unbekannter SR und abgeschnittenes Paket innerhalb einer Liste.
    bytes[7] = 9;
    GstBufferList *list = gst_buffer_list_new();
    gst_buffer_list_add(list, gst_buffer_new_memdup(bytes, sizeof bytes));
    gst_buffer_list_add(list, gst_buffer_new_memdup(bytes, 7));
    g_assert_cmpint(gst_pad_push_list(src, list), ==, GST_FLOW_OK);
    uint64_t counts[13];
    bc_av_counts(counts);
    g_assert_cmpuint(counts[0], ==, 5);
    g_assert_cmpuint(counts[1], ==, 1);
    g_assert_cmpuint(counts[2], ==, 8);
    g_assert_cmpuint(counts[3], ==, 1);
    g_assert_cmpuint(counts[4], ==, 4);
    g_assert_cmpuint(counts[5], ==, 1);
    g_assert_cmpuint(counts[8], ==, 3);
    gst_pad_unlink(src, sink);
    // Am Ausgang ist Audio von SSRC 3 auf 9 umgeschrieben.
    GstPad *rtp = gst_pad_new("send_rtp_src_0", GST_PAD_SRC);
    gst_pad_set_active(rtp, TRUE);
    g_assert_cmpint(gst_pad_link(rtp, sink), ==, GST_PAD_LINK_OK);
    g_assert_true(bc_av_watch(rtp) != 0);
    gst_pad_push_event(rtp, gst_event_new_stream_start("rtp"));
    gst_pad_push_event(rtp, gst_event_new_segment(&segment));
    guint8 header[] = {0x80,97,0,1, 0,0,0,8, 0,0,0,9};
    buffer = gst_buffer_new_memdup(header, sizeof header);
    g_assert_cmpint(gst_pad_push(rtp, buffer), ==, GST_FLOW_OK);
    uint64_t gap[4];
    g_assert_true(bc_av_gap(1, 0, gap));
    g_assert_cmpuint(gap[0], ==, 1);
    g_assert_false(bc_av_gap(2, 0, gap));
    g_assert_false(bc_av_gap(0, 80, gap));
    g_assert_cmpint(bc_av_session(rtp, 0), ==, 0);
    gst_pad_unlink(rtp, sink);
    gst_pad_set_active(rtp, FALSE);
    gst_object_unref(rtp);
    g_assert_cmpint(gst_pad_link(src, sink), ==, GST_PAD_LINK_OK);
    bytes[43] = 9;
    buffer = gst_buffer_new_memdup(bytes, sizeof bytes);
    g_assert_cmpint(gst_pad_push(src, buffer), ==, GST_FLOW_OK);
    bc_av_counts(counts);
    g_assert_cmpuint(counts[9], ==, 1);
    g_assert_cmpuint(counts[11], ==, 1);
    g_assert_cmpuint(counts[12], ==, 1);
    g_assert_cmpint(bc_av_cname(), ==, 0);
    gst_pad_unlink(src, sink);
    gst_pad_set_active(sink, FALSE);
    gst_pad_set_active(src, FALSE);
    gst_object_unref(src);
    gst_object_unref(sink);
    return 0;
}
