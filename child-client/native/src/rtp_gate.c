// SPDX-License-Identifier: GPL-3.0-or-later
#include "babycam_rtp_gate.h"
#include <gst/gst.h>

static GstPadProbeReturn probe(GstPad *pad,GstPadProbeInfo *info,gpointer data) {
    (void)pad;
    U k=GPOINTER_TO_UINT(data);
    gboolean list=GST_PAD_PROBE_INFO_TYPE(info)&GST_PAD_PROBE_TYPE_BUFFER_LIST;
    GstBufferList *buffers=list ? GST_PAD_PROBE_INFO_BUFFER_LIST(info) : NULL;
    guint n=list ? (buffers ? gst_buffer_list_length(buffers) : 0) : 1;
    Packet single;
    Packet *p=n==1 ? &single : (n && n<=4096 ? g_try_new(Packet,n) : NULL);
    for(guint i=0;p && i<n;i++) {
        GstBuffer *b=list ? gst_buffer_list_get(buffers,i) : GST_PAD_PROBE_INFO_BUFFER(info);
        guint8 header[12];
        if(!b || gst_buffer_extract(b,0,header,12)!=12) {n=0; break;}
        p[i]=(Packet){GST_BUFFER_PTS(b),header[0]>>6,header[1]&127,header[1]>>7};
    }
    int pass=bc_check(k,p,n);
    if(p!=&single) g_free(p);
    return pass ? GST_PAD_PROBE_OK : GST_PAD_PROBE_DROP;
}
U bc_attach(void *pad,U k) {
    if(!GST_IS_PAD(pad) || k>1) return 0;
    return gst_pad_add_probe(pad,GST_PAD_PROBE_TYPE_BUFFER|GST_PAD_PROBE_TYPE_BUFFER_LIST,
                             probe,GUINT_TO_POINTER((guint)k),NULL);
}
