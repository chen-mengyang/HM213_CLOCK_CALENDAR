#include "co_utils.h"
#include "prf_types.h"
#include "user_custs1_def.h"

static const uint16_t primary=ATT_DECL_PRIMARY_SERVICE, decl=ATT_DECL_CHARACTERISTIC;
static const uint16_t service=0xff00, time_id=0xff01, voltage_id=0xff02, control_id=0xff03;
const uint8_t custs1_services[]={SERVICE,CUSTS1_IDX_NB};
const uint8_t custs1_services_size=1;
const uint16_t custs1_att_max_nb=CUSTS1_IDX_NB;

#define READ PERM(RD,ENABLE)
#define WRITE_REQ_ONLY (PERM(WR,ENABLE) | PERM(WRITE_REQ,ENABLE))
#define CHAR_DECL {(uint8_t*)&decl,ATT_UUID_16_LEN,READ,0,0,NULL}
const struct attm_desc_128 custs1_att_db[CUSTS1_IDX_NB]={
    [SERVICE]={(uint8_t*)&primary,ATT_UUID_16_LEN,READ,2,2,(uint8_t*)&service},
    [TIME_DECL]=CHAR_DECL,
    [CLOCK_TIME]={(uint8_t*)&time_id,ATT_UUID_16_LEN,READ|WRITE_REQ_ONLY,13,0,NULL},
    [VOLTAGE_DECL]=CHAR_DECL,
    [CLOCK_VOLTAGE]={(uint8_t*)&voltage_id,ATT_UUID_16_LEN,READ,2,0,NULL},
    [CONTROL_DECL]=CHAR_DECL,
    // Exposed for HMCLOCK discovery. No other HMCLOCK commands are executed.
    [CLOCK_CONTROL]={(uint8_t*)&control_id,ATT_UUID_16_LEN,WRITE_REQ_ONLY,1,0,NULL},
};
