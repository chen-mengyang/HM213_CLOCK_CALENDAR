// HINK-E0213A41-FPC, monochrome. See IL3897 and SSD1675B data sheets
// sections 7-9 (commands, gate addressing and power-on sequence).
// Full updates use the glass manufacturer's OTP. The differential waveform
// is volatile, and does not change the factory rails, VCOM or gate timing.
#include "panel.h"
#include "app_easy_timer.h"
#include "arch_api.h"
#include "gpio.h"
#include <string.h>

#if HM213_PADS == 6
enum { BUSY_PIN = 0x20, RESET_PIN = 0x07, DC_PIN = 0x05,
       CLOCK_PIN = 0x00, DATA_PIN = 0x06 };
#elif HM213_PADS == 5
enum { BUSY_PIN = 0x11, RESET_PIN = 0x10, DC_PIN = 0x07,
       CLOCK_PIN = 0x01, DATA_PIN = 0x20 };
#else
#error "Select the confirmed PCB wiring with HM213_PADS=5 or HM213_PADS=6"
#endif
enum { CS_PIN = 0x21, POWER_PIN = 0x23 };
#define PORT_OF(p) ((GPIO_PORT)((p) >> 4))
#define BIT_OF(p)  ((GPIO_PIN)((p) & 15))
#define CLAIM(p) RESERVE_GPIO(p, PORT_OF(p), BIT_OF(p), PID_GPIO)

void panel_reserve(void)
{
    CLAIM(CS_PIN);
    CLAIM(POWER_PIN);
    CLAIM(BUSY_PIN);
    CLAIM(RESET_PIN);
    CLAIM(DC_PIN);
    CLAIM(CLOCK_PIN);
    CLAIM(DATA_PIN);
}

enum { ROWS = 212, STRIDE = 13, FRAME_BYTES = STRIDE * ROWS };

enum stage { OFF, POWER_UP, RESET_WAIT, INIT, SAMPLE, UPLOAD, DRIVE, DOWN };
static struct {
    enum stage stage;
    const uint8_t *frame;
    uint8_t last[FRAME_BYTES];
    unsigned sent, attempts, groups;
    int temperature;
    bool seen_busy, ok, sampled, probed, partial, sending_old;
} job;

static void set_pin(unsigned p, bool value)
{
    if (value) GPIO_SetActive(PORT_OF(p), BIT_OF(p));
    else GPIO_SetInactive(PORT_OF(p), BIT_OF(p));
}

static void output(unsigned p, bool value)
{
    GPIO_ConfigurePin(PORT_OF(p), BIT_OF(p), OUTPUT, PID_GPIO, value);
}

// A wake between timers must preserve the panel rail and reset level. No
// timer yields with CS asserted. Leave SWD and the Flash select untouched.
void panel_pads(void)
{
    bool active = job.stage != OFF;
    GPIO_ConfigurePin(PORT_OF(BUSY_PIN), BIT_OF(BUSY_PIN), INPUT_PULLDOWN,
                      PID_GPIO, false);
    output(CS_PIN, true);
    output(RESET_PIN, active && job.stage != POWER_UP);
    output(CLOCK_PIN, false);
    output(DATA_PIN, false);
    output(DC_PIN, false);
    output(POWER_PIN, active);
}

static bool busy_pin(void)
{
    return GPIO_GetPinStatus(PORT_OF(BUSY_PIN), BIT_OF(BUSY_PIN));
}

// Only the selected data and clock bits are written. Interrupts stay on.
static inline void shift_out(uint8_t byte)
{
    const unsigned clk = 1u << BIT_OF(CLOCK_PIN);
    const unsigned din = 1u << BIT_OF(DATA_PIN);
    for (unsigned mask = 128; mask; mask >>= 1) {
        SetWord16(P0_RESET_DATA_REG, clk);
#if HM213_PADS == 6
        SetWord16((byte & mask) ? P0_SET_DATA_REG : P0_RESET_DATA_REG, din);
#else
        SetWord16((byte & mask) ? P2_SET_DATA_REG : P2_RESET_DATA_REG, din);
#endif
        SetWord16(P0_SET_DATA_REG, clk);
    }
}

static void send_bytes(bool data, const uint8_t *src, unsigned length)
{
    set_pin(DC_PIN, data);
    set_pin(CS_PIN, false);
    while (length--) shift_out(*src++);
    set_pin(CS_PIN, true);
    set_pin(CLOCK_PIN, false);
}

static void command(uint8_t opcode)
{
    send_bytes(false, &opcode, 1);
}

#define WRITE_REG(reg, ...) do { \
    const uint8_t payload[] = { __VA_ARGS__ }; \
    command(reg); \
    send_bytes(true, payload, sizeof payload); \
} while (0)

static void activate(uint8_t mode)
{
    WRITE_REG(0x22, mode);
    command(0x20);
}

// SDI is bidirectional on these tags. Release it for the entire reply.
static void read_register(uint8_t op, GPIO_PUPD pull, uint8_t *dest, unsigned length)
{
    set_pin(DC_PIN, false);
    set_pin(CS_PIN, false);
    shift_out(op);
    GPIO_ConfigurePin(PORT_OF(DATA_PIN), BIT_OF(DATA_PIN), pull, PID_GPIO, false);
    set_pin(DC_PIN, true);
    while (length--) {
        unsigned byte = 0;
        for (unsigned i = 0; i < 8; ++i) {
            set_pin(CLOCK_PIN, false);
            set_pin(CLOCK_PIN, true);
            byte = (byte << 1) | GPIO_GetPinStatus(PORT_OF(DATA_PIN), BIT_OF(DATA_PIN));
        }
        *dest++ = byte;
    }
    set_pin(CS_PIN, true);
    set_pin(CLOCK_PIN, false);
    output(DATA_PIN, false);
}

static unsigned read_sensor(GPIO_PUPD pull)
{
    uint8_t data[2];
    read_register(0x1b, pull, data, sizeof data);
    return (data[0] << 4) | (data[1] >> 4);
}

static int sample_temperature(void)
{
    unsigned raw = read_sensor(INPUT_PULLDOWN);
    if (raw != read_sensor(INPUT_PULLUP) || raw == 0xfff) return -128;
    int sixteenths = (int)raw;
    if (raw & 0x800) sixteenths -= 4096;
    if (sixteenths < -25 * 16 || sixteenths > 50 * 16) return -128;
    return (sixteenths + (sixteenths < 0 ? -8 : 8)) / 16;
}

// 0x33 is an empirical readback on A41 tags, not a universal ID command.
// Test volatile memory only, while HV is off, before loading the factory
// settings. A floating line or a truncated/mixed reply must fail closed.
enum probe_result { PROBE_UNKNOWN, PROBE_70, PROBE_100, PROBE_70_REGS };
static enum probe_result probe_groups(GPIO_PUPD pull, unsigned seed)
{
    // Leave all five voltage tables zero in *both* layouts. Put the
    // signature only where both ICs store timing, never drive this pattern.
    uint8_t marker[100] = {0}, reply[101];
    for (unsigned i = 50; i < sizeof marker; ++i)
        marker[i] = 1 + ((i + seed) & 7);
    command(0x32);
    send_bytes(true, marker, sizeof marker);
    read_register(0x33, pull, reply, sizeof reply);
    unsigned offset = reply[50] == marker[50] ? 0 : 1;
    if (memcmp(reply + offset, marker, 70)) return PROBE_UNKNOWN;
    if (!memcmp(reply + offset + 70, marker + 70, 30)) return PROBE_100;
#if HM213_PADS == 6
    // Before 0xb1 this six-pad panel returns the 70-byte LUT followed
    // by six register values and repeated status bytes. Never write
    // these values. Require both pulls to identify the same response.
    static const uint8_t regs[] = {0x19, 0x41, 0xa8, 0x32, 0x30, 0x0a};
    if (!offset && !memcmp(reply + 70, regs, sizeof regs)) {
        for (unsigned i = 70 + sizeof regs; i < sizeof reply; ++i)
            if (reply[i] != 0x21) return PROBE_UNKNOWN;
        return PROBE_70_REGS;
    }
#endif
    uint8_t tail = reply[offset + 70];
    if (tail != 0 && tail != 0xff) return PROBE_UNKNOWN;
    for (unsigned i = 71; i < 100; ++i)
        if (reply[offset + i] != tail) return PROBE_UNKNOWN;
    return PROBE_70;
}

static void differential_waveform(void)
{
    // IL3897 / SSD1675B sections 6.6-6.7. The two RAM bits are old:new.
    // 00 and 11 are unchanged. Opposite transitions get equal durations
    // at opposite polarities. All repeat counts and VCOM offsets are zero.
    unsigned g = job.groups;
    uint8_t lut[100] = {0};
    lut[g] = 0x80;             // 01 black to white, VSL in phase A
    lut[2*g] = 0x40;           // 10 white to black, VSH1 in phase A
    lut[5*g] = 10;             // ten native frames, one group
    command(0x32);
    send_bytes(true, lut, g*10);
}

static void setup(void)
{
    // IL3897 initial analog/digital controls per section 9.1. Both A41
    // wirings use the same SPI commands. R2F is not a reliable part ID.
    WRITE_REG(0x74, 0x54);
    WRITE_REG(0x7e, 0x3b);
#if HM213_PADS == 6
    // Same power-up sequence as the six-pad RAM readback build.
    WRITE_REG(0x2b, 0x04, 0x63);
    WRITE_REG(0x0c, 0x8b, 0x9c, 0x96, 0x0f);
#endif
    if (job.partial && !job.probed) {
        enum probe_result result = probe_groups(INPUT_PULLDOWN, 1);
        if (result != PROBE_UNKNOWN && probe_groups(INPUT_PULLUP, 5) == result)
            job.groups = result == PROBE_100 ? 10 : 7;
        job.probed = true;
    }
    job.partial = job.partial && job.groups;
    WRITE_REG(0x01, ROWS - 1, 0, 0);
    WRITE_REG(0x0f, 0, 0);
    WRITE_REG(0x11, 3);                 // increasing X, then increasing Y
    WRITE_REG(0x44, 0, STRIDE - 1);
    WRITE_REG(0x45, 0, 0, ROWS - 1, 0);
    WRITE_REG(0x21, job.partial ? 0x00 : 0x40);
    WRITE_REG(0x3c, job.partial ? 0x80 : (HM213_PADS == 6 ? 0x05 : 0x01));
    WRITE_REG(0x18, 0x80);              // internal sensor where supported
    activate(0xb1);                     // temperature + OTP, no display drive
}

static void finish(bool ok)
{
    set_pin(RESET_PIN, false);
    set_pin(DC_PIN, false);
    set_pin(DATA_PIN, false);
    set_pin(POWER_PIN, false);
    if (ok) {
        memcpy(job.last, job.frame, FRAME_BYTES);
    } else {
        job.sampled = false;
    }
    job.frame = NULL;
    job.ok = ok;
    job.stage = OFF;
#if HM213_PADS == 6
    arch_restore_sleep_mode();
#endif
}

static void step(void);

static bool schedule(enum stage stage, unsigned ticks)
{
    if (stage != job.stage) job.attempts = 0;
    job.stage = stage;
    if (app_easy_timer(ticks, step) != EASY_TIMER_INVALID_TIMER) return true;
    finish(false);
    return false;
}

static void begin_plane(bool old)
{
    job.sending_old = old;
    job.sent = 0;
    WRITE_REG(0x4e, 0);
    WRITE_REG(0x4f, 0, 0);
    command(old ? 0x26 : 0x24);
    schedule(UPLOAD, 1);
}

static void step(void)
{
    if ((job.stage == RESET_WAIT || job.stage == INIT || job.stage == SAMPLE)
        && busy_pin()) {
        if (++job.attempts >= 100) finish(false);
        else schedule(job.stage, 1);
        return;
    }
    switch (job.stage) {
    case POWER_UP:
        set_pin(RESET_PIN, true);
        schedule(RESET_WAIT, 2);
        break;
    case RESET_WAIT:
        command(0x12);
        schedule(INIT, 2);
        break;
    case INIT:
        setup();
        schedule(SAMPLE, 2);
        break;
    case SAMPLE:
        job.temperature = sample_temperature();
        job.sampled = true;
        if (job.partial) differential_waveform();
        begin_plane(job.partial);
        break;
    case UPLOAD: {
        // Power cycling loses both RAM planes. Only unequal pixel pairs
        // receive a transition. Yield to BLE every 16 native rows.
        unsigned n = FRAME_BYTES - job.sent;
        if (n > STRIDE * 16) n = STRIDE * 16;
        send_bytes(true, (job.sending_old ? job.last : job.frame) + job.sent, n);
        job.sent += n;
        if (job.sent < FRAME_BYTES) {
            schedule(UPLOAD, 1);
        } else if (job.sending_old) {
            begin_plane(false);
        } else if (schedule(DRIVE, 1)) {
            // Full paints reproduce the earlier six-pad sequence.
            // Partial paints must keep the differential LUT in place.
            activate(!job.partial && HM213_PADS == 6 ? 0xf7 : 0xc7);
            job.seen_busy = busy_pin();
        }
        break;
    }
    case DRIVE: {
        bool high = busy_pin();
        job.seen_busy |= high;
        if (!high && job.seen_busy) {
            WRITE_REG(0x10, 1);
            schedule(DOWN, 1);
        } else if (++job.attempts >= (job.seen_busy ? 400u : 10u)) {
            finish(false);
        } else {
            schedule(DRIVE, job.seen_busy ? 5 : 1);
        }
        break;
    }
    case DOWN:
        finish(true);
        break;
    case OFF:
        break;
    }
}

bool panel_draw(const uint8_t *frame, bool full)
{
    if (!frame || panel_busy()) return false;
    if (!full && job.ok && !memcmp(frame, job.last, FRAME_BYTES)) return true;
#if HM213_FULL_ONLY
    job.partial = false;
#else
    job.partial = !full && job.ok;
#endif
    job.frame = frame;
    job.ok = false;
#if HM213_PADS == 6
    // Pair with finish(), including timer failures and BUSY timeouts.
    arch_force_active_mode();
#endif
    if (!schedule(POWER_UP, 2)) return false;
    panel_pads();
    return true;
}

bool panel_busy(void) { return job.stage != OFF; }
bool panel_ok(void) { return job.ok; }
int panel_temperature(void) { return job.sampled ? job.temperature : -128; }
