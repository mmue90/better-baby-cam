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
    gst_pad_unlink(src, sink);
    gst_pad_set_active(sink, FALSE);
    gst_pad_set_active(src, FALSE);
    gst_object_unref(src);
    gst_object_unref(sink);
    return 0;
}
