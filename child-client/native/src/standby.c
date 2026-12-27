// SPDX-License-Identifier: GPL-3.0-or-later
// Eine Instanz je Empfänger und Spur. Keine Medien im Freigabeverzeichnis.
#include <gst/app/gstappsrc.h>
#include <stdint.h>
#include <string.h>

typedef uint64_t U;
typedef struct { U pts, expires; } Stamp;
typedef struct {
    GstBuffer *buffer;
    U until, expires, revision, size;
} Job;
typedef struct {
    GCond ready;
    GThread *worker;
    GstAppSrc *source;
    Job jobs[16];
    U head, depth, bytes, revision, peak, failures;
    gboolean stopping, failed;
    GMutex lock;
    gint refs;
    U kind, until, last, packets, markers, drops, next, first, complete;
    U next_packet, peak_group, paced;
    Stamp ledger[64];
} Lane;

static U now_ns(void) { return (U)g_get_monotonic_time()*1000; }

void bc_lane_free(gpointer ptr) {
    Lane *lane=ptr;
    if(g_atomic_int_dec_and_test(&lane->refs)) {
        g_cond_clear(&lane->ready);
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

void bc_lane_close(Lane *l);

static GstPadProbeReturn guard(GstPad *pad,GstPadProbeInfo *info,gpointer ptr) {

    Lane *l=ptr;
    gboolean list=GST_PAD_PROBE_INFO_TYPE(info)&GST_PAD_PROBE_TYPE_BUFFER_LIST;
    GstBufferList *group=list?GST_PAD_PROBE_INFO_BUFFER_LIST(info):NULL;
    guint n=list?(group?gst_buffer_list_length(group):0):1;
    // Videolisten einzeln über denselben Ausgang schicken. Jedes Paket muss
    // nach dem Warten die normale Frist- und PTS-Prüfung erneut bestehen.
    if(!l->kind && list && n>1 && n<=4096) {
        g_mutex_lock(&l->lock);
        l->peak_group=MAX(l->peak_group,n);
        g_mutex_unlock(&l->lock);
        for(guint i=0;i<n;i++) {
            GstBuffer *item=gst_buffer_list_get(group,i);
            if(gst_pad_push(pad,gst_buffer_ref(item))!=GST_FLOW_OK) {
                bc_lane_close(l);
                return GST_PAD_PROBE_DROP;
            }
        }
        return GST_PAD_PROBE_DROP;
    }
    if(!l->kind) {
        // Höchstens 400 µs Abstand pro Paket, ohne Freigabesperre zu schlafen.
        g_mutex_lock(&l->lock);
        U now=now_ns();
        U wait=l->until>now && l->next_packet>now?l->next_packet-now:0;
        if(wait) l->paced++;
        g_mutex_unlock(&l->lock);
        if(wait) g_usleep(MIN(wait/1000,400));
    }
    g_mutex_lock(&l->lock);
    U now=now_ns(), markers=0;
    gboolean ok=n && n<=4096 && now<l->until;
    for(guint i=0;ok && i<n;i++)
        ok=valid(l,list?gst_buffer_list_get(group,i):GST_PAD_PROBE_INFO_BUFFER(info),now,&markers);
    if(ok && now_ns()<l->until) {
        if(!l->first) l->first=now;
        if(markers && !l->complete) l->complete=now;
        if(!l->kind) l->next_packet=now+400000;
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
    g_cond_init(&l->ready);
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

static void purge(Lane *l) {
    l->revision++;
    while(l->depth) {
        gst_buffer_unref(l->jobs[l->head].buffer);
        l->head=(l->head+1)%16;
        l->depth--;
    }
    l->bytes=0;
    l->until=l->first=l->complete=l->next_packet=0;
    memset(l->ledger,0,sizeof l->ledger);
}

// Zähler vor dem Leeren unter demselben Schloss sichern, erst danach protokollieren.
void bc_lane_close_snapshot(Lane *l,U *out) {
    g_mutex_lock(&l->lock);
    if(out) {
        U values[]={l->packets,l->markers,l->drops,l->first,l->complete,l->peak_group,
                    l->paced,l->depth,l->peak,l->failures};
        memcpy(out,values,sizeof values);
    }
    purge(l);
    l->failed=FALSE;
    g_mutex_unlock(&l->lock);
}

void bc_lane_close(Lane *l) { bc_lane_close_snapshot(l,NULL); }

U bc_lane_stat(Lane *l,U field) {
    g_mutex_lock(&l->lock);
    U values[]={l->packets,l->markers,l->drops,l->first,l->complete,l->peak_group,l->paced,
                l->depth,l->peak,l->failures,l->failed,l->until};
    U result=field<G_N_ELEMENTS(values)?values[field]:0;
    g_mutex_unlock(&l->lock);
    return result;
}

// Frist und Revision unmittelbar vor der Eintragung in das RTP-Ledger prüfen.
static gboolean authorize(Lane *l,Job job) {
    U pts=GST_BUFFER_PTS(job.buffer), until=job.until, expires=job.expires;
    U now=now_ns();
    if(l->stopping || job.revision!=l->revision || now>=until || now>=expires ||
       pts<=l->last || (l->until && now>=l->until)) return FALSE;
    l->last=pts;
    l->until=until;
    l->ledger[l->next++%64]=(Stamp){pts,MIN(until,expires)};
    return TRUE;
}

static gpointer deliver(gpointer data) {
    Lane *l=data;
    g_mutex_lock(&l->lock);
    while(!l->stopping) {
        while(!l->depth && !l->stopping) g_cond_wait(&l->ready,&l->lock);
        if(l->stopping) break;
        Job job=l->jobs[l->head];
        l->head=(l->head+1)%16;
        l->depth--;
        l->bytes-=job.size;
        g_mutex_unlock(&l->lock);
#ifdef BC_TEST_DELAY
        delay_job();
#endif
        gboolean space=gst_app_src_get_current_level_buffers(l->source)<(l->kind?8u:4u);
        g_mutex_lock(&l->lock);
        gboolean ok=space && authorize(l,job);
        g_mutex_unlock(&l->lock);
        // appsrc nimmt den Besitz auch bei Fehler an. Widerruf leert das Ledger.
        if(ok) ok=gst_app_src_push_buffer(l->source,job.buffer)==GST_FLOW_OK;
        else gst_buffer_unref(job.buffer);
        g_mutex_lock(&l->lock);
        if(!ok && job.revision==l->revision) {
            purge(l);
            l->failed=TRUE;
            l->failures++;
        }
    }
    g_mutex_unlock(&l->lock);
    return NULL;
}

// Der Besitzer beendet den Worker vor Freigabe der Pipeline und ihrer Pads.
void bc_lane_stop(Lane *l) {
    g_mutex_lock(&l->lock);
    l->stopping=TRUE;
    purge(l);
    g_cond_signal(&l->ready);
    g_mutex_unlock(&l->lock);
    if(l->worker) {
        g_thread_join(l->worker);
        l->worker=NULL;
        gst_object_unref(l->source);
        l->source=NULL;
    }
}

static GstBuffer *prepare(Lane *l,GstAppSrc *src,const void *data,U size,U pts,U duration,U key) {
    if(!GST_IS_APP_SRC(src) || !size || size>4194304 || !data || !pts || pts>INT64_MAX)
        return 0;
    GstBuffer *b=gst_buffer_new_allocate(NULL,size,NULL);
    if(!b) return 0;
    if(gst_buffer_fill(b,0,data,size)!=size) { gst_buffer_unref(b); return 0; }
    GST_BUFFER_PTS(b)=GST_BUFFER_DTS(b)=pts;
    GST_BUFFER_DURATION(b)=duration;
    if(!key && !l->kind) GST_BUFFER_FLAG_SET(b,GST_BUFFER_FLAG_DELTA_UNIT);
    return b;
}

int bc_lane_enqueue(Lane *l,GstAppSrc *src,const void *data,U size,U pts,U duration,
                    U key,U until,U expires) {
    GstBuffer *b=prepare(l,src,data,size,pts,duration,key);
    if(!b) return 0;
    g_mutex_lock(&l->lock);
    U now=now_ns();
    if(l->failed || l->stopping || now>=until || now>=expires ||
       (l->source && src!=l->source) || l->depth>=(l->kind?16u:8u) ||
       size>(l->kind?32768u:4194304u)-l->bytes) goto reject;
    if(!l->worker) {
        l->source=gst_object_ref(src);
        l->worker=g_thread_try_new(l->kind?"i46-audio":"i46-video",deliver,l,NULL);
        if(!l->worker) {
            gst_object_unref(l->source);
            l->source=NULL;
            goto reject;
        }
    }
    l->jobs[(l->head+l->depth)%16]=(Job){b,until,expires,l->revision,size};
    l->depth++;
    l->peak=MAX(l->depth,l->peak);
    l->bytes+=size;
    g_cond_signal(&l->ready);
    g_mutex_unlock(&l->lock);
    return 1;
reject:
    g_mutex_unlock(&l->lock);
    gst_buffer_unref(b);
    return 0;
}

// Synchroner Referenzpfad für bestehende Schleifentests.
int bc_lane_push(Lane *l,GstAppSrc *src,const void *data,U size,U pts,U duration,
                 U key,U until,U expires) {
    GstBuffer *b=prepare(l,src,data,size,pts,duration,key);
    if(!b) return 0;
    gboolean space=gst_app_src_get_current_level_buffers(src)<(l->kind?8u:4u);
    g_mutex_lock(&l->lock);
    gboolean ok=space && !l->worker && authorize(l,(Job){b,until,expires,l->revision,size});
    g_mutex_unlock(&l->lock);
    if(!ok) { gst_buffer_unref(b); return 0; }
    return gst_app_src_push_buffer(src,b)==GST_FLOW_OK;
}
