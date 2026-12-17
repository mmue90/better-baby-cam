// SPDX-License-Identifier: GPL-3.0-or-later
#define _POSIX_C_SOURCE 200809L
#ifdef BC_AV_TRACE
#include "av_trace.h"
#endif
#include "babycam_audio.h"
#include <alsa/asoundlib.h>
#include <errno.h>
#include <time.h>

#define SECOND UINT64_C(1000000000)
static uint64_t clock_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return 0;
    return (uint64_t)t.tv_sec * SECOND + t.tv_nsec;
}

// Nur vom Aufnahmethread aufrufen. Gerätename zuvor wie im Python-Pfad prüfen.
int bc_audio_open(const char *device, uint64_t capacity, void **out) {
    if (!device || !out || (capacity != 3840 && capacity != 7680 && capacity != 11520))
        return -EINVAL;
    *out = NULL;
    snd_pcm_t *pcm = NULL;
    snd_pcm_hw_params_t *hw = NULL;
    snd_pcm_sw_params_t *sw = NULL;
    snd_pcm_uframes_t buffer, period;
    int rc = snd_pcm_open(&pcm, device, SND_PCM_STREAM_CAPTURE, SND_PCM_NONBLOCK);
    if (rc < 0) return rc;
#define CHECK(call) do { rc = (call); if (rc < 0) goto done; } while (0)
    CHECK(snd_pcm_hw_params_malloc(&hw));
    CHECK(snd_pcm_hw_params_any(pcm, hw));
    CHECK(snd_pcm_hw_params_set_access(pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED));
    CHECK(snd_pcm_hw_params_set_format(pcm, hw, SND_PCM_FORMAT_S32_LE));
    CHECK(snd_pcm_hw_params_set_channels(pcm, hw, 2));
    CHECK(snd_pcm_hw_params_set_rate(pcm, hw, 48000, 0));
    CHECK(snd_pcm_hw_params_set_period_size(pcm, hw, BC_FRAMES, 0));
    CHECK(snd_pcm_hw_params_set_buffer_size(pcm, hw, capacity));
    CHECK(snd_pcm_hw_params(pcm, hw));
    CHECK(snd_pcm_get_params(pcm, &buffer, &period));
    if (buffer != capacity || period != BC_FRAMES) { rc = -EINVAL; goto done; }
    CHECK(snd_pcm_sw_params_malloc(&sw));
    CHECK(snd_pcm_sw_params_current(pcm, sw));
    CHECK(snd_pcm_sw_params_set_tstamp_mode(pcm, sw, SND_PCM_TSTAMP_ENABLE));
    CHECK(snd_pcm_sw_params_set_tstamp_type(pcm, sw, SND_PCM_TSTAMP_TYPE_MONOTONIC));
    CHECK(snd_pcm_sw_params_set_avail_min(pcm, sw, BC_FRAMES));
    CHECK(snd_pcm_sw_params(pcm, sw));
    CHECK(snd_pcm_prepare(pcm));
    CHECK(snd_pcm_start(pcm));
#undef CHECK
    *out = pcm;
done:
    if (sw) snd_pcm_sw_params_free(sw);
    if (hw) snd_pcm_hw_params_free(hw);
    if (rc < 0 && snd_pcm_close(pcm) < 0) return -EIO;
    return rc;
}

int bc_audio_close(void *handle) {
    if (!handle) return -EINVAL;
    int rc = snd_pcm_drop(handle);
    int closed = snd_pcm_close(handle);
    return closed < 0 ? closed : rc;
}

int bc_audio_read(void *handle, unsigned channel, uint64_t capacity, BcPcm *pcm) {
    if (!handle || !pcm || channel > 1 || capacity < BC_FRAMES || capacity > 11520)
        return -EINVAL;
    int32_t stereo[BC_FRAMES][2];
    unsigned used = 0;
    uint64_t start = clock_ns();
    if (!start) return -EIO;
    while (used < BC_FRAMES) {
        if (clock_ns() - start >= SECOND) return -ETIMEDOUT;
        snd_pcm_sframes_t n = snd_pcm_readi(handle, stereo + used, BC_FRAMES - used);
        if (!n || n == -EAGAIN) {
            int rc = snd_pcm_wait(handle, 50);
            if (rc < 0) return rc;
            continue;
        }
        if (n < 0) return (int)n;
        if ((unsigned long)n > BC_FRAMES - used) return -EIO;
        used += n;
    }
    snd_pcm_uframes_t avail;
    snd_htimestamp_t stamp;
    int rc = snd_pcm_htimestamp(handle, &avail, &stamp);
    if (rc < 0) return rc;
    uint64_t received = clock_ns();
    snd_pcm_state_t state = snd_pcm_state(handle);
    if (state == SND_PCM_STATE_XRUN) return -EPIPE;
    if (state != SND_PCM_STATE_RUNNING || avail >= capacity || stamp.tv_sec < 0 ||
        stamp.tv_nsec < 0 || stamp.tv_nsec >= 1000000000L) return -EIO;
    uint64_t status = (uint64_t)stamp.tv_sec * SECOND + stamp.tv_nsec;
    uint64_t offset = (avail + BC_FRAMES) * SECOND / 48000;
    if (status <= offset || status > received ||
        received - status > capacity * SECOND / 48000 + 100000000) return -ERANGE;
    pcm->received = received;
    pcm->capture = status - offset;
#ifdef BC_AV_TRACE
    bc_av_pcm(pcm->capture, received, avail);
#endif
    for (unsigned i = 0; i < BC_FRAMES; i++) pcm->mono[i] = stereo[i][channel];
    return 0;
}
