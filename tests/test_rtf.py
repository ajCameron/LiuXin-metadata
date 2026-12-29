import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError

from liuxin_metadata.rtf import RtfFormatError, RtfMetadata, RtfOptions, read_metadata, write_metadata


class RtfTests(unittest.TestCase):
    def test_round_trip_preserves_body_and_input(self):
        original = br"{\rtf1\ansi\ansicpg1252{\fonttbl{\f0 Arial;}}BODY\par unchanged}"
        metadata = RtfMetadata(title="Καλημέρα 😀 {title} \\ test", authors=("Alice", "Боб"), comments="こんにちは", subjects=("Sea stories",), tags=("one", "two"), publisher="Publisher")
        result = write_metadata(original, metadata)
        self.assertTrue(result.data.endswith(b"BODY\\par unchanged}"))
        self.assertEqual(read_metadata(result.data).metadata, metadata)
        self.assertNotIn(b"\\info", original)
        with self.assertRaises(FrozenInstanceError):
            metadata.title = "Changed"

    def test_invalid_header_and_missing_values(self):
        with self.assertRaises(RtfFormatError):
            read_metadata(b"not rtf")
        result = read_metadata(b"bad", options=RtfOptions(fallback_on_parse_error=True))
        self.assertIsNone(result.metadata.title)
        self.assertEqual(result.diagnostics[0].code, "invalid_header")
        self.assertEqual(read_metadata(br"{\rtf1 body}").metadata, RtfMetadata())
        with self.assertRaises(RtfFormatError):
            write_metadata(b"bad", RtfMetadata(title="New"))

    def test_source_precedence_and_roles(self):
        source = br"{\rtf1\ansi\ansicpg1252{\info{\title Caf\'e9}{\author Alice, Bob}{\subject Sea; History}{\doccomm Earlier}{\comment Wins}{\category one, two}{\keywords two, three}{\company Office}{\operator Editor}}Body}"
        result = read_metadata(source)
        self.assertEqual(result.metadata.title, "Café")
        self.assertEqual(result.metadata.comments, "Wins")
        self.assertEqual(result.metadata.tags, ("one", "two", "three", "Office"))
        self.assertEqual(result.metadata.creators, (("operator", "Editor"),))
        self.assertEqual(dict(result.source_fields)["category"], "one, two")

    def test_partial_write_and_empty_subject(self):
        source = br"{\rtf1{\info{\title Old}{\author Alice}{\subject Sea}{\category old}}BODY}"
        result = write_metadata(source, RtfMetadata(title="New"))
        parsed = read_metadata(result.data).metadata
        self.assertEqual(parsed.title, "New")
        self.assertEqual(parsed.authors, ("Alice",))
        self.assertEqual(parsed.subjects, ("Sea",))
        self.assertEqual(parsed.tags, ("old",))
        self.assertTrue(result.data.endswith(b"BODY}"))
        empty = read_metadata(write_metadata(source, RtfMetadata(title="", authors=(), tags=())).data)
        self.assertIsNone(empty.metadata.title)
        self.assertIsNone(empty.metadata.authors)
        self.assertIsNone(empty.metadata.tags)

    def test_hostile_text_and_existing_non_ascii_info(self):
        source = b"{\\rtf1\\ansi{\\info{\\title Old\xff\xfe}}BODY}"
        metadata = RtfMetadata(title="New {title}\\path \x00\ud800 😀")
        result = write_metadata(source, metadata)
        self.assertEqual(read_metadata(result.data).metadata.title, "New {title}\\path 😀")
        self.assertNotIn(b"\x00", result.data)
        self.assertTrue(result.data.endswith(b"BODY}"))

    def test_missing_info_and_unclosed_info(self):
        source = br"{\rtf1 body}"
        self.assertEqual(write_metadata(source, RtfMetadata(title="", authors=())).data, source)
        self.assertEqual(read_metadata(write_metadata(source, RtfMetadata(title="New")).data).metadata.title, "New")
        self.assertEqual(read_metadata(br"{\rtf1{\info{\title Found}").metadata.title, "Found")

    def test_modes_do_not_leak_between_threads(self):
        source = br"{\rtf1 body}"
        metadata = RtfMetadata(title="Title", subjects=("Sea",), comments="About")

        def round_trip(mode):
            options = RtfOptions(subject_mode=mode)
            data = write_metadata(source, metadata, options=options).data
            result = read_metadata(data, options=options)
            self.assertEqual(result.metadata.comments, "About")
            self.assertEqual(result.metadata.subjects, ("Sea",) if mode == "subjects" else ())
            self.assertEqual(result.diagnostics, ())

        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(round_trip, ["subjects", "calibre"] * 50))

    def test_no_application_imports_and_invalid_options(self):
        self.assertFalse(any(name.startswith(("LiuXin_alpha", "LiuXin_alpha_plugins")) for name in sys.modules))
        with self.assertRaises(ValueError):
            RtfOptions(subject_mode="unknown")
        with self.assertRaises(TypeError):
            RtfOptions(fallback_on_parse_error="yes")
        with self.assertRaises(TypeError):
            read_metadata("not bytes")


if __name__ == "__main__":
    unittest.main()
