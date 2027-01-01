#include "gpio.h"
#include "user_periph_setup.h"
#include "arch.h"
#include "syscntl.h"
#include "panel.h"

void GPIO_reservations(void) {
    RESERVE_GPIO(FLASH_CS, GPIO_PORT_0, GPIO_PIN_3, PID_GPIO);
    panel_reserve();
}

void set_pad_functions(void) {
    GPIO_ConfigurePin(GPIO_PORT_0, GPIO_PIN_3, OUTPUT, PID_GPIO, true);
    panel_pads();
}

void periph_init(void) {
    SetBits16(PMU_CTRL_REG, PERIPH_SLEEP, 0);
    while (!(GetWord16(SYS_STAT_REG) & PER_IS_UP)) {}
    SetBits16(CLK_16M_REG, XTAL16_BIAS_SH_ENABLE, 1);
    patch_func();
    set_pad_functions();
    GPIO_set_pad_latch_en(true);
}
