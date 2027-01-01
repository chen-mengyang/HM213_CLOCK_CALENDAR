// The SDK requests a static address once at boot, before advertising begins.
#if HM213_HW_ID
#include "app.h"
#include "app_default_handlers.h"
#include "hw_otpc.h"
#include "otp_hdr.h"
#include <string.h>

char hm213_name[13] = "HM213-000000";

// The DA14585 stores Bluetooth addresses least significant byte first.
// Use the same six-digit convention as HMCLOCK, before setting static bits.
void hm213_set_name(const uint8_t *address)
{
    static const char hex[] = "0123456789ABCDEF";
    for (unsigned i = 0; i != 3; ++i) {
        unsigned byte = address[2-i] ^ address[5-i];
        hm213_name[6 + 2*i] = hex[byte >> 4];
        hm213_name[7 + 2*i] = hex[byte & 15];
    }
    device_info.dev_name.length = sizeof hm213_name - 1;
    memcpy(device_info.dev_name.name, hm213_name, sizeof hm213_name - 1);
}

void hm213_address(struct bd_addr *address)
{
    static const uint8_t blank[6], erased[6] = {255,255,255,255,255,255};
    uint8_t *bytes = address->addr;
    hw_otpc_init();
    hw_otpc_manual_read_on(false);
    otp_hdr_get_bd_address(bytes);
    hw_otpc_disable();
    if (!memcmp(bytes, blank, 6) || !memcmp(bytes, erased, 6)) {
        // Some boards lack a provisioned BD_ADDR. SDK6 derives a stable
        // address from the manufacturing timestamp and tester/site data.
        default_app_generate_unique_static_random_addr(address);
    }
    hm213_set_name(bytes);
    bytes[5] |= 0xc0;
}
#endif
