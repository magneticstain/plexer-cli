"""
Plexer Unit Tests - Naming.py
"""

import pytest

from plexer_cli.naming import Qualifier, extract_qualifier, tokenize


class TestTokenize:
    """
    Unit Tests - tokenize()
    """

    @pytest.mark.parametrize(
        "stem,expected",
        [
            ("movie", ["movie"]),
            ("the.matrix.1999", ["the", "matrix", "1999"]),
            ("The_Matrix-1999 1080p", ["the", "matrix", "1999", "1080p"]),
            ("movie[en]", ["movie", "en"]),
            ("movie (2019)", ["movie", "2019"]),
            ("movie...en", ["movie", "en"]),
            ("", []),
            (".-_", []),
        ],
    )
    def test_tokenize(self, stem, expected):
        """Test that stems split into lowercased tokens on every common separator"""

        assert tokenize(stem) == expected


class TestExtractQualifier:
    """
    Unit Tests - extract_qualifier()
    """

    ###
    # multi-part markers
    ###

    @pytest.mark.parametrize(
        "stem,expected_part",
        [
            ("CD1", "cd1"),
            ("cd2", "cd2"),
            ("movie.cd1", "cd1"),
            ("movie.part1", "part1"),
            ("movie.pt2", "pt2"),
            ("movie.disc1", "disc1"),
            ("movie.disk3", "disk3"),
            ("movie.dvd2", "dvd2"),
            ("movie.cd.1", "cd1"),
            ("movie.part 2", "part2"),
            ("movie-pt-3", "pt3"),
            # leading zeroes are normalized, so part01 and part1 don't become two different names
            ("movie.part01", "part1"),
            ("the.matrix.1999.1080p.cd1", "cd1"),
        ],
    )
    def test_part_markers(self, stem, expected_part):
        """Test that multi-part markers are recovered and normalized"""

        qualifier = extract_qualifier(filename_stem=stem, file_ext=".avi")

        assert qualifier.multi_part_marker == expected_part
        assert qualifier.generate_suffix() == f" - {expected_part}"

    @pytest.mark.parametrize(
        "stem",
        [
            "movie",
            "movie.2",  # a bare number with no part keyword before it
            "the.matrix.1999.1080p",
            "movie.cd",  # a part keyword with no number
            "movie.1080p.x264-GROUP",
        ],
    )
    def test_no_part_marker(self, stem):
        """Test that names without a multi-part marker produce no qualifier"""

        assert (
            extract_qualifier(filename_stem=stem, file_ext=".mkv").multi_part_marker
            == ""
        )

    ###
    # subtitle language codes and flags
    ###

    @pytest.mark.parametrize(
        "stem,expected_suffix",
        [
            ("movie.en", ".en"),
            ("en", ".en"),
            ("movie.es", ".es"),
            ("movie.eng", ".eng"),
            ("movie.pt", ".pt"),
            ("movie.zh", ".zh"),
            ("movie.en.forced", ".en.forced"),
            ("movie.forced.en", ".en.forced"),
            ("movie.en.sdh", ".en.sdh"),
            ("movie.eng.forced.sdh", ".eng.forced.sdh"),
            ("movie.forced", ".forced"),
            ("movie.cd1.en", " - cd1.en"),
            ("movie.en.cd2", " - cd2.en"),
        ],
    )
    def test_subtitle_qualifiers(self, stem, expected_suffix):
        """Test that a subtitle's language and track flags are recovered"""

        assert (
            extract_qualifier(filename_stem=stem, file_ext=".srt").generate_suffix()
            == expected_suffix
        )

    def test_subtitle_flag_order_is_stable(self):
        """Test that flags come out in a fixed order regardless of how they appeared"""

        forced_first = extract_qualifier(
            filename_stem="movie.en.forced.sdh", file_ext=".srt"
        )
        sdh_first = extract_qualifier(
            filename_stem="movie.en.sdh.forced", file_ext=".srt"
        )

        assert (
            forced_first.generate_suffix()
            == sdh_first.generate_suffix()
            == ".en.forced.sdh"
        )

    def test_language_codes_only_apply_to_subtitles(self):
        """Test that a two-letter token in a video name is not read as a language code"""

        # "it" is the ISO 639-1 code for Italian, but on a video it's just a release token
        assert (
            extract_qualifier(filename_stem="movie.it", file_ext=".mkv").language == ""
        )
        assert (
            extract_qualifier(filename_stem="movie.it", file_ext=".srt").language
            == "it"
        )

    @pytest.mark.parametrize(
        "token",
        [
            "dts",
            "aac",
            "ac3",
            "x264",
            "x265",
            "hdr",
            "web",
            "webrip",
            "bluray",
            "1080p",
            "720p",
            "hevc",
            "avc",
            "proper",
            "repack",
            "group",
        ],
    )
    def test_release_tags_are_not_qualifiers(self, token):
        """Test that common release tags are never mistaken for a qualifier

        This is the failure mode called out in #177 review: a regex like `[a-z]{2,3}` matches 'DTS'.
        """

        for file_ext in (".mkv", ".srt"):
            qualifier = extract_qualifier(
                filename_stem=f"the.matrix.1999.{token}", file_ext=file_ext
            )

            assert qualifier.is_empty(), f"{token} ({file_ext}) matched {qualifier}"

    ###
    # samples and local extras
    ###

    @pytest.mark.parametrize(
        "stem",
        ["sample", "movie.sample", "the.matrix.1999.sample", "The-Matrix-SAMPLE"],
    )
    def test_sample_detected(self, stem):
        """Test that a sample clip is recognized"""

        assert extract_qualifier(filename_stem=stem, file_ext=".mkv").is_sample is True

    def test_sample_not_detected_mid_name(self):
        """Test that 'sample' is only recognized as a trailing token, not anywhere in the name"""

        # scanning stops at "1999", so the earlier token is never reached
        assert (
            extract_qualifier(
                filename_stem="sample.movie.1999", file_ext=".mkv"
            ).is_sample
            is False
        )

    @pytest.mark.parametrize(
        "stem,expected_type",
        [
            ("movie-trailer", "trailer"),
            ("movie.trailer", "trailer"),
            ("movie-featurette", "featurette"),
            ("movie-behindthescenes", "behindthescenes"),
            ("movie-deleted", "deleted"),
        ],
    )
    def test_local_extras(self, stem, expected_type):
        """Test that Plex local extra types are recovered and rendered in their own format"""

        qualifier = extract_qualifier(filename_stem=stem, file_ext=".mkv")

        assert qualifier.extra_type == expected_type
        assert qualifier.generate_suffix() == f"-{expected_type}"

    def test_extra_type_replaces_other_qualifiers(self):
        """Test that the local extra format wins, since it is a different convention entirely"""

        qualifier = extract_qualifier(
            filename_stem="movie.cd1.trailer", file_ext=".mkv"
        )

        assert qualifier.generate_suffix() == "-trailer"

    ###
    # general behavior
    ###

    def test_scanning_stops_at_first_unrecognized_token(self):
        """Test that only a trailing run of qualifiers is consumed"""

        # the "en" here sits before an unrecognized token, so it must not be picked up
        qualifier = extract_qualifier(filename_stem="movie.en.1080p", file_ext=".srt")

        assert qualifier.is_empty()

    def test_empty_qualifier_renders_no_suffix(self):
        """Test that a name with nothing to recover produces an empty suffix"""

        qualifier = extract_qualifier(
            filename_stem="the.matrix.1999.1080p", file_ext=".mkv"
        )

        assert qualifier.is_empty()
        assert qualifier.generate_suffix() == ""

    def test_extensions_are_matched_case_insensitively(self):
        """Test that an uppercase subtitle extension still enables subtitle qualifiers"""

        assert (
            extract_qualifier(filename_stem="movie.en", file_ext=".SRT").language
            == "en"
        )

    def test_duplicate_flags_are_not_repeated(self):
        """Test that the same flag appearing twice is only recorded once"""

        qualifier = extract_qualifier(
            filename_stem="movie.forced.forced", file_ext=".srt"
        )

        assert qualifier.flags == ["forced"]

    def test_qualifier_is_empty_defaults(self):
        """Test that a freshly constructed Qualifier is empty and renders nothing"""

        qualifier = Qualifier()

        assert qualifier.is_empty()
        assert qualifier.generate_suffix() == ""
