import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import pandas as pd
import requests

from bce import parse_date, uncertain, utc
from common import CFG
from ingestion import Cache, draw, next_chicago, verify, wikipedia
from integration import choose
from scraping import extract, proposals
from text_features import dynasty, materials


class Features(unittest.TestCase):
    def test_eras(self):
        for text, expected in [
            ("c. 1390–1352 BCE", (-1390, -1352, "BCE")),
            ("ca. 30 B.C.–A.D. 50", (-30, 50, "BCE–CE")),
            ("Dynasty 21 (about 1069-945 BCE)", (-1069, -945, "BCE")),
            ("Ptolemaic Period (332–30 BCE)", (-332, -30, "BCE")),
            ("1330? BC", (-1330, -1330, "BCE")),
            ("ca. 300,000–90,000 B.C.", (-300000, -90000, "BCE")),
            ("c. 404–399 BC (5–6 years)", (-404, -399, "BCE")),
            ("August 525–July 522 BC (2 years, 11 months)", (-525, -522, "BCE")),
            ("AD 200", (200, 200, "CE")),
            ("1350 BC", (-1350, -1350, "BCE")),
            ("5th century BCE", (None, None, None)),
            ("0 BC", (None, None, None)),
            ("1352–1390 BCE", (None, None, None)),
        ]:
            with self.subTest(text=text):
                self.assertEqual(parse_date(text), expected)

    def test_uncertainty(self):
        for s in ["c. 1390", "ca. 500", "possibly", "900?", "about 600"]:
            self.assertTrue(uncertain(s))
        self.assertFalse(uncertain("300 B.C."))

    def test_labels(self):
        for s in ["Dynasty XVIII", "18th Dynasty", "Eighteenth Dynasty", "Dyn. 18"]:
            self.assertEqual(dynasty(s), 18)
        for s in [
            "Dynasty IIX",
            "Dynasty 32",
            "Dynasty 18–19",
            "Seventh and Eighth Dynasties",
            "Thirty-second Dynasty (Argead)",
            "Thirty-third Dynasty (Ptolemaic)",
        ]:
            self.assertIsNone(dynasty(s))
        self.assertEqual(dynasty("Twenty-first Dynasty"), 21)
        self.assertEqual(dynasty("Dynasty 0"), 0)

    def test_medium(self):
        self.assertEqual(
            materials("Limestone, faïence, gold leaf and papyrus; gold"),
            ["faience", "gold", "limestone", "papyrus"],
        )
        self.assertEqual(materials("marigold"), [])
        self.assertEqual(materials(None), [])

    def test_offset(self):
        self.assertEqual(utc("2025-01-01T01:00:00+02:00"), "2024-12-31T23:00:00Z")
        with self.assertRaises(ValueError):
            utc("2025-02-30T00:00:00Z")

    def test_ranges(self):
        refs = pd.DataFrame(
            [[1, -300, -200], [2, -250, -100]], columns=["dynasty", "start_year", "end_year"]
        )
        self.assertEqual(choose(-300, -200, None, refs)[0], 1)
        self.assertEqual(choose(-245, -220, 2, refs)[0], 2)
        self.assertIsNone(choose(-245, -220, None, refs)[0])
        self.assertIsNone(choose(-299, -190, 1, refs)[0])

    def test_pagination(self):
        base = "https://api.artic.edu/api/v1/artworks/search"
        self.assertEqual(next_chicago({"next_url": "?page=2"}, base, {}), base + "?page=2")
        self.assertIsNone(next_chicago({"next_url": None}, base, {}))
        self.assertIsNone(next_chicago({"current_page": 2, "total_pages": 2}, base, {}))
        self.assertEqual(
            next_chicago({"current_page": 1, "total_pages": 2}, base, {}), base + "?page=2"
        )

    def test_draw(self):
        self.assertEqual(draw(range(99), 10, "Met"), draw(reversed(range(99)), 10, "Met"))

    def test_wiki(self):
        body = b'<h3>Dynasty XVIII</h3><table class="wikitable"><tr><th>Name</th><th>Reign</th></tr><tr><td>A</td><td>1540-1520 BC<sup>1</sup></td></tr></table>'
        self.assertEqual(extract(body)[0]["date_text"], "1540-1520 BC")

    def test_proposals(self):
        html = (
            "<h3>Dynasty XVIII</h3><p>Proposed dates: 1550–1307 BC, 1550–1292 BC, 1539–1292 BC</p>"
        ).encode()
        result = list(proposals(html, "page.html"))
        self.assertEqual(len(result), 1)
        self.assertEqual(
            (result[0]["dynasty"], result[0]["start_year"], result[0]["end_year"]), (18, -1550, -1292)
        )

    def test_robots_denial(self):
        cache = Mock(agent="EgyptianMuseumCatalogue/1.0")
        cache.fetch.return_value = ("rules", b"User-agent: *\nDisallow: /wiki/")
        with self.assertRaises(PermissionError):
            wikipedia(cache)
        self.assertEqual(cache.fetch.call_count, 1)

    @patch("ingestion.time.sleep")
    def test_page_cached_once(self, sleep):
        html = b'<h3>18th Dynasty</h3><table class="wikitable"><tr><th>Reign</th></tr><tr><td>1500 BC</td></tr></table>'
        with TemporaryDirectory() as folder, patch.dict(CFG["team"], contact="test@example.invalid"):
            cache = Cache(Path(folder), True)
            cache.session.get = Mock(
                side_effect=[
                    Mock(status_code=200, content=b"User-agent: *\nAllow: /"),
                    Mock(status_code=200, content=html),
                ]
            )
            self.assertEqual(wikipedia(cache), wikipedia(cache))
            self.assertEqual(cache.session.get.call_count, 2)
            self.assertIn("test@example.invalid", cache.session.headers["User-Agent"])
            self.assertGreaterEqual(cache.wait, 1.0)

    @patch("ingestion.time.sleep")
    def test_retries_replay_and_tampering(self, sleep):
        with TemporaryDirectory() as folder, patch.dict(CFG["team"], contact="test@example.invalid"):
            cache = Cache(Path(folder), True)
            response = Mock(status_code=200, content=b"{}")
            cache.session.get = Mock(side_effect=[requests.Timeout(), response])
            args = ("https://example.invalid/test", "test", "json", lambda b: 1)
            name, _ = cache.fetch(*args)
            self.assertEqual(cache.session.get.call_count, 2)
            self.assertIn("timeout", cache.session.get.call_args.kwargs)
            self.assertEqual(Cache(Path(folder), False).fetch(*args)[1], b"{}")
            (Path(folder) / name).write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                verify(Path(folder))
