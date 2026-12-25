// SPDX-License-Identifier: GPL-3.0-or-later
// Synthetische Pakete. Widerruf mitten in einer Liste.
#include "../src/standby.c"

static guint count;
static Lane *lane;
static GstFlowReturn consume(GstPad *pad, GstObject *parent, GstBuffer *buffer) {
    (void)pad;
    (void)parent;
    if(++count==68) bc_lane_close(lane);
    gst_buffer_unref(buffer);
    return GST_FLOW_OK;
}

int main(int argc,char **argv) {
    gst_init(&argc,&argv);
    GstPad *src=gst_pad_new("src",GST_PAD_SRC);
    GstPad *sink=gst_pad_new("sink",GST_PAD_SINK);
    gst_pad_set_chain_function(sink,consume);
    gst_pad_set_active(src,TRUE);
    gst_pad_set_active(sink,TRUE);
    g_assert_cmpint(gst_pad_link(src,sink),==,GST_PAD_LINK_OK);
    gst_pad_push_event(src,gst_event_new_stream_start("test"));
    GstSegment segment;
    gst_segment_init(&segment,GST_FORMAT_TIME);
    gst_pad_push_event(src,gst_event_new_segment(&segment));
    lane=bc_lane_new(src,0);
    g_assert_nonnull(lane);
    lane->until=now_ns()+GST_SECOND;
    lane->ledger[0]=(Stamp){123,lane->until};
    lane->next=1;
    U start=now_ns();
    for(int pass=0;pass<2;pass++) {
        GstBufferList *group=gst_buffer_list_new();
        for(guint i=0;i<64;i++) {
            guint8 header[12]={128,96};
            GstBuffer *b=gst_buffer_new_allocate(NULL,sizeof header,NULL);
            gst_buffer_fill(b,0,header,sizeof header);
            GST_BUFFER_PTS(b)=123;
            gst_buffer_list_add(group,b);
        }
        gst_pad_push_list(src,group);
        g_assert_cmpuint(count,==,pass?68:64);
    }
    g_assert_cmpuint(now_ns()-start,>=,20000000);
    g_assert_cmpuint(bc_lane_stat(lane,5),==,64);
    g_assert_cmpuint(bc_lane_stat(lane,2),==,60);
    gst_pad_unlink(src,sink);
    gst_pad_set_active(src,FALSE);
    gst_pad_set_active(sink,FALSE);
    gst_object_unref(src);
    gst_object_unref(sink);
    bc_lane_free(lane);
    return 0;
}
