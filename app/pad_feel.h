// SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception
/* app/pad_feel.h — the pads' PAD THRESHOLD, PAD SENSITIVITY and PAD CURVE (tabby-v1.8; docs/CONTROL-MAP.md 20.14) */
#ifndef PAD_FEEL_H
#define PAD_FEEL_H
#include <stdint.h>

enum { PAD_CURVE_LINEAR, PAD_CURVE_LOG, PAD_CURVE_EXP, PAD_CURVE_S, PAD_CURVE_FIXED, PAD_CURVES };
/* The defaults are what the pads did before these settings existed: EXP is the stock velocity table itself. */
enum { PAD_THRESHOLD_DEFAULT = 26, PAD_SENSITIVITY_DEFAULT = 50, PAD_CURVE_DEFAULT = PAD_CURVE_EXP, PAD_FIXED_DEFAULT = 100 };
/* the levels the pad scan uses (app/board/scan.c), on the sensor's 10-bit scale: a press must pass `level`, a slow press
 * must reach `slow` to sound; 300 and 512 by default */
extern volatile uint16_t smk37_pad_level, smk37_pad_slow;
unsigned smk37_pad_velocity(unsigned peak);              /* a pad's 10-bit peak -> MIDI velocity 1..127; noted as the last press */
unsigned pad_feel_velocity(unsigned peak);               /* the same, not noted (tests, the curve tables) */
unsigned pad_feel_last(unsigned *velocity);              /* the last press's peak (0: none yet) and its velocity */
unsigned pad_feel_get(unsigned which);                    /* 0 threshold 1..100, 1 sensitivity 1..100, 2 curve, 3 fixed 1..127 */
int pad_feel_edit(unsigned which, int delta);             /* 1 when the value changed */
void pad_feel_read(uint8_t out[4]);                       /* the four values, for the device settings */
int pad_feel_apply(const uint8_t in[4]);                  /* refused (-1) when one is out of range; nothing is changed then */
unsigned pad_feel_threshold_level(unsigned threshold);    /* PAD THRESHOLD -> the sensor level a press must pass */
unsigned pad_feel_full_level(unsigned sensitivity);       /* PAD SENSITIVITY -> the peak that gives velocity 127 (EXP, LINEAR) */
#endif
