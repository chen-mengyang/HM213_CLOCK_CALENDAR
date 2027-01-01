#pragma once
#include "clock.h"

#define FRAME_BYTES (212*13)
extern uint8_t frame[FRAME_BYTES];
void draw_clock(const Calendar *date, unsigned millivolts, int celsius);
void draw_start(const char *name);
