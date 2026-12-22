#include "bcsoft.h"
#include <math.h>
#include <string.h>

extern const char *mk8_prompt_label(unsigned index);

int texpatch_identify(const NvnTexture *t) {
    return t->format==0x4b && t->target==1 && t->depth==1 && t->samples<=1 &&
           t->height==40 && (t->width==40 || t->width==56) ? 0 : -1;
}

// Coordinates on an 8 by 8 grid. Spaces start a new stroke.
static const char *stroke(char c) {
    switch (c) {
    case 'A': return "084088 2666";
    case 'B': return "0800507182735404 547586775808";
    case 'X': return "0088 8008";
    case 'Y': return "004480 4448";
    case 'L': return "000888";
    case 'R': return "0800507182735404 4488";
    case 'T': return "0080 4048";
    case '1': return "124048 1878";
    case '2': return "02206081830888";
    case '-': return "0484";
    case 'S': return "0080880800";
    case '^': return "08408808";
    default: return NULL;
    }
}

static float ink(int c, float x, float y, float width, float height) {
    if (c=='O') return fabsf(sqrtf(x*x+y*y)-9);
    const char *s=stroke(c);
    float best=100;
    while (s && *s) {
        if (*s==' ') { ++s; continue; }
        if (s[2] && s[2]!=' ') {
            float dx=x-(s[0]-'4')*width, dy=y-(s[1]-'4')*height;
            float u=(s[2]-s[0])*width, v=(s[3]-s[1])*height;
            float t=fminf(1,fmaxf(0,(dx*u+dy*v)/(u*u+v*v)));
            dx-=t*u; dy-=t*v;
            best=fminf(best,dx*dx+dy*dy);
        }
        s+=2;
    }
    return sqrtf(best);
}

void texpatch_apply(int id, uint32_t lv, uint8_t *blocks, uint32_t w, uint32_t h, uint32_t row) {
    if (id || lv || h!=40 || (w!=40 && w!=56) || row<w*4) return;
    // 4.0.1 common.sarc, NXBtnIcon A/B/X/Y/L/R/ZL/ZR. Leave custom artwork alone.
    static const uint64_t icons[]={
        0x5bb87a83aa3d3d06ULL,0x58656d6d1e337b0eULL,0x64e55c892940d623ULL,0x2eafda1dedb6d997ULL,
        0x416538e48f7abe07ULL,0xd595e55e0f62f9e0ULL,0xbf552d03ca8745e9ULL,0xd4997d2fe6a3e8f7ULL
    };
    uint64_t hash=14695981039346656037ULL;
    for (unsigned y=0;y<h/4;y++)
        for (unsigned x=0;x<w*4;x++) hash=(hash^blocks[y*row+x])*1099511628211ULL;
    unsigned index=0;
    while (index<8 && icons[index]!=hash) ++index;
    if (index==8) return;
    const char *label=mk8_prompt_label(index);
    if (!label) return;
    if (!strcmp(label,"Cross")) label="X";
    if (!strcmp(label,"Circle")) label="O";
    if (!strcmp(label,"Square")) label="S";
    if (!strcmp(label,"Triangle")) label="^";
    if (!strcmp(label,"Minus")) label="-";
    if (!label[0] || (label[1] ? (label[2] || !strchr("LR",label[0]) || !strchr("BT12",label[1]))
                              : !strchr("ABXYOS^12-",label[0]))) return;

    // BC5 stores ink in red and opacity in green. Keep the original silhouette and border.
    const unsigned margin=w==40?8:12;
    for (unsigned by=8;by<32;by+=4) for (unsigned bx=margin;bx<w-margin;bx+=4) {
        uint8_t *block=blocks+by/4*row+bx*4;
        uint8_t original[64];
        bcsoft_decode(BCSOFT_BC4,block,4,4,1,original);
        uint64_t bits=255;
        for (unsigned i=0;i<16;i++) {
            float x=bx+i%4+0.5f-w/2, y=by+i/4+0.5f-(w==40?19:21);
            int q;
            if (fabsf(x)<(w==40?11:13) && fabsf(y)<11) {
                float d=label[1] ? fminf(ink(label[0],x+6,y,1,1.85f),ink(label[1],x-6,y,1,1.85f))
                                 : ink(label[0],x,y,2,2.15f);
                q=(int)(7*fminf(1,fmaxf(0,(label[1]?1.65f:1.95f)-d))+0.5f);
            } else {
                q=(original[4*i]*7+127)/255;
            }
            bits|=(uint64_t)(q==7?0:q==0?1:8-q)<<(16+3*i);
        }
        memcpy(block,&bits,8);
    }
}
