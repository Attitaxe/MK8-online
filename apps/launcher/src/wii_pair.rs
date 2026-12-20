//! User-initiated Windows Bluetooth pairing for one new Wii controller.
use std::{ptr::null_mut, thread::sleep, time::Duration};
use windows_sys::{
    core::GUID,
    Win32::{
        Devices::Bluetooth::*,
        Foundation::{CloseHandle, ERROR_MORE_DATA, ERROR_SUCCESS, HANDLE},
    },
};

const HID: GUID = GUID::from_u128(0x00001124_0000_1000_8000_00805f9b34fb);
const NO_RADIO: &str = "Ative o Bluetooth do computador e tente novamente.";
const NOT_FOUND: &str =
    "Nenhum controle novo encontrado. Pressione o botão vermelho SYNC e tente novamente.";
const FAILED: &str = "Não foi possível parear. Pressione SYNC no controle e tente novamente.";

fn model(device: &BLUETOOTH_DEVICE_INFO) -> Option<&'static str> {
    if device.fAuthenticated != 0 || device.fRemembered != 0 || device.fConnected != 0 {
        return None;
    }
    let end = device.szName.iter().position(|&c| c == 0)?;
    match String::from_utf16_lossy(&device.szName[..end]).as_str() {
        "Nintendo RVL-CNT-01" | "Nintendo RVL-CNT-01-TR" => Some("Wii Remote"),
        "Nintendo RVL-CNT-01-UC" => Some("Wii U Pro Controller"),
        _ => None,
    }
}

pub fn pair() -> Result<&'static str, &'static str> {
    let mut radio = null_mut();
    let params = BLUETOOTH_FIND_RADIO_PARAMS {
        dwSize: size_of::<BLUETOOTH_FIND_RADIO_PARAMS>() as u32,
    };
    // The enumeration and the adapter have separate lifetimes.
    unsafe {
        let search = BluetoothFindFirstRadio(&params, &mut radio);
        if search.is_null() {
            return Err(NO_RADIO);
        }
        BluetoothFindRadioClose(search);
        let result = discover(radio);
        CloseHandle(radio);
        result
    }
}

fn discover(radio: HANDLE) -> Result<&'static str, &'static str> {
    let mut info = BLUETOOTH_RADIO_INFO {
        dwSize: size_of::<BLUETOOTH_RADIO_INFO>() as u32,
        ..Default::default()
    };
    if unsafe { BluetoothGetRadioInfo(radio, &mut info) } != ERROR_SUCCESS {
        return Err(NO_RADIO);
    }
    let query = BLUETOOTH_DEVICE_SEARCH_PARAMS {
        dwSize: size_of::<BLUETOOTH_DEVICE_SEARCH_PARAMS>() as u32,
        hRadio: radio,
        fReturnUnknown: 1,
        fIssueInquiry: 1,
        cTimeoutMultiplier: 2,
        ..Default::default()
    };
    // Each inquiry lasts up to 2.56 seconds. Never forget an existing pairing.
    for _ in 0..5 {
        let mut device = BLUETOOTH_DEVICE_INFO {
            dwSize: size_of::<BLUETOOTH_DEVICE_INFO>() as u32,
            ..Default::default()
        };
        let mut candidate = None;
        unsafe {
            let search = BluetoothFindFirstDevice(&query, &mut device);
            if search.is_null() {
                continue;
            }
            loop {
                if let Some(name) = model(&device) {
                    if candidate.is_some() {
                        BluetoothFindDeviceClose(search);
                        return Err("Há vários controles em modo SYNC. Pareie um por vez.");
                    }
                    candidate = Some((device, name));
                }
                if BluetoothFindNextDevice(search, &mut device) == 0 {
                    break;
                }
            }
            BluetoothFindDeviceClose(search);
        }
        if let Some((mut device, name)) = candidate {
            // Red SYNC uses the six adapter address bytes in Bluetooth order as the PIN.
            let mut pin = [0u16; 7];
            unsafe {
                pin[..6].copy_from_slice(&info.address.Anonymous.rgBytes.map(u16::from));
                if BluetoothAuthenticateDevice(null_mut(), radio, &mut device, pin.as_ptr(), 6)
                    != ERROR_SUCCESS
                {
                    return Err(FAILED);
                }
                let mut count = 0;
                let status =
                    BluetoothEnumerateInstalledServices(radio, &device, &mut count, null_mut());
                if !matches!(status, ERROR_SUCCESS | ERROR_MORE_DATA) {
                    return Err(FAILED);
                }
                if BluetoothSetServiceState(radio, &device, &HID, BLUETOOTH_SERVICE_ENABLE)
                    != ERROR_SUCCESS
                {
                    return Err("O Windows não conseguiu ativar o controle. Verifique as configurações de Bluetooth.");
                }
            }
            for _ in 0..20 {
                sleep(Duration::from_millis(200));
                if unsafe { BluetoothGetDeviceInfo(radio, &mut device) } == ERROR_SUCCESS
                    && device.fAuthenticated != 0
                    && device.fConnected != 0
                    && device.fRemembered != 0
                {
                    return Ok(name);
                }
            }
            return Err("Conexão não confirmada. Pressione um botão no controle e confira o Bluetooth do Windows.");
        }
    }
    Err(NOT_FOUND)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_new_wii_controllers_are_eligible() {
        for (name, expected) in [
            ("Nintendo RVL-CNT-01", Some("Wii Remote")),
            ("Nintendo RVL-CNT-01-TR", Some("Wii Remote")),
            ("Nintendo RVL-CNT-01-UC", Some("Wii U Pro Controller")),
            ("Nintendo RVL-CNT-01-UC clone", None),
            ("Nintendo RVL-WBC-01", None),
        ] {
            let mut device = BLUETOOTH_DEVICE_INFO::default();
            for (slot, unit) in device.szName.iter_mut().zip(name.encode_utf16()) {
                *slot = unit;
            }
            assert_eq!(model(&device), expected);
            device.fRemembered = 1;
            assert_eq!(model(&device), None);
            device.fRemembered = 0;
            device.fConnected = 1;
            assert_eq!(model(&device), None);
        }
    }
}
