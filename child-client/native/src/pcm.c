// SPDX-License-Identifier: GPL-3.0-or-later
#define _POSIX_C_SOURCE 200809L
#include "babycam_audio.h"
#include <errno.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

struct BcQueue {
    pthread_mutex_t lock;
    pthread_cond_t ready;
    uint64_t source, generation, next, offered, taken;
    unsigned count, head, peak, closed, fault;
    BcPcm slots[BC_DEPTH];
};

BcQueue *bc_pcm_new(uint64_t source, uint64_t generation) {
    if (!source || !generation) return NULL;
    BcQueue *q = calloc(1, sizeof(*q));
    if (!q) return NULL;
    q->source = source;
    q->generation = generation;
    pthread_condattr_t attr;
    if (pthread_mutex_init(&q->lock, NULL)) goto release;
    if (pthread_condattr_init(&attr)) goto unlock;
    int error = pthread_condattr_setclock(&attr, CLOCK_MONOTONIC) ||
                pthread_cond_init(&q->ready, &attr);
    pthread_condattr_destroy(&attr);
    if (!error) return q;
unlock:
    pthread_mutex_destroy(&q->lock);
release:
    free(q);
    return NULL;
}

// Nie auf freien Platz warten. Ein Fehler verriegelt diese Generation.
static void clear_locked(BcQueue *q) {
    q->count = 0;
    memset(q->slots, 0, sizeof(q->slots));
    pthread_cond_broadcast(&q->ready);
}

int bc_pcm_offer(BcQueue *q, uint64_t source, uint64_t generation, const BcPcm *block) {
    if (!q || !block || source != q->source || generation != q->generation) return 0;
    pthread_mutex_lock(&q->lock);
    int ok = 0;
    if (q->closed || q->fault) goto out;
    if (block->index % BC_FRAMES || block->index > INT64_MAX / BC_FRAME_NS * BC_FRAMES ||
        !block->capture || block->capture > block->received || block->received > INT64_MAX ||
        (q->offered && block->index != q->next)) q->fault = 1;
    else if (q->count == BC_DEPTH) q->fault = 2;
    if (q->fault) {
        clear_locked(q);
        goto out;
    }
    q->slots[(q->head + q->count) % BC_DEPTH] = *block;
    q->next = block->index + BC_FRAMES;
    q->offered++;
    if (++q->count > q->peak) q->peak = q->count;
    pthread_cond_signal(&q->ready);
    ok = 1;
out:
    pthread_mutex_unlock(&q->lock);
    return ok;
}

int bc_pcm_take(BcQueue *q, BcPcm *block, uint64_t timeout_ns) {
    if (!q || !block || timeout_ns > 1000000000) return -1;
    struct timespec until;
    if (clock_gettime(CLOCK_MONOTONIC, &until)) return -1;
    uint64_t ns = until.tv_nsec + timeout_ns;
    until.tv_sec += ns / 1000000000;
    until.tv_nsec = ns % 1000000000;
    int result = 0;
    pthread_mutex_lock(&q->lock);
    while (timeout_ns && !q->closed && !q->fault && !q->count) {
        int error = pthread_cond_timedwait(&q->ready, &q->lock, &until);
        if (error == ETIMEDOUT) break;
        if (error) { result = -1; break; }
    }
    if (!q->closed && !q->fault && q->count) {
        *block = q->slots[q->head];
        memset(&q->slots[q->head], 0, sizeof(*block));
        q->head = (q->head + 1) % BC_DEPTH;
        q->count--;
        q->taken++;
        result = 1;
    }
    pthread_mutex_unlock(&q->lock);
    return result;
}

uint64_t bc_pcm_stat(BcQueue *q, unsigned field) {
    pthread_mutex_lock(&q->lock);
    uint64_t values[] = {q->closed, q->fault, q->peak, q->offered, q->taken};
    uint64_t value = field < 5 ? values[field] : 0;
    pthread_mutex_unlock(&q->lock);
    return value;
}

void bc_pcm_close(BcQueue *q) {
    pthread_mutex_lock(&q->lock);
    q->closed = 1;
    clear_locked(q);
    pthread_mutex_unlock(&q->lock);
}

// Erst nach der letzten Referenz, niemals parallel zu offer/take.
void bc_pcm_free(BcQueue *q) {
    if (!q) return;
    bc_pcm_close(q);
    pthread_cond_destroy(&q->ready);
    pthread_mutex_destroy(&q->lock);
    free(q);
}
