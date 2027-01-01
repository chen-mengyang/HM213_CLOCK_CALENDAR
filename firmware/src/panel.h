#pragma once
#include <stdbool.h>
#include <stdint.h>

// Call from GPIO_reservations and periph_init respectively. The application
// owns Flash CS (P0_3) and must keep it high while the display uses the bus.
void panel_reserve(void);
void panel_pads(void);

// 104 x 212, 13 bytes per native row, white = 1. For a 212 x 104 landscape
// pixel (x,y), use byte (211-x)*13 + y/8 and bit 0x80 >> (y&7).
// true = accepted. Do not change frame until panel_busy() becomes false.
bool panel_draw(const uint8_t *frame, bool full);
bool panel_busy(void);
bool panel_ok(void);          // Completed BUSY cycle, not optical verification.
int panel_temperature(void); // Most recent sample in degrees C, -128 if unknown.
