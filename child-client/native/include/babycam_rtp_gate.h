// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>
typedef uint64_t U;
typedef struct { U pts; unsigned version, payload, marker; } Packet;
int bc_init(U shadow,U age);
int bc_event_begin(U age);
int bc_probe_hold(void);
void bc_probe_release(void);
int bc_open(U floor,U started,U expires,U deadline);
int bc_renew(U expires);
int bc_grant(U k,U epoch,U source,U generation,U until);
int bc_queue(U k,U earliest);
int bc_register(U k,U pts,U epoch,U source,U generation,U earliest);
int bc_check(U k,const Packet *p,U n);
int bc_compare(U k,U python,const U *pts,U n,U capacity_check);
void bc_capacity_close(U k);
void bc_close(void);
U bc_stat(U k,U field);
U bc_attach(void *pad,U k);
