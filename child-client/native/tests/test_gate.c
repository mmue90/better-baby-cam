// SPDX-License-Identifier: GPL-3.0-or-later
#define _POSIX_C_SOURCE 200809L
#include "babycam_rtp_gate.h"
#include <pthread.h>
#include <string.h>
#include <time.h>
#undef NDEBUG
#include <assert.h>
#define CASE(x) (!strcmp(argv[1],#x))
static void *close_worker(void *arg) {
    bc_capacity_close(*(U *)arg);
    return NULL;
}
int main(int argc,char **argv) {
    assert(argc==2);
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    U now=(U)ts.tv_sec*1000000000+ts.tv_nsec, limit=now+1000000000;
    int race=CASE(capacity)||CASE(late)||CASE(other)||CASE(changed)||CASE(both);
    int shadow=race||CASE(mismatch)||CASE(order)||CASE(size)||CASE(match);
    U pts[2]={0,0};
    if(CASE(cycles)) {
        for(int i=0;i<100;i++) {
            assert(bc_event_begin(300000000));
            assert(!bc_stat(0,6) && !bc_stat(0,7) && !bc_stat(0,1));
            assert(bc_probe_hold() && bc_probe_hold());
            assert(!bc_event_begin(300000000));
            Packet start={0,2,96,1};
            assert(!bc_check(0,&start,1) && bc_stat(0,1));
            Packet sound={0,2,97,0};
            assert(!bc_check(1,&sound,1));
            assert(!bc_stat(0,22) && !bc_stat(0,23));
            assert(bc_open(1,now,limit,limit));
            assert(bc_grant(0,1,1,1,limit));
            assert(bc_register(0,1,1,1,1,now));
            Packet frame[2]={{1,2,96,0},{1,2,96,1}};
            assert(bc_check(0,frame,2));
            assert(bc_stat(0,26)==2 && !bc_stat(0,30));
            assert(bc_stat(0,22)==2 && bc_stat(0,23)==1);
            assert(bc_stat(0,24)>=now && bc_stat(0,25)>=bc_stat(0,24));
            bc_close();
            assert(!bc_event_begin(300000000));
            bc_probe_release();
            assert(!bc_event_begin(300000000));
            bc_probe_release();
        }
        return 0;
    }
    assert(bc_init(shadow,300000000));
    if(CASE(legacy)) {
        bc_close();
        assert(!bc_event_begin(300000000));
        return 0;
    }
    Packet p[2]={{0,2,96,1},{0,2,97,0}};
    for(U i=0;i<2;i++){
        assert(bc_check(i,p+i,1)==shadow);
        if(shadow) assert(!bc_compare(i,0,pts,1,0));
    }
    if(CASE(lease)){assert(!bc_open(1,now,now,limit));return 0;}
    assert(bc_open(1,now-500000000,limit,limit));
    assert(bc_grant(0,1,1,1,CASE(expired)?now:limit));
    assert(bc_register(0,1,1,1,1,CASE(stale)?now-400000000:now));
    p[0].pts=1;
    if(CASE(queue)) bc_queue(0,now-400000000);
    if(CASE(revoke)) bc_grant(0,1,1,2,limit);
    if(CASE(unknown)) p[0].pts=2;
    if(CASE(wrong)) p[0].payload=97;
    if(CASE(zero)) p[0].pts=0;
    if(CASE(order)||CASE(size)||CASE(match)) {
        assert(bc_register(0,2,1,1,1,now));
        p[1]=p[0]; p[1].pts=2;
        pts[0]=CASE(order)?2:1; pts[1]=CASE(order)?1:2;
        assert(bc_check(0,p,2));
        assert(bc_compare(0,1,pts,CASE(size)?1:2,0)==CASE(match));
        assert(bc_stat(0,14)==CASE(match));
        assert(bc_stat(0,9)>=now && bc_stat(0,10)==now);
        assert(bc_stat(0,7)==(CASE(match)?0:16));
        return 0;
    }
    pts[0]=1;
    if(race) {
        assert(bc_check(0,p,1));
        U kind=CASE(other)?1:0;
        pthread_t worker;
        assert(!pthread_create(&worker,NULL,close_worker,&kind));
        assert(!pthread_join(worker,NULL));
        U stamp=bc_stat(0,17);
        assert(stamp && stamp>=bc_stat(0,9));
        bc_close();
        assert(bc_stat(0,17)==stamp && bc_stat(0,18)==kind+1);
        if(CASE(changed)) pts[0]++;
        assert(!bc_compare(0,CASE(both),pts,1,CASE(late)?stamp-1:stamp));
        assert(bc_stat(0,19)==1 && bc_stat(0,20)==2 && bc_stat(0,16)==2);
        assert(bc_stat(0,21)==CASE(capacity));
        int mismatch=!CASE(capacity) && !CASE(both);
        assert(bc_stat(0,5)==(U)mismatch);
        assert(bc_stat(0,7)==(mismatch?16:0));
        assert(!bc_check(0,p,1));
        return 0;
    }
    int result=bc_check(0,p,CASE(group)?2:1);
    if(shadow) {assert(result && !bc_compare(0,0,pts,1,0) && bc_stat(0,5)==1);}
    else if(CASE(valid)){
        assert(result && bc_check(0,p,1));
        bc_close();
        assert(!bc_register(0,2,1,1,1,now));
        assert(!bc_stat(0,7));
        assert(!bc_check(0,p,1));
    } else assert(!result && bc_stat(0,7));
    return 0;
}
