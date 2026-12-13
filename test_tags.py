"""Unit tests for pure multi-tag parsing, filtering, merging, and editing logic."""
import unittest
from tag_logic import (TagStateFilter, canonicalize_tags, merge_note_tags,
                       note_matches_tag_state, parse_tags, partition_tag_status,
                       replace_token_at_cursor, toggle_tag_in_text, token_at_cursor)


class ParseTagsTests(unittest.TestCase):
    def test_empty_input_uses_default_tag(self):
        parsed = parse_tags("   ", collection_tags=["Duplicate", "review::jp"])
        self.assertEqual(parsed.effective_tags, ["Duplicate"])
        self.assertEqual(parsed.new_tags, [])
        self.assertEqual(parsed.invalid_tags, [])
        self.assertTrue(parsed.is_valid)
        self.assertTrue(parsed.is_default)

    def test_empty_input_marks_default_as_new_when_absent_from_collection(self):
        parsed = parse_tags("", collection_tags=["review::jp"])
        self.assertEqual(parsed.effective_tags, ["duplicate"])
        self.assertEqual(parsed.new_tags, ["duplicate"])
        self.assertTrue(parsed.is_valid)
        self.assertTrue(parsed.is_default)

    def test_splits_whitespace_deduplicates_and_canonicalizes_collection_casing(self):
        parsed = parse_tags(
            "  jp::REVIEW\tNewTag\nJP::review  newtag  ",
            collection_tags=["JP::Review", "Other"],
        )
        self.assertEqual(parsed.effective_tags, ["JP::Review", "NewTag"])
        self.assertEqual(parsed.new_tags, ["NewTag"])
        self.assertEqual(parsed.invalid_tags, [])
        self.assertTrue(parsed.is_valid)
        self.assertFalse(parsed.is_default)

    def test_flags_malformed_hierarchy_segments_while_allowing_valid_colons(self):
        parsed = parse_tags("valid:single jp::review::kanji ::lead trail:: mid::::seg ::")
        self.assertEqual(parsed.effective_tags, ["valid:single", "jp::review::kanji"])
        self.assertEqual(parsed.invalid_tags, ["::lead", "trail::", "mid::::seg", "::"])
        self.assertFalse(parsed.is_valid)
        self.assertEqual(parsed.new_tags, ["valid:single", "jp::review::kanji"])

    def test_canonicalize_tags_rechecks_against_live_collection_tags(self):
        effective, new_tags = canonicalize_tags(["review::jp", "brand_new"], ["Review::JP"])
        self.assertEqual(effective, ["Review::JP", "brand_new"])
        self.assertEqual(new_tags, ["brand_new"])


class TagStatusTests(unittest.TestCase):
    def test_multi_tag_partition_treats_partial_as_missing_tags(self):
        effective = ["duplicate", "review::jp"]
        notes = {
            1: ["DUPLICATE", "Review::JP"],
            2: ["duplicate"],
            3: [],
        }
        already, missing = partition_tag_status(notes, effective)
        self.assertEqual(already, {1})
        self.assertEqual(missing, {2, 3})

    def test_note_matches_tag_state_for_already_tagged_missing_tags_and_any(self):
        effective = ["duplicate", "review::jp"]
        self.assertTrue(note_matches_tag_state(["Duplicate", "review::JP"], effective, TagStateFilter.ALREADY_TAGGED))
        self.assertFalse(note_matches_tag_state(["Duplicate", "review::JP"], effective, TagStateFilter.MISSING_TAGS))
        self.assertFalse(note_matches_tag_state(["duplicate"], effective, TagStateFilter.ALREADY_TAGGED))
        self.assertTrue(note_matches_tag_state(["duplicate"], effective, TagStateFilter.MISSING_TAGS))
        self.assertFalse(note_matches_tag_state([], effective, TagStateFilter.ALREADY_TAGGED))
        self.assertTrue(note_matches_tag_state([], effective, TagStateFilter.MISSING_TAGS))
        self.assertTrue(note_matches_tag_state([], effective, TagStateFilter.ANY))
        with self.assertRaises(ValueError):
            note_matches_tag_state([], effective, "unknown")

    def test_merge_note_tags_preserves_existing_casing_and_avoids_duplicates(self):
        merged = merge_note_tags(["Duplicate", "known"], ["duplicate", "review::jp", "Review::JP"])
        self.assertEqual(merged, ["Duplicate", "known", "review::jp"])


class TokenEditingTests(unittest.TestCase):
    def test_token_at_cursor_extracts_active_word(self):
        self.assertEqual(token_at_cursor("dup::kanji rev", 14), (11, 14, "rev"))
        self.assertEqual(token_at_cursor("dup::kanji ", 11), (11, 11, ""))
        self.assertEqual(token_at_cursor("foo rev bar", 5), (4, 7, "rev"))

    def test_replace_token_at_end_appends_space(self):
        text, cursor = replace_token_at_cursor("dup::kanji rev", 14, "review::jp")
        self.assertEqual(text, "dup::kanji review::jp ")
        self.assertEqual(cursor, len("dup::kanji review::jp "))

    def test_replace_token_in_middle_does_not_double_space(self):
        text, cursor = replace_token_at_cursor("foo re bar", 6, "review::jp")
        self.assertEqual(text, "foo review::jp bar")
        self.assertEqual(cursor, len("foo review::jp"))

    def test_toggle_tag_checks_and_unchecks_preserving_other_tags(self):
        added = toggle_tag_in_text("brand_new", "review::jp", True, collection_tags=["Review::JP"])
        self.assertEqual(added, "brand_new Review::JP")
        no_dup = toggle_tag_in_text("brand_new review::jp", "Review::JP", True, collection_tags=["Review::JP"])
        self.assertEqual(no_dup, "brand_new Review::JP")
        removed = toggle_tag_in_text("brand_new REVIEW::jp other", "review::jp", False, collection_tags=["Review::JP"])
        self.assertEqual(removed, "brand_new other")
        emptied = toggle_tag_in_text("brand_new", "BRAND_NEW", False)
        self.assertEqual(emptied, "")


if __name__ == "__main__":
    unittest.main()
