// SPDX-License-Identifier: GPL-3.0-or-later
// Linux-Labor: öffentliche GStreamer-1.0-ABI, keine Zugriffe auf interne Strukturen.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdatomic.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

typedef uintptr_t Type;
typedef struct { Type type; const char *name; unsigned class_size, instance_size; } Query;
extern Type gst_tracer_get_type(void);
extern void g_type_query(Type, Query *);
extern Type g_type_register_static_simple(Type,const char *,unsigned,void (*)(void *,void *),
                                         unsigned,void (*)(void *,void *),unsigned);
extern void *g_object_new(Type,const char *,...);
extern void gst_tracing_register_hook(void *,const char *,void (*)(void));
extern void *gst_pad_get_parent_element(void *);
extern char *gst_object_get_name(void *);
extern void gst_object_unref(void *);
extern void g_free(void *);

enum { LIMIT=4096, DEPTH=64 };
typedef struct {
    uint64_t start, cpu, wall, used;
    int tid, stage, list, result;
    atomic_int done;
} Row;
static Row rows[LIMIT];
static atomic_uint count, errors;
static _Thread_local unsigned depth;
static _Thread_local Row *stack[DEPTH];
static const char *stages[]={"video_encoded","video_rtp","audio_encoded","audio_rtp",
                            "h264parse","rtph264pay","rtpopuspay","peer","srtpenc","dtlssrtpenc"};
static uint64_t ns(clockid_t id) {
    struct timespec t;
    clock_gettime(id,&t);
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void begin(void *pad,int list) {
    unsigned level=depth++;
    if(level>=DEPTH){ errors++; return; }
    stack[level]=NULL;
    void *element=gst_pad_get_parent_element(pad);
    if(!element) return;
    char *name=gst_object_get_name(element);
    gst_object_unref(element);
    if(!name) return;
    int stage=-1;
    for(unsigned i=0;i<sizeof stages/sizeof *stages;i++)
        if(i<4 ? !strcmp(name,stages[i]) : !strncmp(name,stages[i],strlen(stages[i]))) {
            stage=(int)i; break;
        }
    g_free(name);
    if(stage<0 || (list>=2 && stage!=7)) return;
    unsigned index=count++;
    if(index>=LIMIT) return;
    Row *r=stack[level]=&rows[index];
    r->stage=stage; r->list=list; r->tid=gettid();
    r->cpu=ns(CLOCK_THREAD_CPUTIME_ID);
    r->start=ns(CLOCK_MONOTONIC);
}
#define PRE(fn,flag) static void fn(void *tr,uint64_t ts,void *pad,void *buf) { \
    (void)tr; (void)ts; (void)buf; begin(pad,flag); }
PRE(push,0)
PRE(push_list,1)
PRE(chain,2)
PRE(chain_list,3)
static void post(void *tr,uint64_t ts,void *pad,int result) {
    (void)tr; (void)ts; (void)pad;
    if(!depth){ errors++; return; }
    if(--depth>=DEPTH) return;
    Row *r=stack[depth];
    if(!r) return;
    r->wall=ns(CLOCK_MONOTONIC)-r->start;
    r->used=ns(CLOCK_THREAD_CPUTIME_ID)-r->cpu;
    r->result=result;
    atomic_store(&r->done,1);
}
int d10c_start(void) {
    Type base=gst_tracer_get_type();
    Query q={0};
    g_type_query(base,&q);
    if(!q.instance_size) return 0;
    Type type=g_type_register_static_simple(base,"BabycamPushTracer",q.class_size,NULL,
                                            q.instance_size,NULL,0);
    if(!type) return 0;
    void *tr=g_object_new(type,NULL);
    if(!tr) return 0;
    // Einmalprozess: Tracer und Bibliothek bis zum Prozessende halten.
#define HOOK(key,fn) gst_tracing_register_hook(tr,key,(void (*)(void))fn)
    HOOK("pad-push-pre",push);
    HOOK("pad-push-post",post);
    HOOK("pad-push-list-pre",push_list);
    HOOK("pad-push-list-post",post);
    HOOK("pad-chain-pre",chain);
    HOOK("pad-chain-post",post);
    HOOK("pad-chain-list-pre",chain_list);
    HOOK("pad-chain-list-post",post);
    return 1;
}
void d10c_report(void) {
    unsigned n=count, complete=0;
    for(unsigned i=0;i<n && i<LIMIT;i++) {
        Row *r=&rows[i];
        if(!atomic_load(&r->done)) continue;
        complete++;
        printf("v5_push %s %d %d %llu %llu %llu %d\n",stages[r->stage],r->tid,r->list,
               (unsigned long long)r->start,(unsigned long long)r->wall,
               (unsigned long long)r->used,r->result);
    }
    printf("v5_push_end total=%u complete=%u overflow=%u errors=%u\n",
           n,complete,n>LIMIT?n-LIMIT:0,atomic_load(&errors));
    fflush(stdout);
}

// Kumulativ pro Dienstlauf. Nur abgeschlossene Einträge sind unveränderlich.
void d10c_summary(void) {
    unsigned n=atomic_load(&count);
    for(unsigned s=0;s<sizeof stages/sizeof stages[0];s++) {
        unsigned complete=0, failed=0;
        uint64_t peak=0, cpu=0;
        for(unsigned i=0;i<n && i<LIMIT;i++) {
            Row *r=&rows[i];
            if(!atomic_load(&r->done) || r->stage!=(int)s) continue;
            complete++;
            if(r->result<0) failed++;
            if(r->wall>peak) peak=r->wall;
            cpu+=r->used;
        }
        printf("i45_push stage=%s total=%u failed=%u peak_ns=%llu cpu_ns=%llu overflow=%u\n",
               stages[s],complete,failed,(unsigned long long)peak,(unsigned long long)cpu,
               n>LIMIT?n-LIMIT:0);
    }
    fflush(stdout);
}
