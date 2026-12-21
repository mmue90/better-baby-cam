// SPDX-License-Identifier: GPL-3.0-or-later
// D10c bleibt einmalig. I4.5 beginnt erst nach Abbau aller Proben einen neuen Kontext.
#define _POSIX_C_SOURCE 200809L
#include "babycam_rtp_gate.h"
#include <pthread.h>
#include <time.h>
#include <stdbool.h>
#include <string.h>

typedef struct { U epoch,source,generation; } Token;
typedef struct { U pts,earliest; Token token; } Entry;
typedef struct {
    Token grant,pinned;
    U until,queue,last,next;
    Entry ledger[128];
    U prime,primed,allowed,dropped,compared,mismatches,pending,decision;
    // Nur im Shadow-Modus befüllt. Keine Medieninhalte speichern.
    U pts[4096],size,checked,oldest,reason,identity;
    U fragments,peak_fragments,first_ns,max_span,max_gap,prior_ns,partial,frame_pts;
    U packets,markers,first_packet,first_marker;
    U check_version,compare_version,transitions;
} Track;
static Track tracks[2];
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static U initialized,shadow,max_age,floor_ns,start,lease,deadline,session_epoch,closed,fault;
static U version,closed_at,capacity_track,probes,event_mode;
#define ENTER pthread_mutex_lock(&lock)
#define RETURN(x) do {int result=(x); pthread_mutex_unlock(&lock); return result;} while(0)
static U now_ns(void);
// Unter dem Gate-Schloss zählt ausschließlich der erste Widerruf.
static void revoke_locked(U track) {
    if(closed) return;
    closed=1;
    closed_at=now_ns();
    capacity_track=track;
    version++;
}
static int fail(U code) {
    if(!fault) fault=code;
    revoke_locked(0);
    return 0;
}
static U now_ns(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) return UINT64_MAX;
    return (U)t.tv_sec*1000000000+t.tv_nsec;
}
static bool same(Token a,Token b) {
    return a.epoch==b.epoch && a.source==b.source && a.generation==b.generation;
}
int bc_init(U compare,U age) {
    ENTER;
    if(initialized || closed || !age || compare>1) RETURN(fail(1));
    initialized=1; shadow=compare; max_age=age;
    RETURN(1);
}
// Nur der serialisierte Besitzer darf nach Join und Probe-Abbau wechseln.
// Bei einem blockierten alten Callback bleibt die nächste Sitzung gesperrt.
int bc_event_begin(U age) {
    ENTER;
    if(!age || probes || (initialized && (!event_mode || !closed))) RETURN(0);
    memset(tracks,0,sizeof tracks);
    initialized=event_mode=1;
    shadow=floor_ns=start=lease=deadline=session_epoch=closed=fault=0;
    version=closed_at=capacity_track=0;
    max_age=age;
    RETURN(1);
}
int bc_probe_hold(void) {
    ENTER;
    if(!initialized || closed || probes>=2) RETURN(0);
    probes++;
    RETURN(1);
}
void bc_probe_release(void) {
    ENTER;
    if(probes) probes--;
    else fail(17);
    pthread_mutex_unlock(&lock);
}
void bc_close(void) {
    ENTER; revoke_locked(0); pthread_mutex_unlock(&lock);
}
void bc_capacity_close(U k) {
    ENTER; revoke_locked(k<2?k+1:0); pthread_mutex_unlock(&lock);
}
int bc_open(U floor,U started,U expires,U limit) {
    ENTER;
    U now=now_ns();
    if(!initialized || closed || floor_ns || !floor || floor>INT64_MAX ||
       !tracks[0].primed || !tracks[1].primed || !started || started>now ||
       now>=expires || now>=limit) RETURN(fail(2));
    version++;
    floor_ns=floor; start=started; lease=expires; deadline=limit;
    RETURN(1);
}
int bc_renew(U expires) {
    ENTER;
    U now=now_ns();
    if(closed || !floor_ns || now>=lease || now>=deadline || expires<lease) RETURN(fail(3));
    lease=expires;
    RETURN(1);
}
int bc_grant(U k,U epoch,U source,U generation,U until) {
    ENTER;
    if(closed) RETURN(0);
    if(k>1) RETURN(fail(4));
    Track *t=&tracks[k];
    Token token={epoch,source,generation};
    if(t->pinned.epoch && (!same(t->pinned,token) || now_ns()>=t->until))
        RETURN(fail(5));
    t->grant=token; t->until=until;
    RETURN(!closed);
}
int bc_queue(U k,U earliest) {
    ENTER;
    if(k>1) RETURN(fail(6));
    tracks[k].queue=earliest;
    RETURN(!closed);
}
int bc_register(U k,U pts,U epoch,U source,U generation,U earliest) {
    ENTER;
    // Eine bereits gesperrte Sitzung nimmt keine weitere PTS an.
    // Den ursprünglichen Sperrgrund dabei unverändert lassen.
    if(closed) RETURN(0);
    if(k>1 || !floor_ns || pts<floor_ns || pts>INT64_MAX ||
       !epoch || !source || !generation || (session_epoch && session_epoch!=epoch))
        RETURN(fail(7));
    Track *t=&tracks[k];
    Token token={epoch,source,generation};
    if(pts<=t->last || !same(t->grant,token) ||
       (t->pinned.epoch && !same(t->pinned,token))) RETURN(fail(8));
    session_epoch=epoch; t->pinned=token; t->last=pts;
    t->ledger[t->next++%128]=(Entry){pts,earliest,token};
    RETURN(1);
}
static int decide(Track *t,U k,const Packet *p,U n) {
    if(!initialized || !p || !n || n>4096) return fail(9);
    U marker=0;
    for(U i=0;i<n;i++) {
        if(p[i].version!=2 || p[i].payload!=96+k || p[i].pts>INT64_MAX ||
           (floor_ns ? p[i].pts<floor_ns : p[i].pts!=0)) return fail(10);
        marker|=p[i].marker;
    }
    if(!floor_ns) {
        t->prime+=n;
        if(k || marker) t->primed=1;
        return 0;
    }
    U now=t->checked=now_ns();
    if(now<start || now>=lease || now>=deadline || now>=t->until ||
       !same(t->pinned,t->grant) ||
       (t->queue && (now<t->queue || now-t->queue>max_age))) return fail(11);
    for(U i=0;i<n;i++) {
        U j=0;
        for(;j<128;j++) {
            Entry *e=&t->ledger[(t->next-1-j)%128];
            if(e->pts!=p[i].pts) continue;
            if(shadow && (!t->oldest || e->earliest<t->oldest)) t->oldest=e->earliest;
            if(!same(e->token,t->grant) || e->earliest<start || e->earliest>now ||
               now-e->earliest>max_age) return fail(12);
            break;
        }
        if(j==128) return fail(13);
    }
    return 1;
}
int bc_check(U k,const Packet *p,U n) {
    ENTER;
    if(k>1 || closed) RETURN(0);
    Track *t=&tracks[k];
    if(t->pending) RETURN(fail(14));
    if(shadow) {
        t->check_version=version;
        t->size=n;
        t->checked=now_ns();
        t->oldest=0;
        if(p && n<=4096) for(U i=0;i<n;i++) t->pts[i]=p[i].pts;
    }
    int ok=decide(t,k,p,n);
    if(ok) {
        t->allowed++;
        t->packets+=n;
        if(!t->first_packet) t->first_packet=now_ns();
        // Keine Python-Probe pro Fragment. Nur aggregierte Zeitwerte.
        for(U i=0;i<n;i++) {
            if(t->fragments && p[i].pts!=t->frame_pts) {
                t->partial++;
                t->fragments=0;
            }
            if(!t->fragments) {
                t->first_ns=t->checked;
                t->frame_pts=p[i].pts;
            } else if(t->checked-t->prior_ns>t->max_gap)
                t->max_gap=t->checked-t->prior_ns;
            t->prior_ns=t->checked;
            if(++t->fragments>t->peak_fragments) t->peak_fragments=t->fragments;
            if(t->checked-t->first_ns>t->max_span) t->max_span=t->checked-t->first_ns;
            if(!p[i].marker && !k) continue;
            t->fragments=0;
            if(!p[i].marker) continue;
            t->markers++;
            if(!t->first_marker) t->first_marker=now_ns();
        }
    }
    else if(floor_ns) t->dropped+=n;
    if(shadow) {t->pending=1; t->decision=ok; t->reason=fault;}
    // Im Vergleichsmodus folgt zwingend das Python-Gate am selben Pad.
    RETURN(shadow || ok);
}
int bc_compare(U k,U python,const U *pts,U n,U capacity_check) {
    ENTER;
    if(k>1 || !shadow) RETURN(fail(15));
    Track *t=&tracks[k];
    t->compared++;
    t->identity=t->pending && pts && n && n<=4096 && n==t->size;
    for(U i=0;t->identity && i<n;i++) if(t->pts[i]!=pts[i]) t->identity=0;
    t->compare_version=version;
    // Nur ein nachweisbarer Widerruf derselben Spur erklärt die Ablehnung.
    // Auch dann bleibt die gesamte Gruppe gesperrt.
    if(t->identity && t->decision && !python && closed && capacity_track==k+1 &&
       version==t->check_version+1 && t->checked<=closed_at &&
       closed_at<=capacity_check && capacity_check && closed_at!=UINT64_MAX) {
        t->pending=0;
        t->transitions++;
        RETURN(0);
    }
    if(!t->identity || t->decision!=python) {t->mismatches++; RETURN(fail(16));}
    t->pending=0;
    RETURN(!closed && python);
}
U bc_stat(U k,U field) {
    ENTER;
    Track *t=&tracks[k&1];
    U values[]={t->prime,t->primed,t->allowed,t->dropped,t->compared,t->mismatches,
                closed,fault,t->pending,t->checked,t->oldest,t->decision,
                t->reason,t->size,t->identity,t->size?t->pts[0]:0,
                version,closed_at,capacity_track,t->check_version,t->compare_version,
                t->transitions,t->packets,t->markers,t->first_packet,t->first_marker,
                t->peak_fragments,t->max_span,t->max_gap,t->partial,t->fragments};
    U v=field<sizeof(values)/sizeof(*values)?values[field]:0;
    pthread_mutex_unlock(&lock);
    return v;
}
