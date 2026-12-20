// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>
void bc_av_disable(void);
void bc_av_enable(void);
void bc_av_pcm(uint64_t capture, uint64_t received, uint64_t avail);
void bc_av_rtp(unsigned kind, uint64_t pts, uint32_t ssrc, uint32_t ticks);
uint64_t bc_av_watch(void *pad);
int bc_av_copy(unsigned index, int64_t *out);
int bc_av_cname(void);
void bc_av_opus(uint64_t capture, uint64_t received, uint64_t pts);
void bc_av_counts(uint64_t *out);
int bc_av_session(void *bin, unsigned index);
void bc_av_session_counts(uint64_t *out);
int bc_av_gap(unsigned kind, unsigned index, uint64_t *out);
