// SPDX-License-Identifier: GPL-3.0-or-later
#define _POSIX_C_SOURCE 200809L
#include "babycam_audio.h"
#include <pthread.h>
#include <time.h>
#undef NDEBUG
#include <assert.h>

static void *consumer(void *arg) {
    BcPcm pcm;
    assert(bc_pcm_take(arg, &pcm, 500000000) == 0);
    return NULL;
}

int main(void) {
    BcPcm block = {.capture=10, .received=20}, out;
    BcQueue *q = bc_pcm_new(1, 2);
    assert(q && !bc_pcm_offer(q, 1, 1, &block));
    assert(!bc_pcm_offer(q, 2, 2, &block));
    assert(!bc_pcm_take(q, &out, 1000000));
    for (unsigned i=0; i<128; i++) {
        block.index = (i+5)*BC_FRAMES;
        block.mono[959] = -(int)i;
        assert(bc_pcm_offer(q, 1, 2, &block));
        block.mono[959] = 100;
        assert(bc_pcm_take(q, &out, 0) == 1);
        assert(out.index == block.index && out.mono[959] == -(int)i);
    }
    assert(!bc_pcm_offer(q, 1, 2, &block) && bc_pcm_stat(q, 1)==1);
    bc_pcm_free(q);
    q = bc_pcm_new(3, 4);
    for (int i=0; i<=BC_DEPTH; i++) {
        block.index = i*BC_FRAMES;
        assert(bc_pcm_offer(q, 3, 4, &block) == (i<BC_DEPTH));
    }
    assert(bc_pcm_stat(q, 1)==2 && bc_pcm_stat(q, 2)==BC_DEPTH);
    assert(!bc_pcm_take(q, &out, 0));
    bc_pcm_free(q);
    q = bc_pcm_new(5, 6);
    pthread_t thread;
    assert(!pthread_create(&thread, NULL, consumer, q));
    nanosleep(&(struct timespec){.tv_nsec=1000000}, NULL);
    bc_pcm_close(q);
    assert(!pthread_join(thread, NULL));
    assert(!bc_pcm_offer(q, 5, 6, &block));
    assert(bc_pcm_stat(q, 0));
    bc_pcm_free(q);
}
