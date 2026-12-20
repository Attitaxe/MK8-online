#include <bluetoothapis.h>

// Zero until a Pro is seen, then its SDL instance ID or -1 while waiting for it to wake.
static LONG wii_u_pro_id;

static void observe_wii_u_pro(SDL_JoystickID id, bool added) {
    if (SDL_GetJoystickVendorForID(id) != 0x057e || SDL_GetJoystickProductForID(id) != 0x0330 ||
        SDL_IsJoystickVirtual(id)) return;
    const char *name = SDL_GetJoystickNameForID(id);
    if (!name || SDL_strcmp(name, "Nintendo Wii U Pro Controller")) return;
    InterlockedExchange(&wii_u_pro_id, (LONG)id);
    if (!added) return;

    // SDL 3.4.18 checks the Wii input timeout before OpenJoystick initializes its timer.
    // Queue a status report on SDL's handle before the first update of a late attachment.
    const char *path = SDL_GetJoystickPathForID(id);
    SDL_hid_device *hid = path ? SDL_hid_open_path(path) : NULL;
    if (!hid) return;
    const unsigned char status[] = {0x15, 0};
    unsigned char reply[64];
    if (SDL_hid_write(hid, status, sizeof status) > 0)
        SDL_hid_read_timeout(hid, reply, sizeof reply, 75);
    SDL_hid_close(hid);
}

// Check the Windows connection cache without initiating discovery or pairing.
static bool windows_wii_u_connected(void) {
    HMODULE bt = LoadLibraryExW(L"bthprops.cpl", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!bt) return false;
    HBLUETOOTH_DEVICE_FIND (WINAPI *first)(const BLUETOOTH_DEVICE_SEARCH_PARAMS *, BLUETOOTH_DEVICE_INFO *) =
        (void *)GetProcAddress(bt, "BluetoothFindFirstDevice");
    BOOL (WINAPI *next)(HBLUETOOTH_DEVICE_FIND, BLUETOOTH_DEVICE_INFO *) =
        (void *)GetProcAddress(bt, "BluetoothFindNextDevice");
    BOOL (WINAPI *close_find)(HBLUETOOTH_DEVICE_FIND) = (void *)GetProcAddress(bt, "BluetoothFindDeviceClose");
    BLUETOOTH_DEVICE_SEARCH_PARAMS query = {.dwSize = sizeof query, .fReturnConnected = TRUE};
    BLUETOOTH_DEVICE_INFO info = {.dwSize = sizeof info};
    HBLUETOOTH_DEVICE_FIND search = first && next && close_find ? first(&query, &info) : NULL;
    bool found = false;
    if (search) {
        do {
            found = info.fConnected && !wcscmp(info.szName, L"Nintendo RVL-CNT-01-UC");
        } while (!found && next(search, &info));
        close_find(search);
    }
    FreeLibrary(bt);
    return found;
}

static void poll_wii_u_reconnect(void) {
    static Uint64 retry_at;
    if (InterlockedCompareExchange(&wii_u_pro_id, 0, 0) != -1) return;
    Uint64 now = SDL_GetTicks();
    if (now < retry_at) return;
    retry_at = now + 1000;
    if (!SDL_GetHintBoolean(SDL_HINT_JOYSTICK_HIDAPI_WII, false) || !windows_wii_u_connected()) return;

    // Windows keeps the HID path across a power cycle. Refresh only the Wii driver,
    // and never detach another player's Wii Remote or Wii U Pro to do so.
    int count = 0;
    SDL_JoystickID *ids = SDL_GetJoysticks(&count);
    if (!ids) return;
    bool busy = false;
    for (int i = 0; i < count; ++i) {
        if (SDL_GetJoystickVendorForID(ids[i]) != 0x057e) continue;
        Uint16 pid = SDL_GetJoystickProductForID(ids[i]);
        if (pid == 0x0306 || pid == 0x0330) { busy = true; break; }
    }
    SDL_free(ids);
    if (busy || !SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_WII, "0")) return;
    SDL_UpdateJoysticks();
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_WII, "1");
    SDL_UpdateJoysticks();
}
