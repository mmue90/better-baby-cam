// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>

enum { BC_FRAMES = 960, BC_DEPTH = 4, BC_PACKET = 4096 };
#define BC_FRAME_NS UINT64_C(20000000)
typedef struct {
    uint64_t index, capture, received;
    int32_t mono[BC_FRAMES];
} BcPcm;
typedef struct {
    uint64_t pts, duration, size;
    unsigned char data[BC_PACKET];
} BcPacket;
typedef struct BcQueue BcQueue;

BcQueue *bc_pcm_new(uint64_t source, uint64_t generation);
void bc_pcm_close(BcQueue *q);
void bc_pcm_free(BcQueue *q);
int bc_pcm_offer(BcQueue *q, uint64_t source, uint64_t generation, const BcPcm *block);
int bc_pcm_take(BcQueue *q, BcPcm *block, uint64_t timeout_ns);
uint64_t bc_pcm_stat(BcQueue *q, unsigned field);
int bc_audio_read(void *handle, unsigned channel, uint64_t capacity, BcPcm *pcm);
int bc_opus_push(void *src, void *bus, const BcPcm *pcm, uint64_t origin, uint64_t *level);
int bc_opus_pull(void *sink, void *bus, BcPacket *packet, uint64_t timeout_ns);
int bc_audio_submit(void *src, const unsigned char *data, uint64_t size, uint64_t pts);
int bc_audio_open(const char *device, uint64_t capacity, void **out);
int bc_audio_close(void *handle);
