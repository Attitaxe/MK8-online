#pragma once
#include <SDL3/SDL.h>

// The game, F1 navigation and dead-zone meter must agree on the same physical center.
typedef struct {
    SDL_hid_device *hid;
    Uint64 opened, last;
    Uint32 held;
    bool corrected;
    int center[4], candidate[4], stable[4], axis[4];
} Mk8WiiWake;

static inline Mk8WiiWake *mk8_wii_wake(SDL_Gamepad *device) {
    if (!device) return NULL;
    Uint16 pid = SDL_GetGamepadProduct(device);
    if (pid != 0x0306 && pid != 0x0330) return NULL;
    return (Mk8WiiWake *)SDL_GetPointerProperty(SDL_GetGamepadProperties(device), "mk8.wii.wake", NULL);
}

static inline int mk8_stick_axis(SDL_Gamepad *device, SDL_GamepadAxis axis) {
    Mk8WiiWake *wake = mk8_wii_wake(device);
    if (wake && wake->hid && (unsigned)axis < 4) return wake->axis[axis];
    return SDL_GetGamepadAxis(device, axis);
}

static inline bool mk8_menu_button(SDL_Gamepad *device, SDL_GamepadButton button) {
    if (!SDL_GetGamepadButton(device, button)) return false;
    Mk8WiiWake *wake = mk8_wii_wake(device);
    return !wake || !(wake->held & (1u << button));
}
