#pragma once
#include <stdint.h>
#include <stdbool.h>

// Local wall clock. All month/day numbers here are 1-based, Sunday = 0.
typedef struct {
    uint16_t year, serial;
    uint8_t month, day, weekday, hour, minute, second;
    uint8_t lunar_month, lunar_day, leap, term; // term = 1..24, 0 if none
    uint16_t until_spring;
    uint8_t next_term, until_term;
} Calendar;

typedef struct {
    Calendar date;
    uint32_t slot, minutes;
    bool valid;
} Clock;

bool clock_set(Clock *dst, const uint8_t *packet, unsigned len, uint32_t slot);
bool clock_update(Clock *clock, uint32_t slot);
unsigned clock_delay(const Clock *clock, uint32_t slot);
void clock_snapshot(const Clock *clock, uint8_t out[13]);
