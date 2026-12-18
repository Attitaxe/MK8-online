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
pub struct Race {
    pub mode: &'static str,
    pub course: &'static str,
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
    let course = *COURSES.get(id.checked_sub(16)?)?;
    if (mode == "Battle") != (67..=74).contains(&id) {
        return None;
    }
    Some(Race {
        mode,
        course,
        humans,
    })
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
