// Driving cameras use one local viewport in the supported race and battle modes.
// The verified guest hook runs under the render-manager mutex.
#include "rt.h"
#include "settings.h"
#include <math.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#define PSAPI_VERSION 2
#include <psapi.h>
#endif

static uint64_t changed_projection;
static float changed_aspect;
bool mk8_ultrawide_hud_ready(bool intro);
bool mk8_ultrawide_hud_handoff_ready(void);
bool mk8_settings_page_active(void);
static bool enabled, first_person, first_person_toggle, pause_camera, raw_driver_eyes, idle_driver_eyes;
static bool eased_driver_eyes;
static _Atomic bool driver_eyes, requested_driver_eyes;
enum CameraView { THIRD_PERSON, VEHICLE_VIEW, CHARACTER_VIEW };
static _Atomic enum CameraView camera_choices[4];
static _Atomic unsigned camera_menu;
static _Atomic int camera_menu_held[4];
static _Atomic uint64_t camera_owners[4];
static _Atomic bool camera_split;
// Zero preserves normal settings; each positive token is the aspect of that produced image.
static _Atomic double drawable, producer, presented;
// P1's owner and distance must reach the simulation thread together. The low 16 bits are basis points.
_Static_assert(GUEST_HI < (UINT64_C(1) << 48), "camera owner must fit the published state");
static _Atomic uint64_t driver_distance;
typedef struct {
    _Atomic uint32_t stick;
    _Atomic bool forward;
    _Atomic uint64_t rider, pupils;
    _Atomic uint64_t items[16];
    _Atomic unsigned item_count;
} EyeView;
static EyeView eyes[4];

static enum CameraView camera_choice(unsigned seat) {
    if (pause_camera) return atomic_load(&camera_choices[seat]);
    return driver_eyes ? CHARACTER_VIEW : first_person ? VEHICLE_VIEW : THIRD_PERSON;
}

bool mk8_camera_menu_enabled(void) { return pause_camera; }

void mk8_camera_menu_publish(unsigned visible) {
    atomic_store(&camera_menu,pause_camera ? visible&15u : 0);
}

unsigned mk8_camera_menu_choice(unsigned seat) {
    return camera_choice(seat < 4 ? seat : 0);
}

static void camera_menu_step(unsigned seat,int direction) {
    enum CameraView current=atomic_load(&camera_choices[seat]), next;
    do {
        next=(current+3+direction)%3;
    } while (!atomic_compare_exchange_weak(&camera_choices[seat],&current,next));
}

void mk8_camera_f1_step(int direction) {
    if (pause_camera && (direction == -1 || direction == 1)) camera_menu_step(0,direction);
}

void mk8_camera_menu_click(unsigned seat) {
    if (pause_camera && seat<4 && (atomic_load(&camera_menu)&(1u<<seat)))
        camera_menu_step(seat,1);
}

bool mk8_camera_menu_move(unsigned seat, int direction, bool captured) {
    if (!pause_camera || seat >= 4 || direction < -1 || direction > 1) return false;
    unsigned state = atomic_load(&camera_menu);
    int previous = atomic_exchange(&camera_menu_held[seat], direction);
    if (!direction || captured || !(state & (1u << seat))) return false;
    if (direction != previous)
        camera_menu_step(seat,direction);
    return true;
}

const char *mk8_switch_first_person(void) {
    if (!first_person_toggle) return NULL;
    bool eyes = !atomic_load(&requested_driver_eyes);
    atomic_store(&requested_driver_eyes, eyes);
    return eyes ? "First Person (Character)" : "First Person (Vehicle)";
}

void mk8_driver_eye_input(unsigned seat, int32_t *rx, int32_t *ry, bool captured) {
    if (seat >= 4 || (!pause_camera && seat)) return;
    EyeView *eye = &eyes[seat];
    if (camera_choice(seat) != CHARACTER_VIEW || !atomic_load(&eye->forward) ||
        captured || (atomic_load(&camera_menu) & 15)) {
        atomic_store(&eye->stick, 0);
        return;
    }
    atomic_store(&eye->stick, (uint16_t)*rx | ((uint32_t)(uint16_t)*ry << 16));
    *rx = *ry = 0;
}

static float eye_angle(int16_t axis) {
    const float deadzone = 4500.f;
    float amount = fminf(1.f, fmaxf(0.f, abs(axis) - deadzone) / (32767.f - deadzone));
    return copysignf(amount * (.4f + .6f*amount*amount) * 1.5707963268f, axis);
}

static void eye_look(float pose[9], uint64_t owner, unsigned seat, bool active) {
    static _Thread_local struct {
        uint64_t owner, time;
        float yaw, pitch;
    } look[4];
    uint64_t now = plat_now_ns();
    if (!active || owner != look[seat].owner) {
        look[seat].yaw = look[seat].pitch = 0.f;
        look[seat].owner = active ? owner : 0;
        look[seat].time = now;
        return;
    }
    uint64_t elapsed = now - look[seat].time;
    look[seat].time = now;
    float yaw = elapsed > 150000000 ? 0.f : look[seat].yaw;
    float pitch = elapsed > 150000000 ? 0.f : look[seat].pitch;
    if (elapsed > 150000000) elapsed = 16666667;
    uint32_t stick = atomic_load(&eyes[seat].stick);
    float target_yaw = eye_angle((int16_t)stick), target_pitch = eye_angle((int16_t)(stick >> 16));
    float blend = 1.f - expf(-fminf(50000000.f, elapsed) / 70000000.f);
    yaw += blend * (target_yaw - yaw);
    pitch += blend * (target_pitch - pitch);
    if (fabsf(target_yaw - yaw) < .001f) yaw = target_yaw;
    if (fabsf(target_pitch - pitch) < .001f) pitch = target_pitch;
    look[seat].yaw = yaw;
    look[seat].pitch = pitch;
    if (yaw == 0.f && pitch == 0.f) return;
    float forward[3], right[3], up[3];
    for (int i = 0; i < 3; i++) {
        forward[i] = (pose[i+3] - pose[i]) * .01f;
        up[i] = pose[i+6];
    }
    float along_up = forward[0]*up[0] + forward[1]*up[1] + forward[2]*up[2];
    float length2 = 0.f;
    for (int i = 0; i < 3; i++) {
        forward[i] -= along_up*up[i];
        length2 += forward[i]*forward[i];
    }
    if (!(length2 > .0001f)) return;
    for (int i = 0; i < 3; i++) forward[i] /= sqrtf(length2);
    for (int i = 0; i < 3; i++) {
        int j = (i+1)%3, k = (i+2)%3;
        right[i] = forward[j]*up[k] - forward[k]*up[j];
    }
    float cy = cosf(yaw), sy = sinf(yaw), cp = cosf(pitch), sp = sinf(pitch);
    for (int i = 0; i < 3; i++) {
        float horizontal = cy*forward[i] + sy*right[i];
        pose[i+3] = pose[i] + 100.f*(cp*horizontal + sp*up[i]);
        pose[i+6] = cp*up[i] - sp*horizontal;
    }
}

float mk8_driver_camera_distance(uint64_t owner, float length) {
    uint64_t state = atomic_load(&driver_distance);
    unsigned gain = (uint16_t)state;
    if (!state || state >> 16 != owner || gain == 10000 || !isfinite(length) || length <= 0.f) return length;
    float scaled = length * (gain / 10000.f);
    return isfinite(scaled) ? scaled : length;
}

static void update_distance(uint64_t owner, int percent) {
    static int target;
    static unsigned start;
    static uint64_t previous_ns, elapsed_ns;
    uint64_t old = atomic_load(&driver_distance);
    if (!owner) {
        if (old) atomic_store(&driver_distance, 0);
        return;
    }
    unsigned gain = (uint16_t)old, goal = percent * 100;
    if (old >> 16 != owner || target != percent) {
        start = old >> 16 == owner ? gain : 10000;
        target = percent;
        elapsed_ns = 0;
        previous_ns = plat_now_ns();
        gain = start;
    } else if (gain != goal) {
        // Start at the stock pose after a close-up. A pause or loading stall must not skip the blend.
        uint64_t now = plat_now_ns(), delta = now - previous_ns;
        previous_ns = now;
        elapsed_ns += delta > 50000000 ? 50000000 : delta;
        float t = fminf(1.f, elapsed_ns / 450000000.f);
        gain = (unsigned)lroundf(start + ((float)goal - start) * t * t * (3.f - 2.f * t));
    }
    uint64_t next = !first_person && goal == 10000 && gain == goal ? 0 : (owner << 16) | gain;
    if (next != old) atomic_store(&driver_distance, next);
}
#ifdef _WIN32
static DWORD page_size;
#endif

__attribute__((constructor)) static void mk8_ultrawide_init(void) {
    const char *value = getenv("MK8_ULTRAWIDE_TEST");
    enabled = value && !strcmp(value, "1");
    value = getenv("MK8_FIRST_PERSON");
    first_person_toggle = value && !strcmp(value, "toggle");
    idle_driver_eyes = value && !strcmp(value, "eyes-idle");
    pause_camera = !value || !strcmp(value, "pause");
    eased_driver_eyes = first_person_toggle || pause_camera || (value && !strcmp(value, "eyes-eased"));
    raw_driver_eyes = idle_driver_eyes || eased_driver_eyes || (value && !strcmp(value, "eyes-raw"));
    driver_eyes = !pause_camera && (raw_driver_eyes || (value && !strcmp(value, "eyes")));
    requested_driver_eyes = driver_eyes;
    first_person = driver_eyes || (value && !strcmp(value, "1"));
    drawable = 16.0/9.0;
    producer = presented = enabled ? 16.0/9.0 : 0;
#ifdef _WIN32
    SYSTEM_INFO system;
    GetSystemInfo(&system);
    page_size = system.dwPageSize;
#endif
}

void mk8_ultrawide_drawable(int width, int height) {
    double ratio = height > 0 ? (double)width/height : 0;
    atomic_store(&drawable, ratio >= 16.0/9.0 && ratio <= 32.0/9.0 ? ratio : 16.0/9.0);
}

double mk8_ultrawide_aspect(void) { return atomic_load(&producer); }
double mk8_ultrawide_take_present(void) {
    // Settings load after constructors; keep any positive decision made before a live preference change.
    double fallback = enabled || g_settings.aspect == ASPECT_ULTRAWIDE ? 16.0/9.0 : 0;
    double decision = atomic_exchange(&producer, fallback);
    return decision > 0 ? decision : fallback;
}
void mk8_ultrawide_present(double decision) { atomic_store(&presented, decision); }
double mk8_ultrawide_present_mode(void) { return atomic_load(&presented); }

uint8_t *mk8_ultrawide_memory(uint64_t address, size_t size, bool write) {
    // Camera list nodes observed in 4.0.1 are only four-byte aligned; reads below use memcpy.
    if ((address & 3) || address < GUEST_LO || address >= GUEST_HI || size > GUEST_HI - address) return NULL;
#ifdef _WIN32
    uint64_t end = address + size, at = address;
    DWORD allowed = write ? PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY :
        PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    // VirtualQuery scans multi-gigabyte guest regions; resident pages expose their current protection directly.
    if (size && page_size) {
        uint64_t first = address - address % page_size;
        uint64_t count = (end - 1 - first)/page_size + 1;
        if (count <= 2) {
            PSAPI_WORKING_SET_EX_INFORMATION pages[2] = {0};
            for (unsigned i = 0; i < count; i++)
                pages[i].VirtualAddress = (void *)(uintptr_t)(first + i*page_size);
            bool known = QueryWorkingSetEx(GetCurrentProcess(), pages, (DWORD)(count*sizeof *pages));
            for (unsigned i = 0; known && i < count; i++) known = pages[i].VirtualAttributes.Valid;
            if (known) {
                for (unsigned i = 0; i < count; i++) {
                    DWORD protection = pages[i].VirtualAttributes.Win32Protection;
                    if ((protection & (PAGE_GUARD | PAGE_NOACCESS)) || !(protection & allowed)) return NULL;
                }
                return (uint8_t *)(uintptr_t)address;
            }
        }
    }
    while (at < end) {
        MEMORY_BASIC_INFORMATION info;
        if (!VirtualQuery((void *)(uintptr_t)at, &info, sizeof info) || info.State != MEM_COMMIT ||
            (info.Protect & (PAGE_GUARD | PAGE_NOACCESS))) return NULL;
        if (!(info.Protect & allowed)) return NULL;
        uint64_t next = (uint64_t)(uintptr_t)info.BaseAddress + info.RegionSize;
        if (next <= at) return NULL;
        at = next;
    }
    return (uint8_t *)(uintptr_t)address;
#else
    (void)write;
    return NULL;
#endif
}

static uint64_t u64(const uint8_t *p, size_t offset) {
    uint64_t value;
    memcpy(&value, p + offset, sizeof value);
    return value;
}

static uint32_t u32(const uint8_t *p, size_t offset) {
    uint32_t value;
    memcpy(&value, p + offset, sizeof value);
    return value;
}

static float f32(const uint8_t *p, size_t offset) {
    float value;
    memcpy(&value, p + offset, sizeof value);
    return value;
}

static bool valid_depth(float near_clip, float far_clip) {
    // Course cameras choose their clip planes; reject degenerate float projection math.
    if (!isnormal(near_clip) || near_clip <= 0.f || !isfinite(far_clip) || far_clip <= near_clip) return false;
    float inverse = 1.f/(far_clip - near_clip);
    float depth = -inverse*(far_clip + near_clip), offset = -inverse*((far_clip + far_clip)*near_clip);
    return isfinite(inverse) && inverse > 0.f && isfinite(depth) && isfinite(offset) && offset < 0.f;
}

static uint8_t *object(const uint8_t *p, size_t offset, size_t size) {
    return mk8_ultrawide_memory(u64(p, offset), size, false);
}

// BFRES strings have a 16-bit length prefix and need only two-byte alignment.
static const uint8_t *resource_name(uint64_t address, size_t capacity) {
    size_t offset = address & 3;
    if (offset & 1) return NULL;
    const uint8_t *text = mk8_ultrawide_memory(address-offset, offset+capacity, false);
    return text ? text+offset : NULL;
}

static const uint8_t *eye_animation_slots(const uint8_t *driver, uint32_t *count) {
    const uint8_t *anim = object(driver, 0x38, 0x48);
    if (!anim || u64(anim, 0) != MAIN_BASE + 0x12b5230) return NULL;
    // The 4.0.1 skeletal mixer (main+0x6970f4) uses 0xa8-byte slots and the
    // weight at +0x10. A completed jump can stay bound with zero weight.
    *count = u32(anim, 0x38);
    return *count && *count <= 16 ? object(anim, 0x40, *count*0xa8) : NULL;
}

static float trick_weight(const uint8_t *driver) {
    uint32_t count;
    const uint8_t *slots = eye_animation_slots(driver, &count);
    float result = 0.f;
    for (uint32_t i=0; slots && i<count; i++) {
        const uint8_t *slot = slots+i*0xa8;
        float weight = f32(slot, 0x10);
        if (!(weight > result && weight <= 1.f)) continue;
        const uint8_t *clip = object(slot, 0x80, 0x18);
        if (!clip || memcmp(clip, "FSKA", 4)) continue;
        const uint8_t *name = resource_name(u64(clip, 0x10), 13);
        if (!name || name[1]) continue;
        int n = name[0];
        if (!((n == 9 && !memcmp(name+2, "KartJump", 8)) ||
              (n == 10 && (!memcmp(name+2, "MBikeJump", 9) || !memcmp(name+2, "SBikeJump", 9))))) continue;
        if (name[n+1] >= 'A' && name[n+1] <= 'C' && !name[n+2]) result = weight;
    }
    return result;
}

static bool driver_can_settle(const uint8_t *driver) {
    uint32_t count;
    const uint8_t *slots = eye_animation_slots(driver, &count);
    float idle_weight = 0.f;
    for (uint32_t i=0; slots && i<count; i++) {
        const uint8_t *slot = slots+i*0xa8;
        float weight = f32(slot, 0x10);
        if (weight == 0.f) continue;
        if (!(weight > 0.f && weight <= 1.f)) return false;
        const uint8_t *clip = object(slot, 0x80, 0x18);
        const uint8_t *name = clip && !memcmp(clip, "FSKA", 4) ? resource_name(u64(clip, 0x10), 13) : NULL;
        if (!name || (memcmp(name, "\010\000KartWait", 11) &&
                      memcmp(name, "\011\000MBikeWait", 12) &&
                      memcmp(name, "\011\000SBikeWait", 12) &&
                      memcmp(name, "\012\000MBikeWait2", 13) &&
                      memcmp(name, "\012\000SBikeWait2", 13) &&
                      memcmp(name, "\011\000KartDrive", 12) &&
                      memcmp(name, "\012\000MBikeDrive", 13) &&
                      memcmp(name, "\012\000SBikeDrive", 13))) return false;
        idle_weight += weight;
    }
    return idle_weight >= .99f;
}

static const uint8_t *driver_head_matrix(const uint8_t *model);

static void remove_eye_yaw(float vector[3], const float axis[3], float c, float s) {
    float rotated[3], axial = vector[0]*axis[0]+vector[1]*axis[1]+vector[2]*axis[2];
    for (int i=0; i<3; i++) {
        int j=(i+1)%3, k=(i+2)%3;
        rotated[i] = c*vector[i]-s*(axis[j]*vector[k]-axis[k]*vector[j])+(1.f-c)*axial*axis[i];
    }
    memcpy(vector, rotated, sizeof rotated);
}

// Align yaw with the vehicle and keep the head's pitch, roll and translation.
static void settle_eye_yaw(const uint8_t *driver, const uint8_t *world, bool pupil,
                           const uint8_t *body, const float chassis[3][3], float pose[9]) {
    float kart_up[3], kart_forward[3], side[3], along = 0.f, across = 0.f;
    float up2 = 0.f, forward2 = 0.f, dot = 0.f;
    for (int i=0; i<3; i++) {
        kart_up[i] = chassis ? chassis[1][i] : f32(body, 0x14+4*i);
        kart_forward[i] = chassis ? chassis[2][i] : f32(body, 0x20+4*i);
        up2 += kart_up[i]*kart_up[i];
        forward2 += kart_forward[i]*kart_forward[i];
        dot += kart_up[i]*kart_forward[i];
    }
    if (!(fabsf(up2-1.f) < .02f && fabsf(forward2-1.f) < .02f && fabsf(dot) < .02f)) return;
    for (int i=0; i<3; i++) {
        int j=(i+1)%3, k=(i+2)%3;
        side[i] = kart_up[j]*kart_forward[k]-kart_up[k]*kart_forward[j];
        along += pose[3+i]*kart_forward[i];
        across += pose[3+i]*side[i];
    }
    float horizontal = hypotf(along, across);
    if (!(horizontal > .05f && isfinite(horizontal))) return;
    float c = along/horizontal, s = across/horizontal;
    for (int i=0; i<3; i++) pose[3+i] += (horizontal-along)*kart_forward[i]-across*side[i];
    remove_eye_yaw(pose+6, kart_up, c, s);

    // Fall back to the pupil bone's origin for rigs without a named Head bone.
    if (c > 0.f && fabsf(s) < .001f) return;
    const uint8_t *head = pupil ? driver_head_matrix(object(driver, 0x40, 0x108)) : world;
    if (!head) head = world;
    float pivot[3], offset[3], distance2 = 0.f;
    for (int i=0; i<3; i++) {
        pivot[i] = f32(head, 0x30+4*i);
        offset[i] = pose[i]-pivot[i];
        distance2 += offset[i]*offset[i];
    }
    if (!(distance2 < 40.f*40.f)) return;
    remove_eye_yaw(offset, kart_up, c, s);
    for (int i=0; i<3; i++) pose[i] = pivot[i]+offset[i];
}

static const uint8_t *eye_skeleton(const uint8_t *model, const uint8_t **res) {
    if (!model || u64(model, 0) != MAIN_BASE + 0x12b53f0) return NULL;
    *res = object(model, 0xc8, 0x28);
    if (!*res || memcmp(*res, "FMDL", 4)) return NULL;
    const uint8_t *skeleton = object(model, 0x100, 0x54);
    const uint8_t *layout = object(*res, 0x20, 0x40);
    return layout && !memcmp(layout, "FSKL", 4) &&
           skeleton && u64(skeleton, 0) == (uintptr_t)layout ? skeleton : NULL;
}

static const uint8_t *driver_head_matrix(const uint8_t *model) {
    const uint8_t *res;
    const uint8_t *skeleton = eye_skeleton(model, &res);
    if (!skeleton) return NULL;
    const uint8_t *layout = object(res, 0x20, 0x40);
    unsigned count = u32(skeleton, 0x50) & 0xffff;
    if (count == 0 || count > 128 || count != (u32(layout, 0x3c) & 0xffff) ||
        u64(skeleton, 0x10) != u64(layout, 0x18)) return NULL;
    const uint8_t *bones = object(skeleton, 0x10, count*0x50);
    const uint8_t *world = object(skeleton, 0x20, count*0x40);
    for (unsigned i=0; bones && world && i<count; i++) {
        const uint8_t *name = resource_name(u64(bones+i*0x50, 0), 7);
        if (name && !memcmp(name, "\004\000Head", 7)) return world+i*0x40;
    }
    return NULL;
}

static const uint8_t *eye_driver(const uint8_t *racer) {
    const uint8_t *driver = racer ? object(racer, 0x10, 0x50) : NULL;
    if (!driver) return NULL;
    uint64_t type = u64(driver, 0);
    if ((type != MAIN_BASE + 0x11b90d0 && type != MAIN_BASE + 0x11b8fe0) ||
        u64(driver, 0x18) != (uintptr_t)racer || u64(driver, 0x20) != u64(racer, 8)) return NULL;
    return driver;
}

static bool eye_trick(const uint8_t *driver, uint32_t flags) {
    return (flags & 0x20000) || trick_weight(driver) > 0.f;
}

static bool eye_chassis(const uint8_t *kart, float axes[3][3], float anchor[3]) {
    const uint8_t *visual = object(kart, 0x50, 0xa0);
    if (!visual || u64(visual, 0) != MAIN_BASE + 0x11b9c88 ||
        u64(visual, 8) != (uintptr_t)kart) return false;
    for (int i=0; i<3; i++) {
        anchor[i] = f32(visual, 0x94+4*i);
        if (!(fabsf(anchor[i]-f32(kart, 0x2a8+4*i)) <= 30.f)) return false;
        for (int axis=0; axis<3; axis++) axes[axis][i] = f32(visual, 0x70+12*axis+4*i);
    }
    for (int a=0; a<3; a++) {
        for (int b=0; b<=a; b++) {
            float dot = 0.f;
            for (int i=0; i<3; i++) dot += axes[a][i]*axes[b][i];
            if (!(fabsf(dot-(a==b ? 1.f : 0.f)) < .02f)) return false;
        }
    }
    return true;
}

// Both the Pupil model and Head bone use local X up and Y forward.
static bool eye_pose(const uint8_t *driver, const uint8_t *kart, const uint8_t *body,
                     bool render, bool trick, float pose[9]) {
    static _Thread_local struct {
        const uint8_t *model;
        bool visual;
        float position[3], mount[3];
    } history[2];
    const uint8_t *model = object(driver, 0x48, 0x108);
    const uint8_t *res;
    const uint8_t *skeleton = eye_skeleton(model, &res);
    const uint8_t *text = skeleton ? resource_name(u64(res, 0x10), 8) : NULL;
    bool pupil = text && !memcmp(text, "\005\000Pupil", 8) && (u32(skeleton, 0x50) & 0xffff) == 1;
    const uint8_t *world = pupil ? object(skeleton, 0x20, 0x40) : NULL;
    float radius = world ? f32(model, 0x4c) : 0.f;
    pupil = world && radius > 0.f && radius < 40.f;
    bool cannon = eased_driver_eyes && (u32(kart, 0x1cc) & 0x30) == 0x30;
    if (!pupil || cannon) {
        // During cannon flight the pupil bounds can lag behind the animated
        // head by a full step. Use the same bone-based mount as rigs without pupils.
        const uint8_t *rider_model = object(driver, 0x40, 0x108);
        const uint8_t *head = driver_head_matrix(rider_model);
        if (head) {
            model = rider_model;
            world = head;
            pupil = false;
            radius = 2.f;
        } else if (!pupil) return false;
    }
    float up2 = 0.f, forward2 = 0.f, dot = 0.f;
    for (int i = 0; i < 3; i++) {
        float up = f32(world, 4*i), forward = f32(world, 0x10 + 4*i);
        float eye = pupil ? f32(model, 0x40 + 4*i) : f32(world, 0x30 + 4*i)+3.f*up+3.f*forward;
        if (!isfinite(eye) || fabsf(eye - f32(kart, 0x2a8 + 4*i)) > 100.f ||
            !isfinite(up) || !isfinite(forward)) return false;
        pose[i] = eye;
        pose[3+i] = forward;
        pose[6+i] = up;
        forward2 += forward*forward;
        up2 += up*up;
        dot += forward*up;
    }
    if (!(up2 > .01f && up2 < 100.f && forward2 > .01f && forward2 < 100.f) ||
        fabsf(dot) > .02f * sqrtf(up2*forward2)) return false;
    bool lock_yaw = eased_driver_eyes && !trick;
    float axes[3][3], anchor[3];
    bool visual = (!raw_driver_eyes || lock_yaw) && eye_chassis(kart, axes, anchor);
    if (raw_driver_eyes) {
        float up_scale = 1.f/sqrtf(up2), forward_scale = 1.f/sqrtf(forward2);
        for (int i=0; i<3; i++) {
            pose[3+i] *= forward_scale;
            pose[6+i] *= up_scale;
        }
        if (lock_yaw) settle_eye_yaw(driver, world, pupil, body, visual ? axes : NULL, pose);
        for (int i=0; i<3; i++) {
            pose[i] += radius*pose[3+i];
            pose[3+i] = pose[i] + 100.f*pose[3+i];
        }
        return true;
    }
    if (render && !visual) return false;
    // Keep the eye and vehicle on the same animated transform. Physics can lead
    // the drawn chassis by a tick and has no record of its extra visual pitch.
    // If that transform is unavailable, carry the last eye sample with physics.
    float travel[3], travel2 = 0.f;
    for (int i = 0; i < 3; i++) {
        if (!visual) anchor[i] = f32(kart, 0x2a8+4*i);
        travel[i] = anchor[i] - history[render].position[i];
        history[render].position[i] = anchor[i];
        travel2 += travel[i]*travel[i];
    }
    bool same_mount = model == history[render].model &&
                      visual == history[render].visual && travel2 < 30.f*30.f;
    history[render].visual = visual;
    history[render].model = model;
    float *mount = history[render].mount;
    float up_scale = 1.f/sqrtf(up2), forward_scale = 1.f/sqrtf(forward2);
    float weight = trick_weight(driver);
    // The glider state (main+0x180fa0) can roll the rider without playing a
    // KartJump clip. Keep the head's up axis and reproject the heading onto it.
    bool gliding = (u32(kart, 0x1cc) & 0x10) != 0;
    float offset[3], direction[3], up[3], direction2 = 0.f, proj = 0.f;
    for (int i=0; i<3; i++) {
        float chassis_up = f32(body, 0x14+4*i), chassis_forward = f32(body, 0x20+4*i);
        if (!visual) {
            axes[1][i] = chassis_up;
            axes[2][i] = chassis_forward;
        }
        offset[i] = pose[i] - anchor[i] + (!visual && same_mount ? travel[i] : 0.f);
        direction[i] = chassis_forward + weight*(pose[3+i]*forward_scale-chassis_forward);
        up[i] = gliding ? pose[6+i]*up_scale : chassis_up + weight*(pose[6+i]*up_scale-chassis_up);
        proj += direction[i]*up[i];
    }
    for (int i=0; i<3; i++) {
        if (gliding) direction[i] -= proj*up[i];
        direction2 += direction[i]*direction[i];
    }
    if (direction2 < .0001f) {
        for (int i=0; i<3; i++)
            direction[i] = gliding || weight >= .5f ? pose[3+i]*forward_scale : f32(body, 0x20+4*i);
        direction2 = 1.f;
    }
    proj = 0.f;
    for (int i=0; i<3; i++) {
        direction[i] /= sqrtf(direction2);
        proj += up[i]*direction[i];
        int j=(i+1)%3, k=(i+2)%3;
        if (!visual) axes[0][i] = axes[1][j]*axes[2][k] - axes[1][k]*axes[2][j];
    }
    // Smooth the mount in kart space. Steering and track banking remain immediate;
    // a small free range absorbs idle motion without pulling the road back and forth.
    float filtered[3]={0}, corrected_up2 = 0.f;
    for (int axis=0; axis<3; axis++) {
        float local = 0.f;
        for (int i=0; i<3; i++) local += offset[i]*axes[axis][i];
        if (!same_mount) mount[axis] = local;
        float delta = local-mount[axis];
        mount[axis] += (1.f-weight)*.08f*copysignf(fmaxf(0.f,fabsf(delta)-.22f*radius),delta);
        float mixed = mount[axis]+weight*(local-mount[axis]);
        for (int i=0; i<3; i++) filtered[i] += mixed*axes[axis][i];
        up[axis] -= proj*direction[axis];
        corrected_up2 += up[axis]*up[axis];
    }
    if (corrected_up2 < .0001f) {
        // Opposite axes can cancel at half weight during a roll. The animated
        // mount is still valid, so use an orientation from one side of the blend.
        bool animated = weight >= .5f;
        for (int i=0; i<3; i++) {
            direction[i] = animated ? pose[3+i]*forward_scale : f32(body, 0x20+4*i);
            up[i] = animated ? pose[6+i]*up_scale : f32(body, 0x14+4*i);
        }
        corrected_up2 = 1.f;
    }
    for (int i = 0; i < 3; i++) {
        pose[i] = anchor[i] + filtered[i] + radius*direction[i];
        pose[3+i] = pose[i] + 100.f*direction[i];
        pose[6+i] = up[i]/sqrtf(corrected_up2);
    }
    return true;
}

// The guest has finished the forward chase solver. Only its published local driver's
// eye, target and up are replaced; the rear parameter and the camera's FOV are separate.
void mk8_first_person_pose(uint64_t address) {
    if ((!first_person && !pause_camera) || !address) return;
    unsigned seat = 0;
    if (pause_camera) {
        while (seat < 4 && atomic_load(&camera_owners[seat]) != address) seat++;
        if (seat == 4) return;
    } else if (atomic_load(&driver_distance) >> 16 != address) return;
    enum CameraView mode = camera_choice(seat);
    if (mode == THIRD_PERSON) return;
    uint8_t *owner = mk8_ultrawide_memory(address, 0xca, false);
    if (!owner || u64(owner, 0) != MAIN_BASE + 0x11b9c30 || u64(owner, 8) != MAIN_BASE + 0x11b9c50 ||
        u32(owner, 0x10) != 1 || !owner[0xc8] || owner[0xc9]) return;
    uint8_t *racer = object(owner, 0xb0, 0x48);
    uint8_t *kart = racer ? object(racer, 8, 0x2b4) : NULL;
    uint8_t *body = kart ? object(kart, 0x28, 0x2c) : NULL;
    if (!body || u64(kart, 0) != MAIN_BASE + 0x11bace0 || u64(body, 0) != MAIN_BASE + 0x11baee0) return;
    float pose[9], up_length = 0.f, forward_length = 0.f, dot = 0.f;
    for (int i = 0; i < 3; i++) {
        float position = f32(kart, 0x2a8 + 4*i);
        float up = f32(body, 0x14 + 4*i), forward = f32(body, 0x20 + 4*i);
        if (!isfinite(position) || fabsf(position) > 1.e6f || !isfinite(up) || !isfinite(forward)) return;
        up_length += up*up;
        forward_length += forward*forward;
        dot += up*forward;
        pose[i] = position + 16.f*up + 12.f*forward;
        pose[3+i] = pose[i] + 100.f*forward - 4.f*up;
        pose[6+i] = up;
    }
    if (fabsf(up_length-1.f) > .02f || fabsf(forward_length-1.f) > .02f || fabsf(dot) > .02f) return;
    if (mode == CHARACTER_VIEW) {
        float eye_pose_data[9];
        const uint8_t *driver = eye_driver(racer);
        if (driver && eye_pose(driver, kart, body, false,
                               eased_driver_eyes && eye_trick(driver, u32(kart, 0x1cc)), eye_pose_data))
            memcpy(pose, eye_pose_data, sizeof pose);
        eye_look(pose, address, seat, atomic_load(&eyes[seat].forward));
    } else if (first_person_toggle || pause_camera) eye_look(pose, address, seat, false);
    uint8_t *out = mk8_ultrawide_memory(address + 0x14, sizeof pose, true);
    if (out) memcpy(out, pose, sizeof pose);
}

static uint64_t racer_camera_owner(const uint8_t *controller, unsigned racer_index, uint64_t selected,
                                   bool *forward) {
    unsigned offset = 0x3d0+0x28*racer_index;
    uint64_t parameter = u64(controller, offset);
    if (parameter < 8) return 0;
    const uint8_t *owner = mk8_ultrawide_memory(parameter-8, 0xb8, false);
    const uint8_t *racer = owner ? object(owner, 0xb0, 0x48) : NULL;
    if (!racer || u32(racer, 0x40) != racer_index || u64(owner, 0) != MAIN_BASE+0x11b9c30 ||
        u64(owner, 8) != MAIN_BASE+0x11b9c50 || u32(owner, 0x10) != 1) return 0;
    if (selected != parameter && !(selected == parameter+0x38 && u64(controller, offset+8) == selected &&
        u64(controller, offset+0x18) == parameter-8+0xca &&
        mk8_ultrawide_memory(parameter-8, 0xcb, false) && owner[0xca] == 1 &&
        u64(owner, 0x40) == MAIN_BASE+0x11b9c50 && u32(owner, 0x48) == 1)) return 0;
    *forward = selected == parameter;
    return parameter-8;
}

static bool solo_camera(const uint8_t *root, const uint8_t *context, const uint8_t *manager,
                        bool check_aspect, uint64_t *driver_owner, bool *forward,
                        const uint8_t **driver_scene) {
    uint8_t *node = object(root, 0x20, 0x10);
    uint8_t *scene = node ? object(node, 8, 0x248) : NULL;
    if (!scene || u32(scene, 0x180) != 4 || u32(scene, 0x184) != 4 || u32(scene, 0x17c) != 3 ||
        scene[0x234] || u32(scene, 0x238) || u32(scene, 0x240)) return false;
    // The persistent root's rules and SystemEngine's viewport configuration are distinct objects.
    uint8_t *config = object(context, 0x240, 0x18);
    uint8_t *rules = config ? object(config, 0x10, 0x1a0) : NULL;
    uint8_t *system = object(context, 0x190, 0x800);
    uint8_t *view = system ? object(system, 0x7f8, 0xe0) : NULL;
    uint32_t kind = rules ? u32(rules, 8) : UINT32_MAX;
    // MK8 4.0.1 assigns the five local battle rules consecutive IDs, starting with Coin Runners.
    bool battle = kind == 3 && u32(rules, 0xc) <= 4 && rules[0x27] <= 1;
    if (!rules || (kind != 0 && kind != 1 && kind != 2 && !battle) || (kind == 1 && rules[0x27] > 1) ||
        u32(rules, 0x188) != 1 || !view ||
        u32(view, 0xcc) != 0 || u32(view, 0xb0) != 0 ||
        u32(view, 0x40) != 1) return false;
    // Worldwide VS assigns a race-grid slot independently of the local viewport number.
    uint32_t slot = u32(view, 0x4c);
    if (slot >= 12 || (slot && (kind != 1 || rules[0x27] || u32(view, 0x48) != slot ||
        u32(rules, 0x180) > 12 || slot >= u32(rules, 0x180)))) return false;
    for (unsigned i = 1; i < 4; i++)
        if (u32(view, 0xb0 + 4*i) != UINT32_MAX || u32(view, 0x40 + 0x18*i)) return false;
    if (u32(view, 0xa0)) return false;
    uint8_t *engine = object(scene, 0x1c0, 0x200);
    uint8_t *controller = engine ? object(engine, 0x1f8, 0xb00) : NULL;
    if (!controller || u64(controller, 0) != MAIN_BASE + 0x11b88e0 ||
        u64(controller, 0x60) != (uint64_t)(uintptr_t)manager + 0x958 ||
        u64(controller, 0x68) != (uint64_t)(uintptr_t)manager + 0x978 ||
        u32(controller, 0x80) < 1 || u32(controller, 0x80) > 16) return false;
    uint64_t tail = u64(controller, 0x78);
    uint8_t *selection = tail >= 0x10 ? mk8_ultrawide_memory(tail - 0x10, 0x20, false) : NULL;
    if (!selection) return false;
    uint64_t selected = u64(selection, 0);
    uint8_t *external = mk8_ultrawide_memory(selected, 0xc, false);
    if (external && u64(external, 0) == MAIN_BASE + 0x12c7778 && u32(external, 8) == 0) {
        if (!check_aspect || slot != 0 || battle || (kind == 1 && rules[0x27])) return false;
        // This owner serves other sequences; only GP/VS flyovers and GP/VS/TT close-ups are verified.
        uint8_t *race = object(scene, 0x1b0, 0x230);
        uint8_t *registry = race ? object(race, 0x228, 0x48) : NULL;
        if (u32(view, 0x48) != 0 ||
            u32(selection, 8) != 20 || u32(selection, 0xc) != 2 ||
            !registry || u64(registry, 0) != MAIN_BASE + 0x11b8db0 ||
            u32(registry, 0x38) != 4 || u32(registry, 0x3c) != 4) return false;
        uint8_t *owners = object(registry, 0x40, 4*8);
        uint8_t *owner = owners ? object(owners, 0, 0x128) : NULL;
        uint64_t address = (uint64_t)(uintptr_t)owner;
        if (!owner || u64(owner, 0) != MAIN_BASE + 0x11b8d50 || u32(owner, 8) != 0 ||
            selected != address + 0x10 || u64(owner, 0x10) != MAIN_BASE + 0x12c7778 ||
            u32(owner, 0x18) != 0 || u64(owner, 0x20) != address + 0x30 ||
            u64(owner, 0x30) != MAIN_BASE + 0x12afde8 ||
            u64(manager, 0x958) != address + 0x30 || u64(manager, 0x978) != u64(owner, 0x28) ||
            u32(owner, 0xd8) != 9) return false;
        uint32_t mode = u32(owner, 0xe8);
        if ((mode != 2 && mode != 3) || (kind == 2 && mode != 3) || u32(owner, 0xec) != mode) return false;
        bool flyover = mode == 2;
        if (u32(view, 0xd8) != (flyover ? 4u : 3u) ||
            u32(view, 0x44) != (flyover ? 2u : 1u) || manager[0x9d7] != (flyover || kind == 2 ? 1 : 0) ||
            (!flyover && !mk8_ultrawide_memory(address, 0x138, false))) return false;
        uint8_t *modes = object(owner, 0xe0, 9*8);
        uint8_t *camera = modes ? object(modes, mode*8, 0x10) : NULL;
        uint8_t *source = object(owner, 0x28, 0xc0);
        return camera && (uint64_t)(uintptr_t)camera == u64(owner, flyover ? 0x120 : 0x130) &&
            u64(camera, 0) == MAIN_BASE + (flyover ? 0x11b8ed8 : 0x12c7e68) && u64(camera, 8) == address &&
            source && u64(source, 0) == MAIN_BASE + 0x12b0050 && f32(source, 0xb0) == 4.f/3.f &&
            (mk8_ultrawide_hud_ready(flyover) ||
             (flyover && u32(view, 0xd4) == 3 && mk8_ultrawide_hud_handoff_ready()));
    }
    if (u32(view, 0xd8) != 3 ||
        u64(manager, 0x958) != (uint64_t)(uintptr_t)controller + 0x5b0 ||
        u64(manager, 0x978) != (uint64_t)(uintptr_t)controller + 0x730) return false;
    *driver_owner = racer_camera_owner(controller, slot, selected, forward);
    if (!*driver_owner) return false;
    *driver_scene = scene;
    return check_aspect && mk8_ultrawide_hud_ready(false);
}

// Vulkan frame generation interpolates the placed window image (nvn/vulkan/device.c), and toolchain/output_aspect.py
// drops its history when the framing changes, so the wide camera stays on. Metal's replay mode re-runs the game's
// commands for the in-between frame and keeps 16:9.
static bool framegen_allows_wide(void) {
#ifdef __APPLE__
    return g_settings.frame_gen != FRAMEGEN_REPLAY;
#else
    return true;
#endif
}

static uint64_t update_camera(uint64_t manager_address, bool check_distance, bool *forward,
                              const uint8_t **driver_scene) {
    bool requested = g_settings.aspect == ASPECT_ULTRAWIDE || (enabled && g_settings.aspect == ASPECT_UNLOCKED);
    atomic_store(&producer, requested || enabled ? 16.0/9.0 : 0);
    if (!requested && !changed_projection && !check_distance) return 0;
    double wide = atomic_load(&drawable);
    uint64_t previous = changed_projection;
    float previous_aspect = changed_aspect;
    changed_projection = 0;
    uint8_t *slot = mk8_ultrawide_memory(MAIN_BASE + 0x1358c70, 8, false);
    uint8_t *root = slot ? object(slot, 0, 0x30) : NULL;
    uint8_t *context = root ? object(root, 0x28, 0x248) : NULL;
    uint8_t *engine = context ? object(context, 0x1a0, 0x428) : NULL;
    uint8_t *manager = mk8_ultrawide_memory(manager_address, 0xc78, false);
    if (!engine || !manager || u64(engine, 0x420) != manager_address ||
        u32(manager, 0x120) < 1 || u32(manager, 0x120) > 16 || u32(manager, 0x9c0) != 0) return 0;
    uint8_t *layers = object(manager, 0x128, u32(manager, 0x120)*8);
    uint8_t *layer = layers ? object(layers, 0, 0x80) : NULL;
    uint64_t projection_address = manager_address + 0x238;
    uint8_t *projection = mk8_ultrawide_memory(projection_address, 0xc0, true);
    if (!layer || !projection || u64(layer, 0x70) != projection_address ||
        u64(projection, 0) != MAIN_BASE + 0x12b0050) return 0;
    float x0 = f32(layer, 0x30), y0 = f32(layer, 0x34), x1 = f32(layer, 0x38), y1 = f32(layer, 0x3c);
    if (!isfinite(x0) || !isfinite(y0) || !isfinite(x1) || !isfinite(y1) ||
        x0 != 0.f || y0 != 0.f || x1 < 1.f || x1 > 3840.f || y1 < 1.f || y1 > 2160.f) return 0;
    float baseline = (x1 - x0)/(y1 - y0), aspect = f32(projection, 0xb0);
    bool solo_layer = x1 == 1280.f && y1 == 720.f && u32(manager, 0x9bc) == 0 &&
        manager[0x9d4] == 1 && u64(layer, 0x68) == u64(manager, 0x958);
    bool eligible = solo_layer && requested && !mk8_settings_page_active() && wide > 16.0/9.0 && framegen_allows_wide() &&
        valid_depth(f32(projection, 0x98), f32(projection, 0x9c)) &&
        isfinite(f32(projection, 0xa0)) && f32(projection, 0xa0) >= 0.5f && f32(projection, 0xa0) <= 1.6f &&
        f32(projection, 0xa4) > 0.f && f32(projection, 0xa4) <= 1.f &&
        f32(projection, 0xa8) > 0.f && f32(projection, 0xa8) <= 1.f &&
        f32(projection, 0xac) > 0.f && f32(projection, 0xac) <= 2.f &&
        f32(projection, 0xb4) == 0.f && f32(projection, 0xb8) == 0.f &&
        (aspect == baseline || (previous == projection_address && aspect == previous_aspect));
    uint64_t driver_owner = 0;
    if (eligible || (solo_layer && check_distance))
        eligible = solo_camera(root, context, manager, eligible, &driver_owner, forward, driver_scene);
    // Only the currently validated owner can be restored; a prior scene's pointer is never dereferenced.
    bool restore = previous == projection_address && aspect == previous_aspect;
    float target = eligible ? (float)wide : baseline;
    if ((eligible || restore) && aspect != target) {
        memcpy(projection + 0xb0, &target, sizeof target);
        projection[8] = 1;
    }
    changed_projection = eligible ? projection_address : 0;
    changed_aspect = eligible ? target : 0.f;
    if (eligible) atomic_store(&producer, wide);
    return driver_owner;
}

static unsigned collect_item_models(EyeView *eye, const uint8_t *item, uint64_t kart, unsigned count) {
    if (!item || u64(item, 0x48) != kart) return count;
    const uint8_t *group = object(item, 0x98, 0xa0);
    if (!group || u64(group, 0) != MAIN_BASE+0x12b51b0) return count;
    // The native group traversal (main+0x6906ec) clamps the 16-bit used
    // count to capacity and steps by 0x38 bytes.
    unsigned used = u32(group, 0x9c) & 0xffff, capacity = u32(group, 0x20);
    if (used > capacity) used = capacity;
    if (!used || used > sizeof eye->items/sizeof *eye->items - count) return count;
    const uint8_t *models = object(group, 0x28, used*0x38);
    for (unsigned i=0; models && i<used; i++)
        atomic_store(&eye->items[count++], u64(models, i*0x38));
    return count;
}

static void update_held_item(EyeView *eye, const uint8_t *scene, const uint8_t *racer) {
    const uint8_t *race = scene && racer ? object(scene, 0x1b0, 0x248) : NULL;
    const uint8_t *director = race ? object(race, 0x240, 0xf0) : NULL;
    unsigned count = 0;
    if (director && u64(director, 0) == MAIN_BASE + 0x11ad188) {
        // ItemDirector selects ItemOwner by racer index (main+0x2498).
        unsigned owners = u32(director, 0xe0), index = u32(racer, 0x40);
        const uint8_t *table = owners <= 12 && index < owners ? object(director, 0xe8, owners*8) : NULL;
        const uint8_t *owner = table ? object(table, index*8, 0xc4) : NULL;
        if (owner && u64(owner, 0) == MAIN_BASE+0x11b2b70 && u32(owner, 0x40) == index) {
            uint64_t kart = u64(owner, 0x48);
            if (kart) {
                // +0x78 holds a single equipped or trailing item. The eight
                // slots at +0x80 hold items assigned the orbiting state.
                const uint8_t *item = object(owner, 0x78, 0xa0);
                if (item && (item[0x71] == 1 || item[0x71] == 2))
                    count = collect_item_models(eye, item, kart, count);
                if (u32(owner, 0xc0)) {
                    for (unsigned i=0; i<8; i++) {
                        item = object(owner, 0x80+8*i, 0xa0);
                        if (item && item[0x71] == 6) count = collect_item_models(eye, item, kart, count);
                    }
                }
            }
        }
    }
    atomic_store(&eye->item_count, count);
}

static bool mk8_driver_eye_hide_shape_in_view(uint64_t address, unsigned seat) {
    if (seat >= 4 || camera_choice(seat) != CHARACTER_VIEW) return false;
    EyeView *eye = &eyes[seat];
    if (!atomic_load(&eye->forward)) return false;
    const uint8_t *shape = mk8_ultrawide_memory(address, 0x10, false);
    if (!shape || u64(shape, 0) != MAIN_BASE + 0x12b59c8) return false;
    uint64_t model = u64(shape, 8);
    if (!model) return false;
    if (model == atomic_load(&eye->rider) || model == atomic_load(&eye->pupils)) return true;
    unsigned count = atomic_load(&eye->item_count);
    for (unsigned i=0; i<count; i++)
        if (model == atomic_load(&eye->items[i])) return true;
    return false;
}

bool mk8_driver_eye_hide_shape(uint64_t address) {
    return !atomic_load(&camera_split) && mk8_driver_eye_hide_shape_in_view(address, 0);
}

bool mk8_driver_eye_hide_draw(uint64_t address, unsigned view) {
    return atomic_load(&camera_split) && mk8_driver_eye_hide_shape_in_view(address, view);
}

// Accessed under the render-manager mutex.
static struct {
    const uint8_t *chassis, *reference_chassis;
    uint64_t time;
    float position[3], height, pitch, reference_height;
} idle_eyes[4];

static float stabilize_eye_bob(unsigned seat, const uint8_t *driver, const uint8_t *kart,
                               const uint8_t *body, bool gliding, float pose[9]) {
    const uint8_t *chassis = object(kart, 0x50, 0xa0);
    // main+0x18a3d0 sets the contact byte from the terrain query. The rider
    // can use the drive loop while stopped, so also check chassis movement.
    if (!chassis || u64(chassis, 0) != MAIN_BASE + 0x11b9c88 ||
        u64(chassis, 8) != (uintptr_t)kart ||
        (!eased_driver_eyes && (body[0x20c] != 1 || !driver_can_settle(driver)))) {
        idle_eyes[seat].chassis = NULL;
        return 0.f;
    }
    float up[3], origin[3], up2 = 0.f, height = 0.f, movement2 = 0.f, elevation = 0.f;
    for (int i=0; i<3; i++) {
        up[i] = f32(chassis, 0x7c+4*i);
        origin[i] = f32(chassis, 0x94+4*i);
        float movement = origin[i]-idle_eyes[seat].position[i];
        up2 += up[i]*up[i];
        height += (pose[i]-origin[i])*up[i];
        movement2 += movement*movement;
        elevation += (pose[3+i]-pose[i]) * .01f * up[i];
    }
    if (!(fabsf(up2-1.f) < .02f && fabsf(height) < 100.f)) {
        idle_eyes[seat].chassis = NULL;
        return 0.f;
    }
    // Measure the animated head before right-stick look is applied to the view.
    float pitch = asinf(fmaxf(-1.f, fminf(1.f, elevation))), pitch_trim = 0.f;
    uint64_t now = plat_now_ns(), elapsed = now-idle_eyes[seat].time;
    bool stopped = movement2 < .05f*.05f;
    float max_movement2 = gliding ? 100.f*100.f : eased_driver_eyes ? 30.f*30.f : .05f*.05f;
    if (idle_eyes[seat].chassis != chassis || elapsed > 100000000 || !(movement2 < max_movement2) ||
        fabsf(height-idle_eyes[seat].height) > .65f) {
        idle_eyes[seat].height = height;
        idle_eyes[seat].pitch = pitch;
    } else {
        // A four times longer time constant passes roughly a quarter of the
        // old idle bob at animation frequencies.
        float time_constant = eased_driver_eyes && stopped ? 1400000000.f : 350000000.f;
        float blend = 1.f-expf(-(float)elapsed/time_constant);
        idle_eyes[seat].height += (height-idle_eyes[seat].height)*blend;
        float height_limit = eased_driver_eyes ? .45f : .3f;
        float correction = fmaxf(-height_limit, fminf(height_limit, idle_eyes[seat].height-height));
        for (int i=0; i<3; i++) pose[i] += correction*up[i];
        if (fabsf(pitch-idle_eyes[seat].pitch) > .14f) idle_eyes[seat].pitch = pitch;
        else idle_eyes[seat].pitch += (pitch-idle_eyes[seat].pitch)*blend;
        pitch_trim = fmaxf(-.10f, fminf(.10f, idle_eyes[seat].pitch-pitch));
    }
    idle_eyes[seat].chassis = chassis;
    idle_eyes[seat].time = now;
    memcpy(idle_eyes[seat].position, origin, sizeof origin);
    if (eased_driver_eyes && body[0x20c] == 1 && idle_eyes[seat].height > 4.f && idle_eyes[seat].height < 20.f) {
        idle_eyes[seat].reference_chassis = chassis;
        idle_eyes[seat].reference_height = idle_eyes[seat].height;
    }
    return pitch_trim;
}

// Camera matrices are row-major. Quaternions here store x, y, z, w.
static void eye_rotation_quaternion(const float axes[3][3], float q[4]) {
    float trace = axes[0][0] + axes[1][1] + axes[2][2];
    if (trace > 0.f) {
        float scale = 2.f*sqrtf(trace + 1.f);
        for (int i=0; i<3; i++) {
            int j=(i+1)%3, k=(i+2)%3;
            q[i] = (axes[k][j]-axes[j][k])/scale;
        }
        q[3] = .25f*scale;
    } else {
        int i = axes[1][1] > axes[0][0] ? 1 : 0;
        if (axes[2][2] > axes[i][i]) i = 2;
        int j=(i+1)%3, k=(i+2)%3;
        float scale = 2.f*sqrtf(1.f+axes[i][i]-axes[j][j]-axes[k][k]);
        q[i] = .25f*scale;
        q[j] = (axes[j][i]+axes[i][j])/scale;
        q[k] = (axes[k][i]+axes[i][k])/scale;
        q[3] = (axes[k][j]-axes[j][k])/scale;
    }
}

// The render hook serializes the pose in chassis space, so a moving or turning
// vehicle carries the camera immediately, including during cannon launches.
static struct {
    const uint8_t *chassis;
    uint64_t time;
    float anchor[3], offset[3], rotation[4];
} eased_eyes[4];

static bool ease_eye_pose(unsigned seat, const uint8_t *kart, float pose[9], float axes[3][3], float pitch_trim,
                          bool cannon) {
    const uint8_t *chassis = object(kart, 0x50, 0xa0);
    if (!chassis || u64(chassis, 0) != MAIN_BASE + 0x11b9c88 || u64(chassis, 8) != (uintptr_t)kart)
        return false;
    float anchor[3], basis[3][3], offset[3] = {0}, movement2 = 0.f;
    for (int i=0; i<3; i++) {
        anchor[i] = f32(chassis, 0x94+4*i);
        if (!(fabsf(anchor[i]-f32(kart, 0x2a8+4*i)) < 100.f && fabsf(pose[i]-anchor[i]) < 100.f))
            return false;
        for (int axis=0; axis<3; axis++) basis[axis][i] = f32(chassis, 0x70+12*axis+4*i);
        float movement = anchor[i]-eased_eyes[seat].anchor[i];
        movement2 += movement*movement;
    }
    float target_axes[3][3] = {{0}};
    for (int a=0; a<3; a++) {
        for (int b=0; b<=a; b++) {
            float dot = 0.f;
            for (int i=0; i<3; i++) dot += basis[a][i]*basis[b][i];
            if (!(fabsf(dot-(a==b ? 1.f : 0.f)) < .02f)) return false;
        }
        for (int i=0; i<3; i++) {
            offset[a] += (pose[i]-anchor[i])*basis[a][i];
            for (int row=0; row<3; row++) target_axes[row][a] += axes[row][i]*basis[a][i];
        }
    }
    if (pitch_trim != 0.f) {
        float c = cosf(pitch_trim), s = sinf(pitch_trim);
        for (int i=0; i<3; i++) {
            float up = target_axes[1][i], back = target_axes[2][i];
            target_axes[1][i] = c*up+s*back;
            target_axes[2][i] = c*back-s*up;
        }
    }
    float q[4], norm2 = 0.f, alignment = 0.f;
    eye_rotation_quaternion(target_axes, q);
    uint64_t now = plat_now_ns(), elapsed = now-eased_eyes[seat].time;
    bool carry = eased_eyes[seat].chassis == chassis && elapsed <= 100000000 && movement2 < 100.f*100.f;
    if (carry) {
        if (cannon) {
            float change2 = 0.f;
            for (int i=0; i<3; i++) {
                float delta = offset[i]-eased_eyes[seat].offset[i];
                change2 += delta*delta;
            }
            // In the cannon a delayed head update can land a full tick behind
            // the drawn chassis. Keep the previous local pose through that sample.
            if (change2 > 12.f*12.f) {
                memcpy(offset, eased_eyes[seat].offset, sizeof offset);
                memcpy(q, eased_eyes[seat].rotation, sizeof q);
            }
        }
        for (int i=0; i<4; i++) alignment += q[i]*eased_eyes[seat].rotation[i];
        // Match quaternion signs so the blend stays continuous through a roll.
        float angle = 2.f*acosf(fminf(1.f, fabsf(alignment)));
        float response = 1.f+.35f*log1pf(angle/.34906585f);
        float blend = 1.f-expf(-(float)elapsed/60000000.f);
        float rotation_blend = 1.f-expf(-response*(float)elapsed/60000000.f);
        for (int i=0; i<4; i++) {
            float goal = alignment < 0.f ? -q[i] : q[i];
            q[i] = eased_eyes[seat].rotation[i] + rotation_blend*(goal-eased_eyes[seat].rotation[i]);
        }
        for (int i=0; i<3; i++) offset[i] = eased_eyes[seat].offset[i] + blend*(offset[i]-eased_eyes[seat].offset[i]);
    }
    for (int i=0; i<4; i++) norm2 += q[i]*q[i];
    if (!(norm2 > .25f && norm2 < 2.f)) return false;
    for (int i=0; i<4; i++) q[i] /= sqrtf(norm2);
    for (int i=0; i<3; i++) {
        int j=(i+1)%3, k=(i+2)%3;
        target_axes[i][i] = 1.f-2.f*(q[j]*q[j]+q[k]*q[k]);
        target_axes[i][j] = 2.f*(q[i]*q[j]-q[k]*q[3]);
        target_axes[i][k] = 2.f*(q[i]*q[k]+q[j]*q[3]);
    }
    for (int i=0; i<3; i++) {
        pose[i] = anchor[i];
        for (int row=0; row<3; row++) axes[row][i] = 0.f;
        for (int a=0; a<3; a++) {
            pose[i] += offset[a]*basis[a][i];
            for (int row=0; row<3; row++) axes[row][i] += target_axes[row][a]*basis[a][i];
        }
    }
    eased_eyes[seat].chassis = chassis;
    eased_eyes[seat].time = now;
    memcpy(eased_eyes[seat].anchor, anchor, sizeof anchor);
    memcpy(eased_eyes[seat].offset, offset, sizeof offset);
    memcpy(eased_eyes[seat].rotation, q, sizeof q);
    return true;
}

static bool head_view_axes(const float pose[9], float axes[3][3]) {
    float back2 = 0.f, right2 = 0.f;
    for (int i=0; i<3; i++) {
        axes[2][i] = (pose[i]-pose[3+i])*.01f;
        back2 += axes[2][i]*axes[2][i];
    }
    if (!(fabsf(back2-1.f) < .02f)) return false;
    float back_scale = 1.f/sqrtf(back2);
    for (int i=0; i<3; i++) axes[2][i] *= back_scale;
    for (int i=0; i<3; i++) {
        int j=(i+1)%3, k=(i+2)%3;
        axes[0][i] = pose[6+j]*axes[2][k]-pose[6+k]*axes[2][j];
        right2 += axes[0][i]*axes[0][i];
    }
    if (!(fabsf(right2-1.f) < .02f)) return false;
    float right_scale = 1.f/sqrtf(right2);
    for (int i=0; i<3; i++) axes[0][i] *= right_scale;
    for (int i=0; i<3; i++) {
        int j=(i+1)%3, k=(i+2)%3;
        axes[1][i] = axes[2][j]*axes[0][k]-axes[2][k]*axes[0][j];
    }
    return true;
}

static void clear_trick_chassis(unsigned seat, const uint8_t *kart, float pose[9], const float back[3]) {
    const uint8_t *chassis = object(kart, 0x50, 0xa0);
    if (!chassis || u64(chassis, 0) != MAIN_BASE + 0x11b9c88 || u64(chassis, 8) != (uintptr_t)kart)
        return;
    float up[3], up2 = 0.f, height = 0.f, down = 0.f;
    for (int i=0; i<3; i++) {
        float anchor = f32(chassis, 0x94+4*i);
        if (!(fabsf(anchor-f32(kart, 0x2a8+4*i)) < 30.f)) return;
        up[i] = f32(chassis, 0x7c+4*i);
        up2 += up[i]*up[i];
        height += (pose[i]-anchor)*up[i];
        down += back[i]*up[i];
    }
    if (!(fabsf(up2-1.f) < .02f)) return;
    float usual_height = idle_eyes[seat].reference_chassis == chassis ? idle_eyes[seat].reference_height : 8.f;
    // shortcut: approximate the near view's clearance over the cockpit in
    // chassis space. Use the rendered hull if a kart still cuts into the view.
    float lift = usual_height*.75f - height + 6.f*fmaxf(0.f, down);
    if (!(lift > 0.f && lift < 16.f)) return;
    for (int i=0; i<3; i++) pose[i] += lift*up[i];
}

// Owned by the render hook, like the eased pose.
static struct {
    const uint8_t *chassis;
    uint64_t time;
    float lift;
} cockpit_clearance[4];

static float cockpit_shape_lift(const uint8_t *shape, const uint8_t *world, unsigned bones,
                                const float origin[3], const float basis[3][3],
                                const float near_min[3], const float near_max[3]) {
    unsigned bone = u32(shape, 0x60) & 0xffff;
    const uint8_t *box = object(shape, 0x40, 24);
    if (!box || bone >= bones) return 0.f;
    const uint8_t *matrix = world+bone*0x40;
    float center[3], extent[3], directions[3][3];
    for (int i=0; i<3; i++) {
        center[i] = f32(matrix, 0x30+4*i)-origin[i];
        extent[i] = f32(box, 0x0c+4*i);
        if (!(extent[i] >= 0.f && extent[i] < 40.f && fabsf(f32(box, 4*i)) < 40.f &&
              fabsf(center[i]) < 30.f)) return 0.f;
        float length2 = 0.f;
        for (int j=0; j<3; j++) {
            directions[i][j] = f32(matrix, 0x10*i+4*j);
            length2 += directions[i][j]*directions[i][j];
        }
        if (!(length2 > .1f && length2 < 4.f)) return 0.f;
    }
    float lift = 0.f;
    for (int axis=0; axis<3; axis++) {
        float middle = 0.f, half = 0.f;
        for (int i=0; i<3; i++) {
            middle += center[i]*basis[axis][i];
            float scale = 0.f;
            for (int j=0; j<3; j++) scale += directions[i][j]*basis[axis][j];
            middle += f32(box, 4*i)*scale;
            half += extent[i]*fabsf(scale);
        }
        float low = middle-half-.5f, high = middle+half+.5f;
        if (!(near_max[axis] >= low && near_min[axis] <= high)) return 0.f;
        if (axis == 1) lift = high-near_min[axis];
    }
    return lift < 16.f ? lift : 0.f;
}

static void clear_ground_cockpit(unsigned seat, const uint8_t *projection, float pose[9], const float axes[3][3]) {
    // ease_eye_pose has just validated the visible chassis and its basis.
    const uint8_t *chassis = eased_eyes[seat].chassis;
    const uint8_t *group = object(chassis, 0x10, 0x30);
    const uint8_t *models = group ? object(group, 0x28, 8) : NULL;
    const uint8_t *model = models ? object(models, 0, 0x108) : NULL;
    const uint8_t *res;
    const uint8_t *skeleton = eye_skeleton(model, &res);
    if (!skeleton || !mk8_ultrawide_memory((uintptr_t)res, 0x70, false) ||
        !projection || u64(projection, 0) != MAIN_BASE + 0x12b0050) {
        cockpit_clearance[seat].chassis = NULL;
        return;
    }
    const uint8_t *name = resource_name(u64(res, 0x10), 9);
    unsigned bones = u32(skeleton, 0x50) & 0xffff;
    unsigned count = u32(res, 0x68) >> 16;
    const uint8_t *shapes = count && count <= 32 ? object(res, 0x30, count*0x70) : NULL;
    const uint8_t *world = bones && bones <= 64 ? object(skeleton, 0x20, bones*0x40) : NULL;
    float near_clip = f32(projection, 0x98), fov = f32(projection, 0xa0), aspect = f32(projection, 0xb0);
    if (!name || name[0] < 7 || name[1] || memcmp(name+2, "Body", 4) ||
        (name[6] != 'K' && name[6] != 'B' && name[6] != 'V') || name[7] != '_' ||
        !shapes || !world || !(near_clip > 0.f && near_clip <= 8.f &&
        fov >= .5f && fov <= 1.6f && aspect > 1.f && aspect <= 4.f)) {
        cockpit_clearance[seat].chassis = NULL;
        return;
    }
    float origin[3], basis[3][3], near_min[3], near_max[3];
    float half_height = near_clip*tanf(fov*.5f);
    for (int i=0; i<3; i++) origin[i] = f32(chassis, 0x94+4*i);
    for (int axis=0; axis<3; axis++) {
        float eye = 0.f, center = 0.f, right = 0.f, up = 0.f;
        for (int i=0; i<3; i++) {
            float value = basis[axis][i] = f32(chassis, 0x70+12*axis+4*i);
            eye += (pose[i]-origin[i])*value;
            center -= near_clip*axes[2][i]*value;
            right += axes[0][i]*value;
            up += axes[1][i]*value;
        }
        float half = half_height*(aspect*fabsf(right)+fabsf(up));
        near_min[axis] = eye+fminf(0.f, center-half);
        near_max[axis] = eye+fmaxf(0.f, center+half);
    }
    float required = 0.f;
    for (unsigned i=0; i<count; i++) {
        const uint8_t *shape = shapes+i*0x70;
        if (memcmp(shape, "FSHP", 4)) continue;
        // The first mesh is the shell. Bikes and ATVs can have a separate handlebar.
        static const char handle[] = "Jnt_Handle__m_Body";
        const uint8_t *shape_name = i ? resource_name(u64(shape, 0x10), sizeof handle+2) : NULL;
        if (i && (!shape_name || shape_name[0] != sizeof handle-1 || shape_name[1] ||
                  memcmp(shape_name+2, handle, sizeof handle))) continue;
        required = fmaxf(required, cockpit_shape_lift(shape, world, bones, origin, basis, near_min, near_max));
        if (name[6] == 'K') break;
    }
    uint64_t now = plat_now_ns(), elapsed = now-cockpit_clearance[seat].time;
    if (cockpit_clearance[seat].chassis == chassis && elapsed < 200000000)
        required = fmaxf(required, cockpit_clearance[seat].lift*expf(-(float)elapsed/90000000.f));
    cockpit_clearance[seat].chassis = chassis;
    cockpit_clearance[seat].time = now;
    cockpit_clearance[seat].lift = required;
    for (int i=0; i<3; i++) pose[i] += required*basis[1][i];
}

// Refresh the forward LookAtCamera while the render manager is locked.
static void refresh_eye_position(unsigned seat, uint64_t view_address, uint64_t projection_address,
                                 const uint8_t *racer, const uint8_t *driver) {
    uint8_t *view = mk8_ultrawide_memory(view_address, 0x5c, true);
    if (!view || u64(view, 0) != MAIN_BASE + 0x12afd40) return;
    const uint8_t *kart = object(racer, 8, 0x2b4);
    bool filter_idle = idle_driver_eyes || eased_driver_eyes;
    const uint8_t *body = kart ? object(kart, 0x28, filter_idle ? 0x20d : 0x2c) : NULL;
    if (!body || u64(kart, 0) != MAIN_BASE + 0x11bace0 || u64(body, 0) != MAIN_BASE + 0x11baee0) return;
    float pose[9], delta[3], target[3], translation[3], axes[3][3];
    // The game sets the jump and glider-launch state before the visible clip
    // blend. Any active jump clip also covers the last part of its recovery.
    uint32_t flags = u32(kart, 0x1cc);
    bool trick = eased_driver_eyes && eye_trick(driver, flags);
    if (!eye_pose(driver, kart, body, true, trick, pose)) return;
    bool gliding = eased_driver_eyes && (flags & 0x18);
    bool animated = trick || gliding;
    if (animated && !head_view_axes(pose, axes)) return;
    if (trick) idle_eyes[seat].chassis = NULL;
    float pitch_trim = filter_idle && !trick ? stabilize_eye_bob(seat, driver, kart, body, gliding, pose) : 0.f;
    float distance2 = animated ? 10000.f : 0.f;
    for (int i=0; !animated && i<3; i++) {
        delta[i] = pose[i] - f32(view, 0x38+4*i);
        float ahead = f32(view, 0x44+4*i);
        target[i] = ahead + delta[i];
        if (!(fabsf(delta[i]) < 16.f) || !isfinite(target[i])) return;
        float look = ahead-f32(view, 0x38+4*i);
        distance2 += look*look;
    }
    for (int i=0; !animated && i<3; i++) {
        float length2 = 0.f;
        for (int j=0; j<3; j++) {
            axes[i][j] = f32(view, 0x08+16*i+4*j);
            length2 += axes[i][j]*axes[i][j];
        }
        if (!(fabsf(length2-1.f) < .02f)) return;
    }
    bool eased = eased_driver_eyes && distance2 > 1.f && distance2 < 1000000.f &&
                 ease_eye_pose(seat, kart, pose, axes, pitch_trim, gliding && (flags & 0x20) && !trick);
    if (eased_driver_eyes && !eased) eased_eyes[seat].chassis = NULL;
    if (trick) clear_trick_chassis(seat, kart, pose, axes[2]);
    if (eased && !animated) {
        const uint8_t *projection = mk8_ultrawide_memory(projection_address, 0xc0, false);
        clear_ground_cockpit(seat, projection, pose, axes);
    } else {
        cockpit_clearance[seat].chassis = NULL;
    }
    if (animated || eased) {
        float distance = sqrtf(distance2);
        for (int i=0; i<3; i++) target[i] = pose[i]-distance*axes[2][i];
    }
    for (int i=0; i<3; i++) {
        translation[i] = 0.f;
        for (int j=0; j<3; j++) translation[i] -= axes[i][j]*pose[j];
        if (!isfinite(translation[i])) return;
    }
    memcpy(view+0x38, pose, 3*sizeof(float));
    memcpy(view+0x44, target, sizeof target);
    for (int i=0; i<3; i++) {
        if (animated || eased) memcpy(view+0x08+16*i, axes[i], sizeof axes[i]);
        memcpy(view+0x14+16*i, &translation[i], sizeof(float));
    }
    if (animated || eased) memcpy(view+0x50, axes[1], sizeof axes[1]);
}

static void update_eye_view(unsigned seat, uint64_t owner, bool forward, const uint8_t *scene,
                            const uint8_t *manager) {
    EyeView *eye = &eyes[seat];
    forward = manager && camera_choice(seat) == CHARACTER_VIEW && forward && !mk8_settings_page_active();
    if (!forward) atomic_store(&eye->stick, 0);
    const uint8_t *camera = forward ? mk8_ultrawide_memory(owner, 0xca, false) : NULL;
    const uint8_t *racer = camera && camera[0xc8] && !camera[0xc9] ? object(camera, 0xb0, 0x48) : NULL;
    const uint8_t *driver = eye_driver(racer);
    atomic_store(&eye->rider, driver ? u64(driver, 0x40) : 0);
    atomic_store(&eye->pupils, driver ? u64(driver, 0x48) : 0);
    update_held_item(eye, scene, driver ? racer : NULL);
    if (driver) {
        uint64_t projection = (uintptr_t)manager + 0x238 + 0xc0*seat;
        refresh_eye_position(seat, u64(manager, 0x958+8*seat), projection, racer, driver);
    } else {
        idle_eyes[seat].chassis = NULL;
        idle_eyes[seat].reference_chassis = NULL;
        eased_eyes[seat].chassis = NULL;
        cockpit_clearance[seat].chassis = NULL;
    }
    atomic_store(&eye->forward, forward);
}

static void update_player_cameras(uint64_t manager_address, uint64_t solo_owner, bool solo_forward,
                                  const uint8_t *solo_scene) {
    const uint8_t *manager = mk8_ultrawide_memory(manager_address, 0xc78, false);
    const uint8_t *slot = mk8_ultrawide_memory(MAIN_BASE+0x1358c70, 8, false);
    const uint8_t *root = slot ? object(slot, 0, 0x30) : NULL;
    const uint8_t *context = root ? object(root, 0x28, 0x248) : NULL;
    const uint8_t *config = context ? object(context, 0x240, 0x18) : NULL;
    const uint8_t *rules = config ? object(config, 0x10, 0x1a0) : NULL;
    const uint8_t *system = context ? object(context, 0x190, 0x800) : NULL;
    const uint8_t *views = system ? object(system, 0x7f8, 0xe0) : NULL;
    const uint8_t *render = context ? object(context, 0x1a0, 0x428) : NULL;
    const uint8_t *node = root ? object(root, 0x20, 0x10) : NULL;
    const uint8_t *scene = node ? object(node, 8, 0x248) : NULL;
    const uint8_t *engine = scene ? object(scene, 0x1c0, 0x200) : NULL;
    const uint8_t *controller = engine ? object(engine, 0x1f8, 0xa40) : NULL;
    unsigned players = rules ? u32(rules, 0x188) : 0;
    unsigned kind = rules ? u32(rules, 8) : UINT32_MAX;
    bool local_rules = kind==0 || (kind==1 && rules[0x27]<=1) ||
        (kind==3 && u32(rules,0xc)<=4 && rules[0x27]<=1);
    unsigned count = manager ? u32(manager, 0x120) : 0;
    bool split = manager && render && u64(render, 0x420) == manager_address &&
        players >= 2 && players <= 4 && count >= players && count <= 16 &&
        local_rules &&
        scene && u32(scene, 0x17c) == 3 && u32(scene, 0x180) == 4 && u32(scene, 0x184) == 4 &&
        !u32(scene, 0x234) && !u32(scene, 0x238) && !u32(scene, 0x240) &&
        views && u32(views, 0xd8) == 3 && controller &&
        u64(controller, 0) == MAIN_BASE+0x11b88e0 &&
        u64(controller, 0x60) == manager_address+0x958 &&
        u64(controller, 0x68) == manager_address+0x978;
    const uint8_t *layers = split ? object(manager, 0x128, count*8) : NULL;
    atomic_store(&camera_split, layers != NULL);
    for (unsigned seat = 0; seat < 4; seat++) {
        uint64_t owner = seat ? 0 : solo_owner;
        bool forward = !seat && solo_forward;
        if (layers && seat < players && u32(views, 0xb0+4*seat) == seat &&
            u32(views, 0x40+0x18*seat) == 1 && u32(views, 0x4c+0x18*seat) == seat &&
            u32(controller, 0x80+0xd0*seat) >= 1 && u32(controller, 0x80+0xd0*seat) <= 16) {
            uint64_t tail = u64(controller, 0x78+0xd0*seat);
            const uint8_t *selection = tail >= 0x10 ? mk8_ultrawide_memory(tail-0x10, 0x20, false) : NULL;
            const uint8_t *layer = object(layers, 8*seat, 0x80);
            uint64_t cam_address = (uintptr_t)controller;
            uint64_t view = u64(manager, 0x958+8*seat);
            if (selection && layer && view == cam_address+0x5b0+0x60*seat &&
                u64(layer, 0x68) == view && u64(layer, 0x70) == manager_address+0x238+0xc0*seat &&
                u64(manager, 0x978+8*seat) == cam_address+0x730+0xc0*seat)
                owner = racer_camera_owner(controller, seat, u64(selection, 0), &forward);
        }
        atomic_store(&camera_owners[seat], owner);
        update_eye_view(seat, owner, forward, split ? scene : solo_scene, manager);
    }
}

void mk8_ultrawide_camera(uint64_t manager_address) {
    bool requested = atomic_load(&requested_driver_eyes);
    if (atomic_load(&driver_eyes) != requested) {
        atomic_store(&eyes[0].forward, false);
        atomic_store(&eyes[0].stick, 0);
        atomic_store(&driver_eyes, requested);
    }
    int percent = mk8_settings_camera_distance();
    bool player_camera_active = false;
    if (pause_camera) {
        for (unsigned seat = 0; seat < 4; seat++)
            player_camera_active |= camera_choice(seat) != THIRD_PERSON;
    }
    bool check_distance = first_person || player_camera_active || percent != 100 || atomic_load(&driver_distance);
    bool forward = false;
    const uint8_t *scene = NULL;
    uint64_t owner = update_camera(manager_address, check_distance, &forward, &scene);
    if (player_camera_active) update_player_cameras(manager_address, owner, forward, scene);
    else if (pause_camera) {
        // Release first-person state when the last player returns to the stock camera.
        if (atomic_load(&camera_split)) atomic_store(&camera_split, false);
        for (unsigned seat = 0; seat < 4; seat++) {
            if (atomic_load(&camera_owners[seat])) {
                atomic_store(&camera_owners[seat], 0);
                update_eye_view(seat, 0, false, NULL, NULL);
            }
        }
    } else {
        const uint8_t *manager = forward && driver_eyes ?
            mk8_ultrawide_memory(manager_address, 0x960, false) : NULL;
        update_eye_view(0, owner, forward, scene, manager);
    }
    if (check_distance) update_distance(owner, percent);
}
