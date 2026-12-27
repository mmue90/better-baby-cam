// SPDX-License-Identifier: GPL-3.0-or-later
// Nur dieser Test hält die Worker nach Entnahme vor der letzten Prüfung an.
#define BC_TEST_DELAY
static void delay_job(void);
#include "../src/standby.c"

static GAsyncQueue *entered, *resume;
static void delay_job(void) {
    g_async_queue_push(entered,GINT_TO_POINTER(1));
    g_async_queue_pop(resume);
}

static int offer(Lane *l,GstAppSrc *src,U pts,U end) {
    const guint8 bytes[]={1,2,3};
    return bc_lane_enqueue(l,src,bytes,sizeof bytes,pts,20000000,1,end,end);
}

static void trial(guint delay) {
    Lane *lanes[2];
    GstPad *pads[2];
    GstAppSrc *sources[2];
    U end=now_ns()+2*GST_SECOND;
    for(int k=0;k<2;k++) {
        pads[k]=gst_pad_new("src",GST_PAD_SRC);
        lanes[k]=bc_lane_new(pads[k],k);
        sources[k]=GST_APP_SRC(gst_element_factory_make("appsrc",NULL));
        g_assert_nonnull(sources[k]);
        g_assert_true(offer(lanes[k],sources[k],1,end));
        g_assert_nonnull(g_async_queue_timeout_pop(entered,G_USEC_PER_SEC));
    }
    U start=now_ns();
    for(guint ms=0;ms<delay;ms+=20) {
        for(int k=0;k<2;k++) {
            if(!k && ms%40) continue;
            g_assert_cmpint(offer(lanes[k],sources[k],ms+2,end),==,ms<320);
        }
        g_usleep(MIN(20,delay-ms)*1000);
    }
    g_assert_cmpuint(now_ns()-start,>=,delay*GST_MSECOND);
    for(int k=0;k<2;k++) {
        g_assert_cmpuint(bc_lane_stat(lanes[k],7),>,0);
        U counters[10]={0};
        bc_lane_close_snapshot(lanes[k],counters);
        g_assert_cmpuint(counters[7],>,0);
        g_assert_cmpuint(bc_lane_stat(lanes[k],7),==,0);
        g_async_queue_push(resume,GINT_TO_POINTER(1));
    }
    for(int k=0;k<2;k++) {
        bc_lane_stop(lanes[k]);
        g_assert_cmpuint(lanes[k]->last,==,0);
        g_assert_cmpuint(gst_app_src_get_current_level_buffers(sources[k]),==,0);
        gst_object_unref(sources[k]);
        gst_object_unref(pads[k]);
        bc_lane_free(lanes[k]);
    }
}

int main(int argc,char **argv) {
    gst_init(&argc,&argv);
    entered=g_async_queue_new();
    resume=g_async_queue_new();
    const guint delays[]={50,100,150,200,250,350,500};
    for(guint i=0;i<G_N_ELEMENTS(delays);i++) trial(delays[i]);
    g_async_queue_unref(entered);
    g_async_queue_unref(resume);
    return 0;
}
