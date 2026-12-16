//! Numeric, opt-in runtime messages. Never forward log text or mod filenames.
use std::io::{Read, Seek, SeekFrom};
use std::time::{Duration, Instant};

// 4.0.1 course IDs 16..=122, including the four Animal Crossing seasons.
const COURSES: [&str; 107] = [
    "Mario Circuit",
    "Thwomp Ruins",
    "Toad Harbor",
    "Sweet Sweet Canyon",
    "Twisted Mansion",
    "Shy Guy Falls",
    "Bone-Dry Dunes",
    "Cloudtop Cruise",
    "Mount Wario",
    "Electrodrome",
    "Sunshine Airport",
    "Mario Kart Stadium",
    "Water Park",
    "Dolphin Shoals",
    "Bowser's Castle",
    "Rainbow Road",
    "3DS DK Jungle",
    "Wii Moo Moo Meadows",
    "N64 Royal Raceway",
    "N64 Toad's Turnpike",
    "DS Cheep Cheep Beach",
    "GCN Sherbet Land",
    "GBA Mario Circuit",
    "3DS Music Park",
    "Wii Grumble Volcano",
    "SNES Donut Plains 3",
    "GCN Dry Dry Desert",
    "3DS Piranha Plant Slide",
    "DS Tick-Tock Clock",
    "N64 Yoshi Valley",
    "DS Wario Stadium",
    "N64 Rainbow Road",
    "Super Bell Subway",
    "Mute City",
    "Dragon Driftway",
    "Hyrule Circuit",
    "Animal Crossing",
    "Excitebike Arena",
    "Wild Woods",
    "Ice Ice Outpost",
    "GCN Yoshi Circuit",
    "Wii Wario's Gold Mine",
    "SNES Rainbow Road",
    "GBA Ribbon Road",
    "3DS Neo Bowser City",
    "GCN Baby Park",
    "GBA Cheese Land",
    "Big Blue",
    "Animal Crossing",
    "Animal Crossing",
    "Animal Crossing",
    "3DS Wuhu Town",
    "GCN Luigi's Mansion",
    "SNES Battle Course 1",
    "Urchin Underpass",
    "Lunar Colony",
    "Battle Stadium",
    "Dragon Palace",
    "Sweet Sweet Kingdom",
    "Tour Paris Promenade",
    "3DS Toad Circuit",
    "N64 Choco Mountain",
    "Wii Coconut Mall",
    "Tour Tokyo Blur",
    "DS Shroom Ridge",
    "GBA Sky Garden",
    "Ninja Hideaway",
    "Tour New York Minute",
    "SNES Mario Circuit 3",
    "N64 Kalimari Desert",
    "DS Waluigi Pinball",
    "Tour Sydney Sprint",
    "GBA Snow Land",
    "Wii Mushroom Gorge",
    "Sky-High Sundae",
    "Tour London Loop",
    "GBA Boo Lake",
    "3DS Rock Rock Mountain",
    "Wii Maple Treeway",
    "Tour Berlin Byways",
    "DS Peach Gardens",
    "Merry Mountain",
    "3DS Rainbow Road",
    "Tour Amsterdam Drift",
    "GBA Riverside Park",
    "Wii DK Summit",
    "Yoshi's Island",
    "Tour Bangkok Rush",
    "DS Mario Circuit",
    "GCN Waluigi Stadium",
    "Tour Singapore Speedway",
    "Tour Athens Dash",
    "GCN Daisy Cruiser",
    "Wii Moonview Highway",
    "Squeaky Clean Sprint",
    "Tour Los Angeles Laps",
    "GBA Sunset Wilds",
    "Wii Koopa Cape",
    "Tour Vancouver Velocity",
    "Tour Rome Avanti",
    "GCN DK Mountain",
    "Wii Daisy Circuit",
    "Piranha Plant Cove",
    "Tour Madrid Drive",
    "3DS Rosalina's Ice World",
    "SNES Bowser Castle 3",
    "Wii Rainbow Road",
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Cup {
    pub name: &'static str,
    pub image: &'static str,
}

// The game's 24 cups in cup order (toolchain/ctgp_pack.py BASE_CUPS + BCP_CUPS) and
// their Discord art assets, named after the game's ym_CupIcon* textures.
const CUPS: [Cup; 24] = [
    Cup {
        name: "Mushroom Cup",
        image: "cup_mushroom",
    },
    Cup {
        name: "Flower Cup",
        image: "cup_flower",
    },
    Cup {
        name: "Star Cup",
        image: "cup_star",
    },
    Cup {
        name: "Special Cup",
        image: "cup_special",
    },
    Cup {
        name: "Shell Cup",
        image: "cup_shell",
    },
    Cup {
        name: "Banana Cup",
        image: "cup_banana",
    },
    Cup {
        name: "Leaf Cup",
        image: "cup_leaf",
    },
    Cup {
        name: "Lightning Cup",
        image: "cup_thunder",
    },
    Cup {
        name: "Egg Cup",
        image: "cup_dlc02",
    },
    Cup {
        name: "Triforce Cup",
        image: "cup_dlc03",
    },
    Cup {
        name: "Crossing Cup",
        image: "cup_dlc04",
    },
    Cup {
        name: "Bell Cup",
        image: "cup_dlc05",
    },
    Cup {
        name: "Golden Dash Cup",
        image: "cup_charger00",
    },
    Cup {
        name: "Lucky Cat Cup",
        image: "cup_charger01",
    },
    Cup {
        name: "Turnip Cup",
        image: "cup_charger02",
    },
    Cup {
        name: "Propeller Cup",
        image: "cup_charger03",
    },
    Cup {
        name: "Rock Cup",
        image: "cup_charger04",
    },
    Cup {
        name: "Moon Cup",
        image: "cup_charger05",
    },
    Cup {
        name: "Fruit Cup",
        image: "cup_charger06",
    },
    Cup {
        name: "Boomerang Cup",
        image: "cup_charger07",
    },
    Cup {
        name: "Feather Cup",
        image: "cup_charger08",
    },
    Cup {
        name: "Cherry Cup",
        image: "cup_charger09",
    },
    Cup {
        name: "Acorn Cup",
        image: "cup_charger10",
    },
    Cup {
        name: "Spiny Cup",
        image: "cup_charger11",
    },
];

const NO_CUP: u8 = u8::MAX;

// Per course ID 16..=122, as COURSES: the Discord art asset of the course picture
// and the cup index. Asset names follow the game's ym_coursepict_* textures, so the
// Booster courses are dlc01..dlc48 in cup order and Battle Stadium keeps the game's
// "battlestudium" spelling. tests/test_discord_assets.py checks this table against
// the course and cup order in toolchain/ctgp_pack.py.
const COURSE_ART: [(&str, u8); 107] = [
    ("course_gu_mariocircuit", 1),
    ("course_gu_dossuniseki", 0),
    ("course_gu_city", 1),
    ("course_gu_cake", 0),
    ("course_gu_horrorhouse", 1),
    ("course_gu_expert", 1),
    ("course_gu_desert", 3),
    ("course_gu_cloud", 3),
    ("course_gu_snowmountain", 2),
    ("course_gu_techno", 2),
    ("course_gu_airport", 2),
    ("course_gu_firstcircuit", 0),
    ("course_gu_waterpark", 0),
    ("course_gu_ocean", 2),
    ("course_gu_bowsercastle", 3),
    ("course_gu_rainbowroad", 3),
    ("course_g3ds_dkjungle", 5),
    ("course_gwii_moomoomeadows", 4),
    ("course_g64_peachcircuit", 5),
    ("course_g64_kinopiohighway", 4),
    ("course_gds_pukupukubeach", 4),
    ("course_ggc_sherbetland", 6),
    ("course_gagb_mariocircuit", 4),
    ("course_g3ds_musicpark", 6),
    ("course_gwii_grumblevolcano", 7),
    ("course_gsfc_donutsplain3", 5),
    ("course_ggc_drydrydesert", 5),
    ("course_g3ds_packunslider", 7),
    ("course_gds_ticktockclock", 7),
    ("course_g64_yoshivalley", 6),
    ("course_gds_wariostadium", 6),
    ("course_g64_rainbowroad", 7),
    ("course_du_metro", 11),
    ("course_du_mutecity", 8),
    ("course_du_dragonroad", 8),
    ("course_du_hyrule", 9),
    ("course_du_animal", 10),
    ("course_du_excitebike", 8),
    ("course_du_woods", 10),
    ("course_du_icepark", 9),
    ("course_dgc_yoshicircuit", 8),
    ("course_dwii_wariosmine", 9),
    ("course_dsfc_rainbowroad", 9),
    ("course_dagb_ribbonroad", 11),
    ("course_d3ds_neobowsercity", 11),
    ("course_dgc_babypark", 10),
    ("course_dagb_cheeseland", 10),
    ("course_du_bigblue", 11),
    ("course_du_animal", 10),
    ("course_du_animal", 10),
    ("course_du_animal", 10),
    ("course_b3ds_wuhutown", NO_CUP),
    ("course_bgc_luigimansion", NO_CUP),
    ("course_bsfc_battle1", NO_CUP),
    ("course_bu_dekaline", NO_CUP),
    ("course_bu_moon", NO_CUP),
    ("course_bu_battlestudium", NO_CUP),
    ("course_bu_dojo", NO_CUP),
    ("course_bu_sweets", NO_CUP),
    ("course_dlc01", 12),
    ("course_dlc02", 12),
    ("course_dlc03", 12),
    ("course_dlc04", 12),
    ("course_dlc05", 13),
    ("course_dlc06", 13),
    ("course_dlc07", 13),
    ("course_dlc08", 13),
    ("course_dlc09", 14),
    ("course_dlc10", 14),
    ("course_dlc11", 14),
    ("course_dlc12", 14),
    ("course_dlc13", 15),
    ("course_dlc14", 15),
    ("course_dlc15", 15),
    ("course_dlc16", 15),
    ("course_dlc17", 16),
    ("course_dlc18", 16),
    ("course_dlc19", 16),
    ("course_dlc20", 16),
    ("course_dlc21", 17),
    ("course_dlc22", 17),
    ("course_dlc23", 17),
    ("course_dlc24", 17),
    ("course_dlc25", 18),
    ("course_dlc26", 18),
    ("course_dlc27", 18),
    ("course_dlc28", 18),
    ("course_dlc29", 19),
    ("course_dlc30", 19),
    ("course_dlc31", 19),
    ("course_dlc32", 19),
    ("course_dlc33", 20),
    ("course_dlc34", 20),
    ("course_dlc35", 20),
    ("course_dlc36", 20),
    ("course_dlc37", 21),
    ("course_dlc38", 21),
    ("course_dlc39", 21),
    ("course_dlc40", 21),
    ("course_dlc41", 22),
    ("course_dlc42", 22),
    ("course_dlc43", 22),
    ("course_dlc44", 22),
    ("course_dlc45", 23),
    ("course_dlc46", 23),
    ("course_dlc47", 23),
    ("course_dlc48", 23),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Race {
    pub mode: &'static str,
    pub course: &'static str,
    /// The Discord art asset of the course picture.
    pub image: &'static str,
    /// None for battle courses.
    pub cup: Option<Cup>,
    pub humans: Option<u8>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Presence {
    Menu,
    Friendroom(Option<u8>),
    Worldwide(Option<u8>),
    Racing(Race),
}

fn parse(line: &str) -> Option<Presence> {
    let mut fields = line.split_ascii_whitespace();
    let mode = fields.next()?;
    let id = fields.next()?.parse::<usize>().ok()?;
    let count = fields.next()?.parse::<u8>().ok()?;
    if fields.next().is_some() {
        return None;
    }
    let humans = (1..=12).contains(&count).then_some(count);
    if id == 0 {
        return match mode {
            "4" if count == 0 => Some(Presence::Menu),
            "5" => Some(Presence::Friendroom(humans)),
            "6" => Some(Presence::Worldwide(humans)),
            _ => None,
        };
    }
    parse_race(mode, id, humans).map(Presence::Racing)
}

fn parse_race(mode: &str, id: usize, humans: Option<u8>) -> Option<Race> {
    let mode = match mode {
        "0" => "Grand Prix",
        "1" => "VS Race",
        "2" => "Time Trials",
        "3" => "Battle",
        _ => return None,
    };
    let index = id.checked_sub(16)?;
    let course = *COURSES.get(index)?;
    if (mode == "Battle") != (67..=74).contains(&id) {
        return None;
    }
    let (image, cup) = COURSE_ART[index];
    Some(Race {
        mode,
        course,
        image,
        cup: CUPS.get(cup as usize).copied(),
        humans,
    })
}

/// A race on a known course: mode "0".."3", course ID 16..=122.
#[cfg(test)]
pub fn test_race(mode: &str, id: usize, humans: Option<u8>) -> Race {
    parse_race(mode, id, humans).expect("known course")
}

#[derive(Default)]
pub struct Feed {
    offset: u64,
    last: Option<(Instant, Presence)>,
}

impl Feed {
    pub fn from_offset(offset: u64) -> Self {
        Self { offset, last: None }
    }
    // Bound the work even when verbose diagnostics flood the session log.
    // Leave a partial final line for the next poll.
    pub fn poll(
        &mut self,
        file: &mut (impl Read + Seek),
        now: Instant,
    ) -> std::io::Result<Option<Presence>> {
        let end = file.seek(SeekFrom::End(0))?;
        if end < self.offset {
            *self = Self::default();
        }
        let start = self.offset.max(end.saturating_sub(65536));
        if start != end {
            file.seek(SeekFrom::Start(start))?;
            let mut data = vec![0; (end - start) as usize];
            file.read_exact(&mut data)?;
            if let Some(i) = data.iter().rposition(|&b| b == b'\n') {
                self.offset = start + i as u64 + 1;
                for line in data[..i].rsplit(|&b| b == b'\n') {
                    let Ok(line) = std::str::from_utf8(line) else {
                        continue;
                    };
                    if let Some((prefix, payload)) = line.split_once("[mk8:race:v1] ") {
                        // rt_log may prepend a numeric timestamp.
                        if prefix.trim().is_empty() || prefix.trim().parse::<f64>().is_ok() {
                            self.last = parse(payload).map(|race| (now, race));
                            break;
                        }
                    }
                }
            }
        }
        Ok(self
            .last
            .filter(|(at, _)| now.duration_since(*at) < Duration::from_secs(45))
            .map(|(_, r)| r))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_known_races() {
        assert_eq!(parse("4 0 0"), Some(Presence::Menu));
        assert_eq!(parse("5 0 0"), Some(Presence::Friendroom(None)));
        assert_eq!(parse("6 0 0"), Some(Presence::Worldwide(None)));
        assert_eq!(parse("6 0 1"), Some(Presence::Worldwide(Some(1))));
        assert_eq!(parse("5 0 12"), Some(Presence::Friendroom(Some(12))));
        assert_eq!(parse("5 0 13"), Some(Presence::Friendroom(None)));
        assert_eq!(parse("4 0 2"), None);
        let race = |line| match parse(line) {
            Some(Presence::Racing(race)) => race,
            _ => panic!("expected race"),
        };
        assert_eq!(race("0 27 1").course, "Mario Kart Stadium");
        assert_eq!(race("0 27 1").image, "course_gu_firstcircuit");
        assert_eq!(race("0 27 1").cup.unwrap().name, "Mushroom Cup");
        assert_eq!(race("0 27 1").cup.unwrap().image, "cup_mushroom");
        // Booster courses: picture by cup order, cup icon Charger00..11.
        assert_eq!(race("1 75 2").course, "Tour Paris Promenade");
        assert_eq!(race("1 75 2").image, "course_dlc01");
        assert_eq!(race("1 75 2").cup.unwrap().image, "cup_charger00");
        assert_eq!(race("1 122 2").image, "course_dlc48");
        assert_eq!(race("1 122 2").cup.unwrap().name, "Spiny Cup");
        // All four Animal Crossing seasons share one picture.
        for id in [52, 64, 65, 66] {
            assert_eq!(test_race("1", id, None).image, "course_du_animal");
            assert_eq!(test_race("1", id, None).cup.unwrap().name, "Crossing Cup");
        }
        assert_eq!(race("3 72 1").image, "course_bu_battlestudium");
        assert_eq!(race("3 72 1").cup, None);
        assert_eq!(race("1 122 12").course, "Wii Rainbow Road");
        assert_eq!(race("3 72 0").humans, None);
        assert_eq!(race("2 28 13").humans, None);
        for bad in [
            "0 0 0",
            "4 27 2",
            "1 123 1",
            "3 27 2",
            "1 27 2 name",
            "1 path 2",
        ] {
            assert_eq!(parse(bad), None);
        }
    }
    #[test]
    fn transitions_and_expiry() {
        let mut feed = Feed::default();
        let mut log = std::io::Cursor::new(b"other\n[mk8:race:v1] 1 27 ".to_vec());
        let t = Instant::now();
        assert_eq!(feed.poll(&mut log, t).unwrap(), None);
        log.get_mut().extend_from_slice(b"5\r\n");
        assert_eq!(feed.poll(&mut log, t).unwrap(), parse("1 27 5"));
        assert_eq!(
            feed.poll(&mut log, t + Duration::from_secs(44)).unwrap(),
            parse("1 27 5")
        );
        assert_eq!(
            feed.poll(&mut log, t + Duration::from_secs(45)).unwrap(),
            None
        );
        log.get_mut()
            .extend_from_slice(b"  12.000 [mk8:race:v1] 1 28 4\n");
        assert_eq!(feed.poll(&mut log, t).unwrap(), parse("1 28 4"));
        log.get_mut().extend_from_slice(b"[mk8:race:v1] 0 0 0\n");
        assert_eq!(feed.poll(&mut log, t).unwrap(), None);
    }
}
