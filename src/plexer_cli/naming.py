"""
Plexer - Normalize media files for use with Plex Media Server

Module: Naming - work out the qualifiers that distinguish one file from its neighbours

Renaming a file to the movie's name plus its original extension throws away everything that told it
apart from the other files beside it: a subtitle's language, a multi-part marker, a sample clip.
Several files in one directory then want the same destination, and one silently replaces the other
(see #177). This module recovers the qualifiers Plex understands so those files keep distinct,
meaningful names.

Qualifiers are read as whole separator-delimited tokens from the END of a file's stem, stopping at
the first token that isn't recognized. Reading from the end is what keeps release tags out: in
`the.matrix.1999.1080p.cd1` the scan takes `cd1` and stops at `1080p`. Nothing is matched as a
substring, so `DTS` or `x264` can never be read as a language code.
"""

import re
from dataclasses import dataclass, field

from .const import (
    ARTIFACT_EXTRAS_KEYWORDS,
    ARTIFACT_LANGUAGE_CODES,
    ARTIFACT_PART_KEYWORDS,
    ARTIFACT_PART_SEPARATOR,
    ARTIFACT_SAMPLE_KEYWORDS,
    ARTIFACT_SUBTITLE_FILE_EXTENSIONS,
    ARTIFACT_SUBTITLE_FLAGS,
)

# any run of the separators used in release names
# also splits on bracketing so that a token such as "[en]" is read as "en"
TOKEN_SEPARATOR_REGEX = r"[ ._\-\[\]()]+"
# multi-part marker with its number attached, e.g. "cd1", "part02"
GLUED_PART_REGEX = rf"^({'|'.join(sorted(ARTIFACT_PART_KEYWORDS))})(\d+)$"

_token_separator_reg = re.compile(TOKEN_SEPARATOR_REGEX)
_glued_part_reg = re.compile(GLUED_PART_REGEX)


@dataclass
class Qualifier:
    """
    The metadata qualifiers recovered from a file name, and the Plex-formatted suffix they produce, e.g. `-cd1.en.sdh`
    """

    multi_part_marker: str = ""  # normalized multi-part indicator, e.g. "cd1"
    language: str = ""  # subtitle language code, e.g. "en"
    flags: list = field(default_factory=list)  # subtitle flags, e.g. ["forced"]
    extra_type: str = ""  # local extra media type, e.g. "trailer", "extras"
    is_sample: bool = False  # indicates whether the file is a sample clip (true) or the full media (false)

    def generate_suffix(self) -> str:
        """
        Render the qualifiers as the string that sits between the movie name and the file extension.

        A local extra is named `<media>-<extra_type>`, which is its own convention and replaces the rest;
        everything else composes as e.g. `<movie> - cd1.en.forced`.
        """

        if self.extra_type:
            return f"-{self.extra_type}"

        suffix = ""

        if self.multi_part_marker:
            suffix += f"{ARTIFACT_PART_SEPARATOR}{self.multi_part_marker}"

        if self.language:
            suffix += f".{self.language}"

        for flag in self.flags:
            suffix += f".{flag}"

        return suffix

    def is_empty(self) -> bool:
        """
        Flag denoting whether any metadata was recovered from the file name (true) or not (false).
        """

        return not (
            self.multi_part_marker
            or self.language
            or self.flags
            or self.extra_type
            or self.is_sample
        )


def tokenize(filename_stem: str) -> list:
    """
    Split a file name stem into the lowercased tokens that qualifiers are matched against
    """

    return [
        token.lower() for token in _token_separator_reg.split(filename_stem) if token
    ]


def extract_qualifier(filename_stem: str, file_ext: str) -> Qualifier:
    """
    Recover the qualifiers from the end of the given file name stem.

    `file_ext` dictates which group of qualifiers are in consideration.

    Language codes and track flags are only read from subtitle files since a video has no language
    tag, and a two-letter release token (`BR`, `IT`) would otherwise be read as one.

    Starting at the end of the file name, scanning stops at the first unrecognized token. That ensures
    only genuine qualifiers are consumed.
    """

    qualifier = Qualifier()
    is_subtitle = file_ext.lower() in ARTIFACT_SUBTITLE_FILE_EXTENSIONS

    tokens = tokenize(filename_stem)
    idx = len(tokens) - 1
    while idx >= 0:
        current_token = tokens[idx]

        if not qualifier.multi_part_marker:
            # multi-part marker _with its number attached_, e.g. "cd1"
            glued_part = _glued_part_reg.match(current_token)
            if glued_part:
                qualifier.multi_part_marker = (
                    f"{glued_part.group(1)}{int(glued_part.group(2))}"
                )
                idx -= 1
                continue

            # multi-part marker _separated from its number_, e.g. "cd.1" or "part 2"
            if idx > 0:
                prev_token = tokens[idx - 1]
                if prev_token in ARTIFACT_PART_KEYWORDS and current_token.isdigit():
                    qualifier.multi_part_marker = f"{prev_token}{int(current_token)}"
                    idx -= 2
                    continue

        if current_token in ARTIFACT_SAMPLE_KEYWORDS:
            qualifier.is_sample = True
            idx -= 1
            continue
        elif current_token in ARTIFACT_EXTRAS_KEYWORDS and not qualifier.extra_type:
            qualifier.extra_type = current_token
            idx -= 1

            continue
        elif (
            is_subtitle
            and current_token in ARTIFACT_SUBTITLE_FLAGS
            and current_token not in qualifier.flags
        ):
            # keep flags in the order the constant declares, so the name doesn't depend on the
            # order they happened to appear in
            qualifier.flags.append(current_token)
            qualifier.flags.sort(key=ARTIFACT_SUBTITLE_FLAGS.index)
            idx -= 1

            continue
        elif (
            is_subtitle
            and not qualifier.language
            and current_token in ARTIFACT_LANGUAGE_CODES
        ):
            qualifier.language = current_token
            idx -= 1

            continue

        # we should only reach here once we encounter a non-qualifier token
        break

    return qualifier
