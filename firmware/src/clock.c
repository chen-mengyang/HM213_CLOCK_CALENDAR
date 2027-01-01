#include "clock.h"
#include "dates.inc"

// DA14585's 27-bit BLE timebase runs in 625 us slots. Reschedule from the
// original phase on every minute, so redraw and callback latency do not add up.
#define ELAPSED(now, then) (((now) - (then)) & 0x07ffffffu)
enum { SECOND = 1600, MINUTE = 60 * SECOND, TICK = 16 };

static unsigned month_days(unsigned y, unsigned m) {
    static const uint8_t lengths[12] = {31,28,31,30,31,30,31,31,30,31,30,31};
    return lengths[m-1] + (m == 2 && y % 4 == 0); // supported years only
}

static void calendar(Calendar *c) {
    uint16_t days = 326 + c->day - 1; // 2024-02-10 to 2025-01-01
    for (unsigned y=2025; y<c->year; ++y) days += 365 + (y%4 == 0);
    for (unsigned m=1; m<c->month; ++m) days += month_days(c->year,m);
    c->serial = days;
    c->weekday = (days + 6) % 7;
    // Last sentinel is lunar New Year 2052, after every supported date.
    unsigned i = 0;
    while (first_day[i+1] <= days) ++i;
    c->leap = moon[i] >> 4;
    c->lunar_month = moon[i] & 15;
    c->lunar_day = days - first_day[i] + 1;
    do { ++i; } while (moon[i] != 1);
    c->until_spring = first_day[i] - days;
    unsigned t = 2*(c->month-1) + (c->day>15);
    c->term = terms[c->year-2025][t] == c->day ? t+1 : 0;
    // A countdown to Spring Festival takes priority within the last 99 days.
    if (c->until_spring >= 100) {
        unsigned remain = 0;
        if (terms[c->year-2025][t] <= c->day) {
            ++t;
            if (!(t&1)) remain = month_days(c->year,c->month);
        }
        if (t < 24) {
            c->next_term = t+1;
            c->until_term = remain + terms[c->year-2025][t] - c->day;
        }
    }
}

bool clock_set(Clock *dst, const uint8_t *p, unsigned n, uint32_t slot) {
    if (!p || n != 12 || p[0] != 0x91) return false;
    unsigned y = p[1] | (p[2] << 8);
    if (y<2025 || y>2051 || p[3]>11 || !p[4] || p[4]>month_days(y,p[3]+1) ||
        p[5]>23 || p[6]>59 || p[7]>59 || p[8]>6 ||
        p[9]<4 || p[9]>31 || (p[10]&127)>11 || !p[11] || p[11]>30) return false;
    // Do not trust the phone's weekday or lunar calculation after validation.
    Calendar c = {.year=y, .month=p[3]+1, .day=p[4],
                  .hour=p[5], .minute=p[6], .second=p[7]};
    calendar(&c);
    *dst = (Clock){.date=c, .slot=slot, .valid=true};
    return true;
}

bool clock_update(Clock *s, uint32_t slot) {
    if (!s->valid) return false;
    unsigned seconds = ELAPSED(slot,s->slot) / SECOND;
    s->slot = (s->slot + seconds*SECOND) & 0x07ffffffu;
    Calendar *c = &s->date;
    unsigned total = seconds + c->second;
    c->second = total % 60;
    unsigned n = total / 60;
    if (!n) return false;
    s->minutes += n;
    unsigned minute = c->hour*60u + c->minute + n;
    c->hour = minute / 60 % 24;
    c->minute = minute % 60;
    if (minute >= 1440) { // entire counter wrap takes less than a day
        if (++c->day > month_days(c->year,c->month)) {
            c->day=1;
            if (++c->month > 12) { c->month=1; ++c->year; }
        }
        if (c->year > 2051) s->valid=false;
        else calendar(c);
    }
    return true;
}

// Delay in SDK 10 ms units. Use a short retry if called just after rollover.
unsigned clock_delay(const Clock *s, uint32_t slot) {
    uint32_t left = MINUTE - s->date.second*SECOND;
    uint32_t delta = ELAPSED(slot,s->slot);
    return delta >= left ? 1 : (left - delta + TICK-1) / TICK;
}

void clock_snapshot(const Clock *s, uint8_t out[13]) {
    // A valid FF01 record is required even before the first 0x91. The panel
    // displays the pairing instructions until the first successful sync.
    static const Calendar initial = {.year=2025, .month=1, .day=1};
    const Calendar *c = s->valid ? &s->date : &initial;
    out[0]=c->year; out[1]=c->year>>8; out[2]=c->month-1; out[3]=c->day;
    out[4]=c->hour; out[5]=c->minute; out[6]=c->second;
    for (unsigned i=0;i<4;i++) out[7+i] = s->valid ? s->minutes >> (8*i) : 0;
    out[11]=out[12]=0; // no persistent oscillator trim
}
