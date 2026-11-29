"""
Plexer - Normalize media files for use with Plex Media Server

Module: Metadata - code for analyzing and managing video metadata
"""

import re

from logzero import logger
from prompt_toolkit import PromptSession

from .const import ARTIFACT_HEURISTICS_PATTERNS


class Metadata:
    """
    Code used for managing the metadata of a given video file, especially names
    """

    name = ""
    edition = ""
    release_year = 1900
    metadata_found = False

    def __init__(
        self, name="", edition="", release_year=1900, metadata_found=False
    ) -> None:
        self.name = name
        self.edition = edition
        if release_year >= 0:
            self.release_year = release_year
        self.metadata_found = metadata_found

    def scrub_artifact_name(self, artifact_name: str) -> str:
        """
        Remove common separators and file extensions from given artifact name.

        Typically used to produce a cleaner string as part of heuristic analysis.
        """

        logger.debug("scrubbing artifact name: %s", artifact_name)

        # replace common separators with spaces and strip surrounding whitespace
        scrubbed_name = re.sub(r"[\.\_\-\(\)\[\]]+", " ", artifact_name).strip()

        logger.debug("artifact name post-scrubbing: %s", scrubbed_name)

        return scrubbed_name

    def prompt_user_for_metadata(self) -> None:
        """
        Prompt the user for metadata values via CLI input
        """

        logger.debug("prompting user for metadata input")

        prompt_sess = PromptSession()

        user_name = prompt_sess.prompt(
            "Enter the correct name for this media: ", default=self.name
        )
        user_edition = prompt_sess.prompt(
            "Enter the correct edition for this media (optional): ",
            default=self.edition,
        )
        user_release_year = prompt_sess.prompt(
            "Enter the release year for this media: ",
            default=str(
                self.release_year
            ),  # `default` argument _must_ be a string, per docs
        )

        self.name = user_name
        self.edition = user_edition
        self.release_year = int(user_release_year)
        self.metadata_found = True

    def do_heuristic_analysis(self, file_name: str) -> bool:
        """
        Analyze given file name and attempt to extract metadata values via heuristics
        """

        logger.debug("performing heuristic analysis on artifact: %s", file_name)

        # perform basic heuristics
        ## NAME
        possible_name = re.search(ARTIFACT_HEURISTICS_PATTERNS["name"], file_name)
        if possible_name:
            self.name = self.scrub_artifact_name(possible_name.group(1))

        ## EDITION
        # try checking for commonly-used edition names first
        possible_edition = re.search(
            ARTIFACT_HEURISTICS_PATTERNS["common_editions"], file_name
        )
        if possible_edition and possible_edition.group(0):
            self.edition = self.scrub_artifact_name(possible_edition.group(0))
        else:
            # if common edition names aren't found, try using a more generic pattern
            possible_edition = re.search(
                ARTIFACT_HEURISTICS_PATTERNS["edition"], file_name
            )

            if possible_edition:
                if possible_edition.group(1):
                    self.edition = self.scrub_artifact_name(possible_edition.group(1))
                elif possible_edition.group(2):
                    self.edition = self.scrub_artifact_name(possible_edition.group(2))

        ## RELEASE YEAR
        possible_release_year = re.findall(
            ARTIFACT_HEURISTICS_PATTERNS["release_year"], file_name
        )
        if possible_release_year:
            # if multiple years are found, take the last one since it's more likely to be the correct value
            # (e.g. "Movie.Name.1999.1080p.2020" should yield 2020 as the release year, not 1999)
            self.release_year = int(
                "".join(possible_release_year[-1])
            )  # Ex: [('19', '99'), ('20', '20')] -> ('20', '20') -> 2020

        if possible_name and possible_release_year:
            logger.debug(
                "heuristic analysis results - name: %s, edition: %s, release_year: %d",
                self.name,
                self.edition,
                self.release_year,
            )

            self.metadata_found = True
            return True

        logger.debug("heuristic analysis produced partial or no results")
        self.metadata_found = (
            False  # in case it has been overwritten from the default value
        )

        return False
