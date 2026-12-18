"""The launcher's Discord art tables follow the game's course and cup order."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import ctgp_pack  # noqa: E402


def course_asset(folder):
    # Asset names follow the game's ym_coursepict_* pictures.
    if folder.startswith('Du_Animal'):
        return 'course_du_animal'
    if folder.startswith('Cnsw_'):
        return 'course_dlc%02d' % (ctgp_pack.BCP_FOLDERS.index(folder) + 1)
    if folder == 'Bu_BattleStadium':
        return 'course_bu_battlestudium'
    return 'course_' + folder.lower()


class DiscordAssetTests(unittest.TestCase):
    def test_course_art_and_cups_match_the_game_tables(self):
        source = (ROOT/'apps/launcher/src/discord_race.rs').read_text(encoding='utf-8')
        art = re.search(r'const COURSE_ART: \[\(&str, u8\); 107\] = \[(.*?)\];', source, re.S).group(1)
        rows = re.findall(r'\("([a-z0-9_]+)",\s*(\d+|NO_CUP)\)', art)
        cups = re.findall(r'image: "(cup_[a-z0-9]+)"', source)
        game_cups = ctgp_pack.BASE_CUPS + ctgp_pack.BCP_CUPS
        self.assertEqual(cups, ['cup_' + icon.lower() for _, icon, _ in game_cups])
        cup_of = {}
        for index, (_, _, courses) in enumerate(game_cups):
            for course in courses:
                for folder in course[0] if isinstance(course[0], tuple) else (course[0],):
                    cup_of[folder] = index
        expected = [(course_asset(f), str(cup_of[f]) if f in cup_of else 'NO_CUP')
                    for f in ctgp_pack.COURSE_ORDER]
        self.assertEqual(rows, expected)


if __name__ == '__main__':
    unittest.main()
