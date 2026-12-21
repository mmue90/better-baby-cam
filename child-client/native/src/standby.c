// SPDX-License-Identifier: GPL-3.0-or-later
// Eine Instanz je Empfänger und Spur. Keine Medien im Freigabeverzeichnis.
#include <gst/app/gstappsrc.h>
#include <stdint.h>
#include <string.h>

typedef uint64_t U;
typedef struct { U pts, expires; } Stamp;
typedef struct {
    GMutex lock;
    gint refs;
    U kind, until, last, packets, markers, drops, next, first, complete;
    Stamp ledger[64];
} Lane;

static U now_ns(void) { return (U)g_get_monotonic_time()*1000; }

void bc_lane_free(gpointer ptr) {
    Lane *lane=ptr;
    if(g_atomic_int_dec_and_test(&lane->refs)) {
        g_mutex_clear(&lane->lock);
        g_free(lane);
    }
}

static gboolean valid(Lane *l,GstBuffer *b,U now,U *markers) {
    guint8 h[2];
    if(!b || gst_buffer_extract(b,0,h,2)!=2 || h[0]>>6!=2 ||
       (h[1]&127)!=96+l->kind || !GST_BUFFER_PTS_IS_VALID(b)) return FALSE;
    for(U i=0;i<64;i++) {
        Stamp s=l->ledger[(l->next-1-i)%64];
        if(s.pts==GST_BUFFER_PTS(b) && now<s.expires) {
            *markers+=h[1]>>7;
            return TRUE;
        }
    }
    return FALSE;
}

static GstPadProbeReturn guard(GstPad *pad,GstPadProbeInfo *info,gpointer ptr) {
    (void)pad;
    Lane *l=ptr;
    gboolean list=GST_PAD_PROBE_INFO_TYPE(info)&GST_PAD_PROBE_TYPE_BUFFER_LIST;
    GstBufferList *group=list?GST_PAD_PROBE_INFO_BUFFER_LIST(info):NULL;
    guint n=list?(group?gst_buffer_list_length(group):0):1;
    g_mutex_lock(&l->lock);
    U now=now_ns(), markers=0;
    gboolean ok=n && n<=4096 && now<l->until;
    for(guint i=0;ok && i<n;i++)
        ok=valid(l,list?gst_buffer_list_get(group,i):GST_PAD_PROBE_INFO_BUFFER(info),now,&markers);
    if(ok && now_ns()<l->until) {
        if(!l->first) l->first=now;
        if(markers && !l->complete) l->complete=now;
        l->packets+=n;
        l->markers+=markers;
    } else {
        ok=FALSE;
        l->drops+=n;
    }
    g_mutex_unlock(&l->lock);
    return ok?GST_PAD_PROBE_OK:GST_PAD_PROBE_DROP;
}

Lane *bc_lane_new(void *pad,U kind) {
    if(!GST_IS_PAD(pad) || kind>1) return NULL;
    Lane *l=g_new0(Lane,1);
    g_mutex_init(&l->lock);
    l->kind=kind;
    l->refs=2;
    if(!gst_pad_add_probe(pad,GST_PAD_PROBE_TYPE_BUFFER|GST_PAD_PROBE_TYPE_BUFFER_LIST,
                          guard,l,bc_lane_free)) {
        bc_lane_free(l);
        return NULL;
    }
    return l;
}

void bc_lane_close(Lane *l) {
    g_mutex_lock(&l->lock);
    l->until=l->first=l->complete=0;
    memset(l->ledger,0,sizeof l->ledger);
    g_mutex_unlock(&l->lock);
}

U bc_lane_stat(Lane *l,U field) {
    g_mutex_lock(&l->lock);
    U values[]={l->packets,l->markers,l->drops,l->first,l->complete};
    U result=field<5?values[field]:0;
    g_mutex_unlock(&l->lock);
    return result;
}

int bc_lane_push(Lane *l,GstAppSrc *src,const void *data,U size,U pts,U duration,
                 U key,U until,U expires) {
    if(!GST_IS_APP_SRC(src) || !size || size>4194304 || !data || !pts || pts>INT64_MAX)
        return 0;
    if(gst_app_src_get_current_level_buffers(src)>=(l->kind?8u:4u)) return 0;
    GstBuffer *b=gst_buffer_new_allocate(NULL,size,NULL);
    if(!b) return 0;
    if(gst_buffer_fill(b,0,data,size)!=size) { gst_buffer_unref(b); return 0; }
    GST_BUFFER_PTS(b)=GST_BUFFER_DTS(b)=pts;
    GST_BUFFER_DURATION(b)=duration;
    if(!key && !l->kind) GST_BUFFER_FLAG_SET(b,GST_BUFFER_FLAG_DELTA_UNIT);
    g_mutex_lock(&l->lock);
    U now=now_ns();
    if(now>=until || now>=expires || pts<=l->last || (l->until && now>=l->until)) {
        g_mutex_unlock(&l->lock);
        gst_buffer_unref(b);
        return 0;
    }
    l->last=pts;
    l->until=until;
    l->ledger[l->next++%64]=(Stamp){pts,MIN(until,expires)};
    g_mutex_unlock(&l->lock);
    return gst_app_src_push_buffer(src,b)==GST_FLOW_OK;
}
