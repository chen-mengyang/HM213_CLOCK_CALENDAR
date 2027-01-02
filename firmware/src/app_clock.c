#include "rwip_config.h"
#include "gattc_task.h"
#include "gap.h"
#include "app_easy_timer.h"
#include "user_peripheral.h"
#include "prf.h"
#include "custs1_task.h"
#include "user_custs1_def.h"
#include "lld_evt.h"
#include "adc.h"
#include <string.h>
#include "clock.h"
#include "display.h"
#include "panel.h"

static Clock clock_state;
static bool started, connected, advertising;
static uint8_t connection;
static timer_hnd tick, repaint;
static bool full_pending;
static uint16_t voltage;
// BLE may sample the supply between ticks. Keep the on-screen sensor fields
// unchanged during minute updates, even when a phone connects.
static uint16_t displayed_mv;
static int displayed_temp;

// Report the local supply rail, not the voltage before a regulator.
static uint16_t read_supply(void) {
    if (!GetBits16(SYS_STAT_REG,PER_IS_UP) || GetBits16(GP_ADC_CTRL_REG,GP_ADC_EN)) return 0;
    bool boost = GetBits16(ANA_STATUS_REG,BOOST_SELECTED) != 0;
    adc_init(NULL);
    adc_offset_calibrate(ADC_INPUT_MODE_SINGLE_ENDED);
    uint32_t raw = adc_get_vbat_sample(boost);
    return raw && raw<=2046 ? (raw*3600+1024)/2048 : 0;
}

static void publish(uint16_t handle, const uint8_t *data, unsigned n) {
    struct custs1_val_set_req *msg = KE_MSG_ALLOC_DYN(CUSTS1_VAL_SET_REQ,
        prf_get_task_from_id(TASK_ID_CUSTS1),TASK_APP,custs1_val_set_req,n);
    msg->conidx = connection;
    msg->handle = handle;
    msg->length = n;
    memcpy(msg->value,data,n);
    ke_msg_send(msg);
}

static void notify_database(void) {
    if (!connected) return;
    uint8_t record[13];
    clock_snapshot(&clock_state, record);
    publish(CLOCK_TIME,record,sizeof record);
    const uint8_t v[2] = {voltage,voltage>>8};
    publish(CLOCK_VOLTAGE,v,sizeof v);
}

static void redraw(void) {
    repaint = EASY_TIMER_INVALID_TIMER;
    if (panel_busy()) {
        repaint = app_easy_timer(10,redraw);
        return;
    }
    bool full = full_pending || !panel_ok();
    if (full) {
        displayed_mv = voltage = read_supply();
        displayed_temp = panel_temperature();
    }
    if (clock_state.valid) draw_clock(&clock_state.date,displayed_mv,displayed_temp);
    else draw_start(USER_DEVICE_NAME);
    full_pending = !panel_draw(frame,full);
}

static void request_redraw(bool full) {
    full_pending |= full;
    if (!repaint) repaint = app_easy_timer(15,redraw);
}

static void advance(uint32_t now) {
    uint32_t previous = clock_state.minutes;
    if (clock_update(&clock_state,now)) {
        unsigned minute = clock_state.date.minute;
        // Clear ghosting when the tens digit changes, aligned to wall time.
        request_redraw(!clock_state.valid || clock_state.minutes - previous != 1 ||
                       minute % 10 == 0);
    }
}

static void minute(void) {
    tick = EASY_TIMER_INVALID_TIMER;
    uint32_t now = lld_evt_time_get();
    advance(now);
    if (clock_state.valid) {
        tick = app_easy_timer(clock_delay(&clock_state,now),minute);
        if (!tick) {
            clock_state.valid=false;
            request_redraw(true);
        }
    }
    notify_database();
}

static void accept_time(const uint8_t *p, unsigned len) {
    uint32_t now = lld_evt_time_get();
    Clock candidate;
    if (clock_set(&candidate,p,len,now)) {
        timer_hnd next = app_easy_timer(clock_delay(&candidate,now),minute);
        if (next) {
            if (tick) app_easy_timer_cancel(tick);
            clock_state = candidate;
            tick = next;
            request_redraw(true);
        }
    }
    // SDK stores the raw FF01 write before this callback, even when malformed.
    // Always replace it with the actual 13-byte readable record.
    notify_database();
}

void user_app_init(void) {
    default_app_on_init();
}

void user_app_adv_start(void) {
    if (connected || advertising) return;
    advertising=true;
    struct gapm_start_advertise_cmd *adv = app_easy_gap_undirected_advertise_get_active();
    adv->intv_min=adv->intv_max=clock_state.valid?MS_TO_BLESLOTS(1500):MS_TO_BLESLOTS(400);
    app_easy_gap_undirected_advertise_start();
    if (!started) {
        started=true;
        request_redraw(true);
    }
}

void user_app_adv_undirect_complete(uint8_t status) {
    if (status) advertising=false;
}

void user_app_connection(uint8_t idx, const struct gapc_connection_req_ind *param) {
    advertising=false;
    connected=true;
    connection=idx;
    default_app_on_connection(idx,param);
    advance(lld_evt_time_get());
    voltage=read_supply();
    notify_database();
}

void user_app_disconnect(const struct gapc_disconnect_ind *param) {
    (void)param;
    connected=advertising=false;
    user_app_adv_start();
}

void user_catch_rest_hndl(ke_msg_id_t const id, const void *param,
                          ke_task_id_t const dest, ke_task_id_t const src) {
    (void)dest; (void)src;
    if (id!=CUSTS1_VAL_WRITE_IND || !connected) return;
    const struct custs1_val_write_ind *m=param;
    if (m->conidx==connection && m->handle==CLOCK_TIME) accept_time(m->value,m->length);
}
