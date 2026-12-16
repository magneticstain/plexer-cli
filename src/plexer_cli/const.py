"""
Plexer - Normalize media files for use with Plex Media Server

Module: Const - collection of global variables used across the application
"""

ARTIFACT_NAME_REGEX = r"^(.+) (\([\d]{4}\)) ?(\{edition-.+\})?$"
ARTIFACT_HEURISTICS_PATTERNS = {
    "name": r"^(.+?)([\.\-\_\(\[][1|2])",  # anything before the first instance of commonly-used separators
    # Match longer names first and allow underscores as token separators.
    "common_editions": (
        r"(?<![a-z0-9])(?:"
        r"(?:director'?s|final|extended|theatrical|unrated|ultimate)[._ -](?:cut|edit(?:ion)?)"
        r"|extended|unrated|uncut|remastered|imax"
        r")(?![a-z0-9])"
    ),
    "edition": r"([A-Za-z0-9']+)([\.\-\_ ]{1})([Ee][Dd][Ii][Tt][Ii][Oo][Nn])|(?:{edition-)(.+)(?:})",  # "XXX edition" (case-insensitive) or standard Plex format
    "release_year": r"(19|20)([0-9]{2})",  # any 4 digit number between 1900 and 2099
}
# file extensions to keep (and rename) inside media directories; any other file is deleted
# extensions are compared in lowercase, so entries must be lowercase and include the leading period
ARTIFACT_VIDEO_FILE_EXTENSIONS = frozenset(
    {
        ".avi",
        ".m2ts",
        ".m4v",
        ".mkv",
        ".mov",
        ".mp4",
        ".mpeg",
        ".mpg",
        ".ts",
        ".webm",
        ".wmv",
    }
)
ARTIFACT_SUBTITLE_FILE_EXTENSIONS = frozenset(
    {
        ".ass",
        ".idx",  # VobSub index (paired with .sub)
        ".smi",
        ".srt",
        ".ssa",
        ".sub",
        ".vtt",
    }
)
ARTIFACT_METADATA_FILE_EXTENSIONS = frozenset({".nfo"})
ARTIFACT_FILE_EXTENSION_WHITELIST = (
    ARTIFACT_VIDEO_FILE_EXTENSIONS
    | ARTIFACT_SUBTITLE_FILE_EXTENSIONS
    | ARTIFACT_METADATA_FILE_EXTENSIONS
)
# fallback for videos with an unrecognized extension: keep any file libmagic detects as video
ARTIFACT_VIDEO_MIME_TYPE_PREFIX = "video/"

###
# Name qualifiers
#
# A file's new name is the movie's name plus its original extension, which on its own throws away
# anything that distinguished it from its neighbors: a subtitle's language, a multi-part marker, a
# sample. Several files in one directory then map to the same destination file. These token sets are
# used to recognize the qualifiers that Plex understands and carry them over to the new name.
#
# Tokens are matched against whole, lowercased, separator-delimited tokens at the END of a file's
# stem, never as substrings, so that a release tag such as "x264" or "DTS" can't be mistaken for one.
###

# multi-part markers; Plex stacks files named e.g. "Movie (2019) - cd1.mkv" into one playable item
# https://support.plex.tv/articles/200381043-multi-part-movies/
ARTIFACT_PART_KEYWORDS = frozenset({"cd", "disc", "disk", "dvd", "part", "pt"})
# separator placed between the movie name and a multi-part marker, per the Plex convention above
ARTIFACT_PART_SEPARATOR = " - "

# local extras, recognized by Plex when the file name ends in "-<type>"
# https://support.plex.tv/articles/local-files-for-trailers-and-extras/
ARTIFACT_EXTRAS_KEYWORDS = frozenset(
    {
        "behindthescenes",
        "deleted",
        "extras",
        "featurette",
        "interview",
        "other",
        "scene",
        "short",
        "trailer",
    }
)

# sample clips: a few seconds of the movie shipped alongside it. These are the files that made #177
# destructive, since a sample maps to exactly the same name as the real video. They are left alone
# rather than renamed, so the real video can take the Plex name.
ARTIFACT_SAMPLE_KEYWORDS = frozenset({"sample"})

# subtitle track flags Plex understands, e.g. "Movie (2019).en.forced.srt"
ARTIFACT_SUBTITLE_FLAGS = ("forced", "sdh")

# TODO: replace consts below with language code lookup library
# ISO 639-1 (two-letter) language codes, used to preserve a subtitle's language in its new name
# fmt: off
ARTIFACT_LANGUAGE_CODES_ISO_639_1 = frozenset(
    {
        "aa", "ab", "ae", "af", "ak", "am", "an", "ar", "as", "av", "ay", "az",
        "ba", "be", "bg", "bh", "bi", "bm", "bn", "bo", "br", "bs",
        "ca", "ce", "ch", "co", "cr", "cs", "cu", "cv", "cy",
        "da", "de", "dv", "dz",
        "ee", "el", "en", "eo", "es", "et", "eu",
        "fa", "ff", "fi", "fj", "fo", "fr", "fy",
        "ga", "gd", "gl", "gn", "gu", "gv",
        "ha", "he", "hi", "ho", "hr", "ht", "hu", "hy", "hz",
        "ia", "id", "ie", "ig", "ii", "ik", "io", "is", "it", "iu",
        "ja", "jv",
        "ka", "kg", "ki", "kj", "kk", "kl", "km", "kn", "ko", "kr", "ks", "ku", "kv", "kw", "ky",
        "la", "lb", "lg", "li", "ln", "lo", "lt", "lu", "lv",
        "mg", "mh", "mi", "mk", "ml", "mn", "mr", "ms", "mt", "my",
        "na", "nb", "nd", "ne", "ng", "nl", "nn", "no", "nr", "nv", "ny",
        "oc", "oj", "om", "or", "os",
        "pa", "pi", "pl", "ps", "pt",
        "qu",
        "rm", "rn", "ro", "ru", "rw",
        "sa", "sc", "sd", "se", "sg", "si", "sk", "sl", "sm", "sn", "so", "sq", "sr", "ss", "st", "su", "sv", "sw",
        "ta", "te", "tg", "th", "ti", "tk", "tl", "tn", "to", "tr", "ts", "tt", "tw", "ty",
        "ug", "uk", "ur", "uz",
        "ve", "vi", "vo",
        "wa", "wo",
        "xh",
        "yi", "yo",
        "za", "zh", "zu",
    }
)
# ISO 639-2 (three-letter) codes for the languages that realistically ship as subtitle tracks.
# Deliberately curated rather than complete: the full list includes collective codes such as "ssa"
# that collide with subtitle extensions and release tags.
ARTIFACT_LANGUAGE_CODES_ISO_639_2 = frozenset(
    {
        "afr", "alb", "ara", "baq", "ben", "bos", "bul", "cat", "ces", "chi",
        "cze", "dan", "deu", "dut", "ell", "eng", "epo", "est", "eus", "fas",
        "fil", "fin", "fra", "fre", "ger", "gle", "glg", "gre", "heb", "hin",
        "hrv", "hun", "ice", "ind", "isl", "ita", "jpn", "kan", "kor", "lat",
        "lav", "lit", "mal", "mar", "may", "mkd", "msa", "mul", "nld", "nor",
        "per", "pol", "por", "pan", "ron", "rum", "rus", "slk", "slo", "slv",
        "spa", "sqi", "srp", "swa", "swe", "tam", "tel", "tgl", "tha", "tur",
        "ukr", "und", "urd", "vie", "zho", "zul",
    }
)
ARTIFACT_LANGUAGE_CODES = (
    ARTIFACT_LANGUAGE_CODES_ISO_639_1 | ARTIFACT_LANGUAGE_CODES_ISO_639_2
)
