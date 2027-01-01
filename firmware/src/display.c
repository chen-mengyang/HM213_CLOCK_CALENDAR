#include "display.h"
#include <string.h>
#include "label.inc"
#include "glyphs.inc"

uint8_t frame[FRAME_BYTES];

// Right-hand antenna. Native RAM is 104 columns, 212 rows, MSB first.
static void ink(int x, int y) {
    if ((unsigned)x<212 && (unsigned)y<104)
        frame[(211-x)*13+(y>>3)] &= ~(0x80 >> (y&7));
}
static void bar(int x, int y, int w, int h) {
    for (int i=0; i<h; i++) for (int j=0; j<w; j++) ink(x+j,y+i);
}
static void glyph(int x, int y, const uint8_t *data, int w, int h) {
    for (int i=0; i<h; i++) {
        for (int j=0; j<w; j++) if (data[j>>3] & (0x80>>(j&7))) ink(x+j,y+i);
        data += (w+7)/8;
    }
}

// The only UTF-8 characters used are ASCII, degree sign and CJK.
static int label(int x, int y, const char *text) {
    while (*text) {
        const uint8_t *p = (const uint8_t *)text;
        unsigned cp = *p++;
        if (cp >= 224) {
            cp = ((cp&15)<<12) | ((p[0]&63)<<6) | (p[1]&63);
            p += 2;
        } else if (cp >= 192) cp = ((cp&31)<<6) | (*p++ & 63);
        text = (const char *)p;
        unsigned i = 0;
        while (i < sizeof codes/sizeof *codes && codes[i] != cp) i++;
        if (i == sizeof codes/sizeof *codes) continue;
        glyph(x,y,small[i],16,16);
        x += widths[i];
    }
    return x;
}
static int decimal(int x, int y, unsigned v, unsigned min_width) {
    char s[6];
    unsigned i=sizeof s-1;
    s[i]=0;
    do { s[--i] = '0' + v%10; v/=10; } while (i && (v || sizeof s-1-i < min_width));
    return label(x,y,s+i);
}
static void supply_voltage(unsigned mv) {
    // A hollow battery identifies the rail reading. No state-of-charge bars.
    bar(158,0,48,2);
    bar(158,17,48,2);
    bar(157,1,2,17);
    bar(205,1,2,17);
    bar(207,6,3,7);
    if (!mv || mv>3600) { label(169,1,"--V"); return; }
    unsigned cv = (mv+5)/10;
    int x=label(decimal(160,1,cv/100,1),1,".");
    label(decimal(x,1,cv%100,2),1,"V");
}
static void header(const Calendar *d, unsigned mv) {
    static const char *const weeks[] = {"日","一","二","三","四","五","六"};
    int x=decimal(4,1,d->year,4);
    x=label(x,1,"-");
    x=decimal(x,1,d->month,2);
    x=label(x,1,"-");
    decimal(x,1,d->day,2);
    label(label(105,1,"星期"),1,weeks[d->weekday]);
    supply_voltage(mv);
}
static void lunar(const Calendar *d) {
    static const char *const months[] = {
        "正","二","三","四","五","六","七","八","九","十","冬","腊"
    };
    static const char *const units[] = {"十","一","二","三","四","五","六","七","八","九"};
    unsigned n=d->lunar_day;
    int x=3;
    if (d->leap) x=label(x,87,"闰");
    x=label(x,87,months[d->lunar_month-1]);
    x=label(x,87,"月");
    x=label(x,87,n<=10 ? "初" : n<20 ? "十" : n==20 ? "二" : n<30 ? "廿" : "三");
    label(x,87,units[n%10]);
}
static const char *term_name(unsigned term) {
    static const char *const terms[] = {
        "小寒","大寒","立春","雨水","惊蛰","春分","清明","谷雨",
        "立夏","小满","芒种","夏至","小暑","大暑","立秋","处暑",
        "白露","秋分","寒露","霜降","立冬","小雪","大雪","冬至"
    };
    return terms[term-1];
}
static const char *occasion(const Calendar *d) {
    if (d->until_spring==1) return "除夕";
    if (!d->leap) switch (d->lunar_month*100 + d->lunar_day) {
        case 101: return "春节";
        case 115: return "元宵节";
        case 505: return "端午节";
        case 707: return "七夕";
        case 815: return "中秋节";
        case 909: return "重阳节";
        case 1208: return "腊八节";
    }
    if (d->term) return term_name(d->term);
    switch (d->month*100 + d->day) {
        case 101: return "元旦";
        case 501: return "劳动节";
        case 601: return "儿童节";
        case 1001: return "国庆节";
    }
    return NULL;
}
static void footer(const Calendar *d, int temp) {
    lunar(d);
    // A leap-month label and a two-digit countdown leave just 42 pixels.
    int mid = d->leap ? 104 : 96;
    if (temp>=-40 && temp<=85) {
        bool short_unit = d->leap && temp<=-10;
        int x = mid - (temp<0 ? 4 : 0) - (temp<=-10 || temp>=10 ? 18 : 13)
                    + (short_unit ? 5 : 0);
        if (temp<0) { x=label(x,87,"-"); temp=-temp; }
        label(decimal(x,87,temp,1),87,short_unit ? "°" : "°C");
    } else label(mid-8,87,"--");
    const char *name=occasion(d);
    if (name) label(209-16*(strlen(name)/3),87,name);
    else {
        bool spring = d->until_spring < 100;
        unsigned days = spring ? d->until_spring : d->until_term;
        int x=label(days<10?135:125,87,"距");
        x=label(x,87,spring ? "春节" : term_name(d->next_term));
        label(decimal(x,87,days,1),87,"天");
    }
}
void draw_clock(const Calendar *d, unsigned mv, int temp) {
    memset(frame,0xff,sizeof frame);
    header(d,mv);
    glyph(4,21,digits[d->hour/10],42,62);
    glyph(51,21,digits[d->hour%10],42,62);
    glyph(119,21,digits[d->minute/10],42,62);
    glyph(166,21,digits[d->minute%10],42,62);
    for (int y=-5; y<=5; y++) for (int x=-5; x<=5; x++) {
        if (x*x+y*y <= 27) { ink(106+x,37+y); ink(106+x,67+y); }
    }
    footer(d,temp);
}
#if QR_DYNAMIC
// The base contains "HM213-" and six NUL bytes. For a fixed QR format,
// each suffix bit changes a fixed set of data and error-correction modules.
static void label_qr(uint8_t *dest, const char *name) {
    memcpy(dest, qr, sizeof qr);
    for (unsigned i=0; i<6; ++i) {
        unsigned ch = (uint8_t)name[6+i];
        for (unsigned bit=0; bit<7; ++bit) {
            if (!(ch & (1u << bit))) continue;
            for (unsigned j=0; j<sizeof qr; ++j)
                dest[j] ^= qr_delta[i][bit][j];
        }
    }
}
#endif
void draw_start(const char *name) {
    memset(frame,0xff,sizeof frame);
#if QR_DYNAMIC
    uint8_t modules[sizeof qr];
    label_qr(modules, name);
#else
    const uint8_t *modules = qr;
#endif
#if QR_WECHAT
    const int left = (104-QR_SCALE*QR_SIDE)/2;
    const int top = left;
    label(118,8,"微信扫一扫");
    label(118,31,"小程序校时");
    bar(110,54,96,1);
    label(126,61,"蓝牙名称");
    for (int i=0; i<12 && name[i]; ++i) {
        for (unsigned j=0; j<sizeof name_codes-1; ++j) {
            if (name[i]==name_codes[j]) glyph(110+8*i,82,name_glyphs[j],8,13);
        }
    }
#else
    const int left = 14, top = 12; // four white modules above and below
    label(102,20,"微信小程序");
    label(102,45,"扫标签校时");
    // HM213-xxxxxx takes 125 pixels plus eleven one-pixel gaps.
    int name_x=(212-136)/2;
    for (int i=0; i<12 && name[i]; ++i) {
        const char ch[]={name[i],0};
        name_x=label(name_x,87,ch)+1;
    }
#endif
    for (int y=0; y<QR_SIDE; ++y) for (int x=0; x<QR_SIDE; ++x)
        if (modules[y*((QR_SIDE+7)/8)+x/8] & (1u<<(x&7)))
            bar(left+QR_SCALE*x,top+QR_SCALE*y,QR_SCALE,QR_SCALE);
}
