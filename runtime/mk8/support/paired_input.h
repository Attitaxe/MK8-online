#pragma once
#include "wii_input.h"
#include "input_bind.h"

// Store attachment IDs, never handles. Only the assignment code creates a pair.
// The renderer resolves both halves under SDL_LockJoysticks, even if right was enumerated first.
static inline void mk8_link_pair(SDL_Gamepad *left, SDL_Gamepad *right, bool paired) {
    SDL_SetNumberProperty(SDL_GetGamepadProperties(left), "mk8.pair.right", paired ? SDL_GetGamepadID(right) : 0);
    SDL_SetNumberProperty(SDL_GetGamepadProperties(right), "mk8.pair.left", paired ? SDL_GetGamepadID(left) : 0);
}

static inline SDL_Gamepad *mk8_pair_side(SDL_Gamepad *pad, const char *side) {
    SDL_JoystickID id = (SDL_JoystickID)SDL_GetNumberProperty(SDL_GetGamepadProperties(pad), side, 0);
    return id ? SDL_GetGamepadFromID(id) : NULL;
}

static inline int mk8_gamepad_axis(SDL_Gamepad *left, SDL_Gamepad *right, SDL_GamepadAxis axis) {
    if (!right) return mk8_stick_axis(left, axis);
    switch (axis) {
    case SDL_GAMEPAD_AXIS_LEFTX: return -(int)SDL_GetGamepadAxis(left, SDL_GAMEPAD_AXIS_LEFTY);
    case SDL_GAMEPAD_AXIS_LEFTY: return SDL_GetGamepadAxis(left, SDL_GAMEPAD_AXIS_LEFTX);
    case SDL_GAMEPAD_AXIS_RIGHTX: return SDL_GetGamepadAxis(right, SDL_GAMEPAD_AXIS_LEFTY);
    case SDL_GAMEPAD_AXIS_RIGHTY: return -(int)SDL_GetGamepadAxis(right, SDL_GAMEPAD_AXIS_LEFTX);
    default: return 0;
    }
}

static inline uint32_t mk8_pair_buttons(SDL_Gamepad *left, SDL_Gamepad *right) {
    // SDL HIDAPI Switch mini-mode maps the upright shoulders/triggers onto the paddles.
    static const struct { SDL_GamepadButton input; unsigned output; } left_map[] = {
        {SDL_GAMEPAD_BUTTON_WEST, SDL_GAMEPAD_BUTTON_DPAD_UP},
        {SDL_GAMEPAD_BUTTON_EAST, SDL_GAMEPAD_BUTTON_DPAD_DOWN},
        {SDL_GAMEPAD_BUTTON_SOUTH, SDL_GAMEPAD_BUTTON_DPAD_LEFT},
        {SDL_GAMEPAD_BUTTON_NORTH, SDL_GAMEPAD_BUTTON_DPAD_RIGHT},
        {SDL_GAMEPAD_BUTTON_START, SDL_GAMEPAD_BUTTON_BACK},
        {SDL_GAMEPAD_BUTTON_LEFT_STICK, SDL_GAMEPAD_BUTTON_LEFT_STICK},
        {SDL_GAMEPAD_BUTTON_LEFT_PADDLE1, SDL_GAMEPAD_BUTTON_LEFT_SHOULDER},
        {SDL_GAMEPAD_BUTTON_LEFT_PADDLE2, PADB_LTRIGGER},
    }, right_map[] = {
        {SDL_GAMEPAD_BUTTON_SOUTH, SDL_GAMEPAD_BUTTON_EAST},
        {SDL_GAMEPAD_BUTTON_NORTH, SDL_GAMEPAD_BUTTON_WEST},
        {SDL_GAMEPAD_BUTTON_EAST, SDL_GAMEPAD_BUTTON_NORTH},
        {SDL_GAMEPAD_BUTTON_WEST, SDL_GAMEPAD_BUTTON_SOUTH},
        {SDL_GAMEPAD_BUTTON_START, SDL_GAMEPAD_BUTTON_START},
        {SDL_GAMEPAD_BUTTON_GUIDE, SDL_GAMEPAD_BUTTON_GUIDE},
        {SDL_GAMEPAD_BUTTON_LEFT_STICK, SDL_GAMEPAD_BUTTON_RIGHT_STICK},
        {SDL_GAMEPAD_BUTTON_RIGHT_PADDLE1, SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER},
        {SDL_GAMEPAD_BUTTON_RIGHT_PADDLE2, PADB_RTRIGGER},
    };
    uint32_t buttons = 0;
    for (size_t i = 0; i < SDL_arraysize(left_map); i++)
        if (SDL_GetGamepadButton(left, left_map[i].input)) buttons |= 1u << left_map[i].output;
    for (size_t i = 0; i < SDL_arraysize(right_map); i++)
        if (SDL_GetGamepadButton(right, right_map[i].input)) buttons |= 1u << right_map[i].output;
    return buttons;
}
