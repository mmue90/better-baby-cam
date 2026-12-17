// SPDX-License-Identifier: GPL-3.0-or-later
#define _POSIX_C_SOURCE 200809L
#include "babycam_audio.h"
#include <alsa/asoundlib.h>
#include <errno.h>
#undef NDEBUG
#include <assert.h>

static int reads, mode;
snd_pcm_sframes_t __wrap_snd_pcm_readi(snd_pcm_t *pcm, void *data, snd_pcm_uframes_t n) {
    (void)pcm;
    if (mode == 1) return -EPIPE;
    if (!reads++) return -EAGAIN;
    assert(n == 960 || n == 480);
    int32_t *p = data;
    for (int i=0; i<480; i++) {
        p[2*i] = reads;
        p[2*i+1] = -reads;
    }
    return 480;
}
int __wrap_snd_pcm_wait(snd_pcm_t *pcm, int timeout) {
    (void)pcm;
    assert(timeout == 50);
    return 1;
}
int __wrap_snd_pcm_htimestamp(snd_pcm_t *pcm, snd_pcm_uframes_t *avail, snd_htimestamp_t *t) {
    (void)pcm;
    *avail = mode == 2 ? 3840 : 0;
    assert(!clock_gettime(CLOCK_MONOTONIC, t));
    if (mode == 3) t->tv_sec++;
    return 0;
}
snd_pcm_state_t __wrap_snd_pcm_state(snd_pcm_t *pcm) {
    (void)pcm;
    return mode == 4 ? SND_PCM_STATE_XRUN : SND_PCM_STATE_RUNNING;
}
int main(void) {
    BcPcm pcm = {0};
    for (unsigned ch=0; ch<2; ch++) {
        reads=0;
        assert(!bc_audio_read(&reads, ch, 3840, &pcm));
        assert(pcm.mono[0]==(ch?-2:2) && pcm.mono[959]==(ch?-3:3));
        assert(pcm.received-pcm.capture>=BC_FRAME_NS);
    }
    for (mode=1; mode<=4; mode++) {
        reads=0;
        assert(bc_audio_read(&reads, 0, 3840, &pcm)<0);
    }
    assert(bc_audio_read(&reads, 2, 3840, &pcm)<0);
}
