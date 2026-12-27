// SPDX-License-Identifier: GPL-3.0-or-later
// Aufrufer serialisiert alle Zugriffe mit der Sitzungssperre.
// Unveränderliche Python-Bytes bleiben im zugehörigen Slot referenziert.
// Keine Kopie und kein Zugriff auf den Speicher nach Freigabe des Slots.
#include <stdint.h>
#include <stdlib.h>

typedef uint64_t U;
typedef struct { U earliest, bytes; const void *payload; } Entry;
typedef struct {
    Entry slots[16];
    U audio, head, size, bytes, valid, seq, pts, capture;
    U accepted, consumed, rejected, high, max_bytes, max_age, last_offer, last_take;
} Queue;

const char *bc_build(void) { return "I4.6.12-1"; }

Queue *bc_encoded_new(U audio) {
    if(audio>1) return NULL;
    Queue *q=calloc(1,sizeof *q);
    if(q) q->audio=audio;
    return q;
}

void bc_encoded_free(Queue *q) { free(q); }

void bc_encoded_clear(Queue *q) {
    for(unsigned i=0;i<16;i++) q->slots[i]=(Entry){0};
    q->head=q->size=q->bytes=q->valid=0;
}

static int reject(Queue *q,int reason) {
    q->rejected++;
    return reason;
}

// Ergebnis ist ein Slot oder eine feste Fehlernummer.
int bc_encoded_offer(Queue *q,const void *payload,U bytes,U seq,U pts,U capture,
                     U earliest,U received,U now,U floor,U key) {
    U capacity=q->audio?16:8, limit=q->audio?32768:4194304;
    if(!payload || !bytes || bytes>(q->audio?4096:4194304)) return reject(q,-1);
    if(earliest<floor) return reject(q,-2);
    if(earliest>capture || capture>received || received>now) return reject(q,-3);
    U age=now-earliest;
    if(age>q->max_age) q->max_age=age;
    if(age>500000000) return reject(q,-4);
    if(q->valid && (seq!=q->seq+1 || pts<=q->pts ||
       pts-q->pts>(q->audio?40000000:120000000) || capture<=q->capture))
        return reject(q,-5);
    if(!q->valid && !q->audio && !key) return reject(q,-6);
    if(q->size>=capacity || bytes>limit-q->bytes) return reject(q,-7);
    U index=(q->head+q->size)%capacity;
    q->slots[index]=(Entry){earliest,bytes,payload};
    q->size++;
    q->bytes+=bytes;
    if(q->size>q->high) q->high=q->size;
    if(q->bytes>q->max_bytes) q->max_bytes=q->bytes;
    q->valid=1;
    q->seq=seq;
    q->pts=pts;
    q->capture=capture;
    q->accepted++;
    q->last_offer=now;
    return (int)index;
}

int bc_encoded_take(Queue *q,U now) {
    if(!q->size) return -1;
    U index=q->head;
    Entry item=q->slots[index];
    if(now<item.earliest || now-item.earliest>500000000) return reject(q,-4);
    q->bytes-=item.bytes;
    q->slots[index]=(Entry){0};
    q->head=(index+1)%(q->audio?16:8);
    q->size--;
    q->consumed++;
    q->last_take=now;
    return (int)index;
}

U bc_encoded_stat(Queue *q,U field) {
    U values[]={q->size,q->size?q->slots[q->head].earliest:0,q->accepted,q->consumed,
                q->rejected,q->high,q->max_bytes,q->max_age,q->last_offer,q->last_take};
    return field<sizeof values/sizeof values[0]?values[field]:0;
}
