#include "settings.h"
#include <SDL3/SDL.h>

bool mk8_init_joycon_input(void) {
    // SDL's Wii U Pro driver is off by default. Honor explicit opt-outs (e.g. DolphinBar).
    if (SDL_GetHintBoolean(SDL_HINT_JOYSTICK_HIDAPI, true))
        SDL_SetHintWithPriority(SDL_HINT_JOYSTICK_HIDAPI_WII, "1", SDL_HINT_DEFAULT);
    // The assignment popup pairs physical grips per player.
    return SDL_SetHintWithPriority(SDL_HINT_JOYSTICK_HIDAPI_VERTICAL_JOY_CONS, "0", SDL_HINT_OVERRIDE) &&
           SDL_SetHintWithPriority(SDL_HINT_JOYSTICK_HIDAPI_COMBINE_JOY_CONS, "0", SDL_HINT_OVERRIDE);
}
