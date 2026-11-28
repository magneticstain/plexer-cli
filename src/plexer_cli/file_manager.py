"""
Plexer - Normalize media files for use with Plex Media Server

Module: File Manager - code for file-related ops
"""

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from logzero import logger
from magic import from_file

from .artifact import Artifact
from .const import (
    ARTIFACT_FILE_EXTENSION_WHITELIST,
    ARTIFACT_NAME_REGEX,
    ARTIFACT_VIDEO_MIME_TYPE_PREFIX,
)
from .metadata import Metadata
from .naming import extract_qualifier


@dataclass
class RunResult:
    """
    What a run of process_artifacts did, including everything it declined to do

    Renames that were refused or failed used to be indistinguishable from successful ones, which is
    how #177 could half-finish a tree without saying so. Collecting them here lets the caller report
    them and exit non-zero.
    """

    renamed: int = 0
    deleted: int = 0
    skipped: list = field(default_factory=list)
    collisions: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        """Check whether the run finished with nothing refused and nothing failed"""

        return not self.collisions and not self.errors

    def summary(self) -> list:
        """Render the result as human-readable lines, most important last"""

        renamed_verb = "would rename" if self.dry_run else "renamed"
        deleted_verb = "would delete" if self.dry_run else "deleted"

        lines = [
            f"{renamed_verb} {self.renamed} artifact(s), {deleted_verb} {self.deleted} artifact(s)"
        ]

        for skipped in self.skipped:
            lines.append(f"skipped: {skipped}")

        for collision in self.collisions:
            lines.append(f"COLLISION (left as is): {collision}")

        for error in self.errors:
            lines.append(f"ERROR: {error}")

        return lines


class FileManager:
    """
    Class used for any file-related ops
    """

    src_dir = ""
    dst_dir = ""

    def __init__(self, src_dir, dst_dir) -> None:
        self.src_dir = src_dir
        self.dst_dir = dst_dir

    def get_artifacts(self, tgt_dir="") -> list:
        """
        Gather the names of all files and directories in a given directory and return as list.

        Target directory is the source directory by default, but can be specified via parameter.

        Entries are sorted so that a run over the same tree always does the same work in the same
        order. os.scandir order is arbitrary, which is what made it unpredictable which of two
        colliding files survived (see #177).
        """

        artifacts = []
        tgt_dir = tgt_dir if tgt_dir else self.src_dir

        with os.scandir(tgt_dir) as sd_iter:
            entries = sorted(sd_iter, key=lambda entry: entry.name)

        for entry in entries:
            if entry.is_symlink():
                logger.info("skipping symlink for security purposes: %s", entry.path)
                continue
            elif entry.is_dir(follow_symlinks=False):
                mime_type = "directory"
            elif entry.is_file(follow_symlinks=False):
                try:
                    mime_type = from_file(entry.path, mime=True)
                except OSError as e:
                    logger.error("cannot read artifact %s: %s", entry.path, e)
                    continue
            else:
                continue  # fifo, socket, device, etc

            artifacts.append(
                Artifact(
                    name=entry.name,
                    path=entry.path,
                    mime_type=mime_type,
                )
            )

        return artifacts

    def is_within_src_dir(self, path) -> bool:
        """
        Check if the filesystem location affected by an operation on the given path is inside the source directory

        Only the parent directory is resolved, since renames and deletes act on a symlink itself, not its target.

        This is a security measure to prevent deletion of files outside of the source directory. See GHSA-6hrq-p4m3-h6rf.
        """

        tgt_path = Path(path)

        # automatically reject recursive paths
        if tgt_path.name in ("", ".", ".."):
            return False

        # resolve parent directory of the target path and check if within the source directory
        try:
            affected_path = tgt_path.parent.resolve() / tgt_path.name
        except (OSError, RuntimeError):
            # fail closed if the path can't be resolved (e.g. symlink loops)
            return False

        src_dir = Path(self.src_dir).resolve()

        return src_dir in affected_path.parents

    def check_artifact(self, artifact: Artifact) -> bool:
        """
        Perform any checks needed to determine if the artifact is valid for further processing

        Right now, this includes:
            * Checking if the artifact name is in a valid format required by Plex
        """

        valid_artifact = False

        artifact_name_reg = re.compile(ARTIFACT_NAME_REGEX)
        if artifact_name_reg.match(artifact.name):
            logger.debug(f"artifact name format is VALID: {artifact.name}")

            valid_artifact = True
        else:
            logger.debug(f"artifact name format is INVALID: {artifact.name}")

        return valid_artifact

    def is_whitelisted_artifact(self, artifact: Artifact) -> bool:
        """
        Check if the given file artifact is a type that should be kept (and renamed) instead of deleted

        The file extension is checked first, since libmagic can't reliably identify subtitle and metadata files
        (e.g. .srt, .sub, and .nfo files are often detected as text/plain or application/octet-stream). Files with
        an unrecognized extension are still kept if libmagic detects them as a `video/*` MIME type.

        Check is case-insensitive, and the leading period is required for file extensions.
        """

        artifact_file_ext = Path(artifact.name).suffix.lower()

        if artifact_file_ext in ARTIFACT_FILE_EXTENSION_WHITELIST:
            return True
        else:
            # try fallback
            return artifact.mime_type.startswith(ARTIFACT_VIDEO_MIME_TYPE_PREFIX)

    ###
    # path and name helpers
    ###

    @staticmethod
    def path_exists(path) -> bool:
        """
        Check whether anything at all occupies the given path

        Deliberately does not follow symlinks: a dangling symlink still occupies its name, and
        os.rename() would replace it without complaint.
        """

        return os.path.lexists(path)

    @staticmethod
    def same_file(first, second) -> bool:
        """
        Check whether two paths are the same filesystem object, without following symlinks

        Two different path strings can name one file: a hard link, or a rename that only changes
        letter case on a case-insensitive filesystem. Neither is an overwrite.
        """

        try:
            return os.path.samestat(os.lstat(first), os.lstat(second))
        except OSError:
            return False

    @staticmethod
    def build_artifact_name(video_metadata: Metadata) -> str:
        """
        Build the Plex-formatted artifact name, _without_ any qualifier or file extension
        """

        base_artifact_name = f"{video_metadata.name} ({video_metadata.release_year})"

        if video_metadata.edition:
            base_artifact_name += f" {{edition-{video_metadata.edition}}}"

        return base_artifact_name

    @staticmethod
    def get_artifact_qualifier(artifact: Artifact):
        """
        Recover the qualifiers that distinguish the given file artifact from its neighbours
        """

        artifact_file_path = Path(artifact.absolute_path)

        return extract_qualifier(
            filename_stem=artifact_file_path.stem, file_ext=artifact_file_path.suffix
        )

    def build_artifact_dst_path(
        self, artifact: Artifact, video_metadata: Metadata
    ) -> Path:
        """
        Build the path the given artifact should be renamed to, based on the given video metadata.

        For a file, any qualifier recovered from its current name is carried over so that a
        subtitle's language or a multi-part marker survives the rename instead of being dropped and
        colliding with its neighbours.

        The artifact always stays in its current parent directory.
        """

        artifact_file_path = Path(artifact.absolute_path)
        new_artifact_name = self.build_artifact_name(video_metadata)

        if artifact.mime_type == "directory":
            return artifact_file_path.parent / new_artifact_name

        qualifier = self.get_artifact_qualifier(artifact)

        return artifact_file_path.parent / (
            f"{new_artifact_name}{qualifier.generate_suffix()}{artifact_file_path.suffix}"
        )

    def find_duplicate_destinations(
        self, artifacts: list, video_metadata: Metadata
    ) -> set:
        """
        Find the destinations that more than one file artifact in this directory would claim

        Qualifiers resolve most would-be collisions, but not all of them. For example, two differently named subtitles with no language tag still map to one name.

        Finding those before renaming anything means neither is renamed, instead of the first one winning purely because of its position in the directory listing.
        """

        if not video_metadata.metadata_found:
            # no metadata found, so artifact collisions are not possible
            return set()

        destination_counts = Counter()
        for artifact in artifacts:
            # skip any artifacts that will never be renamed, including directories, non-whitelisted files, and samples
            if (
                artifact.mime_type == "directory"
                or not self.is_whitelisted_artifact(artifact=artifact)
                or self.get_artifact_qualifier(artifact).is_sample
                or self.check_artifact(artifact=artifact)
            ):
                continue

            destination = self.build_artifact_dst_path(
                artifact=artifact, video_metadata=video_metadata
            )

            # skip artifacts that are already at their destination
            if Path(artifact.absolute_path).absolute() == destination:
                continue

            destination_counts[destination] += 1

        return {
            destination
            for destination, claims in destination_counts.items()
            if claims > 1
        }

    ###
    # filesystem operations
    ###

    def rename_artifact(
        self,
        artifact: Artifact,
        video_metadata: Metadata,
        dry_run=False,
        result: RunResult | None = None,
    ) -> Artifact:
        """
        Rename an artifact to the new name generated from the given metadata

        Returns the new, updated artifact object. The artifact is left exactly as it was if the
        rename would leave the source directory, or would overwrite something that already exists;
        pass a RunResult to find out which of those happened.
        """

        artifact_file_path = Path(artifact.absolute_path)

        src_file = artifact_file_path.absolute()
        dst_file = self.build_artifact_dst_path(
            artifact=artifact, video_metadata=video_metadata
        )

        logger.debug(
            f"renaming artifact: [ OLD PATH: {src_file} ] to [ NEW PATH: {dst_file} ]"
        )

        if not (self.is_within_src_dir(src_file) and self.is_within_src_dir(dst_file)):
            logger.error(
                "refusing to rename artifact outside of source directory (%s): %s -> %s",
                self.src_dir,
                src_file,
                dst_file,
            )

            if result is not None:
                result.skipped.append(f"{src_file}: outside of the source directory")

            return artifact

        if src_file == dst_file:
            logger.debug(
                "source and destination paths are identical; skipping rename operation"
            )

            return artifact

        # the check that #177 was missing: os.rename() replaces an existing destination without a
        # word, so whichever file happened to be renamed last won
        if self.path_exists(dst_file) and not self.same_file(src_file, dst_file):
            logger.error(
                "refusing to overwrite existing artifact: %s -> %s", src_file, dst_file
            )

            if result is not None:
                result.collisions.append(
                    f"{dst_file}: already exists, so {src_file} was left as is"
                )

            return artifact

        logger.debug(
            f"executing rename operation on filesystem: {src_file} -> {dst_file}"
        )

        if dry_run:
            logger.debug("dry run enabled; skipping actual rename operation")

            if result is not None:
                result.renamed += 1

            return artifact

        os.rename(src_file, dst_file)

        artifact.name = (
            dst_file.name if artifact.mime_type == "directory" else dst_file.stem
        )
        artifact.absolute_path = str(dst_file)

        if result is not None:
            result.renamed += 1

        return artifact

    def delete_artifact(
        self, artifact: Artifact, dry_run=False, result: RunResult | None = None
    ) -> bool:
        """
        Delete a non-whitelisted file artifact, refusing anything outside the source directory
        """

        if not self.is_within_src_dir(artifact.absolute_path):
            logger.error(
                "refusing to delete artifact outside of source directory (%s): %s",
                self.src_dir,
                artifact.absolute_path,
            )

            if result is not None:
                result.skipped.append(
                    f"{artifact.absolute_path}: outside of the source directory"
                )

            return False

        logger.warning(
            f"file artifact is not a whitelisted file type; deleting: {artifact.name}"
        )

        if dry_run:
            logger.debug("dry run enabled; skipping actual delete operation")
        else:
            os.remove(artifact.absolute_path)

        if result is not None:
            result.deleted += 1

        return True

    def analyze_artifact(
        self, artifact: Artifact, prompt_behavior: str, dry_run: bool
    ) -> Metadata:
        """
        Analyze the given artifact and return a Metadata object with the relevant info
        """

        logger.debug(f"starting analysis of artifact: {artifact.name}")

        # use heuristics to attempt to determine metadata from directory name
        video_metadata = Metadata()
        video_metadata.metadata_found = False

        if video_metadata.do_heuristic_analysis(file_name=artifact.name):
            logger.info(
                f"metadata found for directory via heuristics - name: {video_metadata.name}, release_year: {video_metadata.release_year}",
            )
            video_metadata.metadata_found = True

        if prompt_behavior == "all" or (
            prompt_behavior == "default" and not video_metadata.metadata_found
        ):
            logger.info(
                "user requested all prompts OR empty or incomplete metadata found for directory via heuristics; prompting user for manual input"
            )
            video_metadata.prompt_user_for_metadata()

        return video_metadata

    def process_artifacts(
        self,
        artifacts: list,
        video_metadata: Metadata | None = None,
        prompt_behavior="default",
        dry_run=False,
        result: RunResult | None = None,
    ) -> RunResult:
        """
        Traverse the given set of artifacts, rename the video files accordingly, and delete everything else.

        Subdirectories are processed recursively.

        Nothing is ever overwritten: a rename whose destination is already taken, or which two
        artifacts want at once, is refused and reported instead. A failure on one artifact is
        recorded and the rest of the run continues.

        Returns a RunResult describing what happened.
        """

        if video_metadata is None:
            video_metadata = Metadata()

        if result is None:
            result = RunResult(dry_run=dry_run)

        logger.debug("starting artifact processing")

        # determine up front if there are destinations wanted by more than one file in this directory
        # if so, neither of them is renamed rather than the first one winning and leaving unexpected naming gaps for the user
        contested_destinations = self.find_duplicate_destinations(
            artifacts=artifacts, video_metadata=video_metadata
        )

        for artifact in artifacts:
            logger.info(
                f"processing artifact: [ FILE: {artifact.name} | PATH: {artifact.absolute_path} | FILE TYPE: {artifact.mime_type} ]"
            )

            # one artifact failing must not abort the run and leave the tree half renamed
            try:
                if artifact.mime_type == "directory":
                    video_metadata = self._process_directory_artifact(
                        artifact=artifact,
                        video_metadata=video_metadata,
                        prompt_behavior=prompt_behavior,
                        dry_run=dry_run,
                        result=result,
                    )
                else:
                    self._process_file_artifact(
                        artifact=artifact,
                        video_metadata=video_metadata,
                        contested_destinations=contested_destinations,
                        dry_run=dry_run,
                        result=result,
                    )
            except OSError as e:
                logger.error("failed to process artifact %s: %s", artifact.name, e)
                result.errors.append(f"{artifact.absolute_path}: {e}")

        return result

    def _process_directory_artifact(
        self,
        artifact: Artifact,
        video_metadata: Metadata,
        prompt_behavior: str,
        dry_run: bool,
        result: RunResult,
    ) -> Metadata:
        """
        Rename a media directory and process its contents, returning the metadata it was renamed by
        """

        logger.info(
            "subdirectory found; assuming media directory and processing accordingly"
        )

        # perform analysis for video metadata
        generated_video_metadata = self.analyze_artifact(
            artifact=artifact,
            prompt_behavior=prompt_behavior,
            dry_run=dry_run,
        )

        if not generated_video_metadata.metadata_found:
            logger.warning(
                "no metadata found for directory after exhausting all methods; skipping artifact processing"
            )
            result.skipped.append(
                f"{artifact.absolute_path}: no metadata could be determined"
            )

            return video_metadata

        logger.info(
            "analysis successful, metadata found; renaming artifact based on gathered metadata"
        )

        # don't descend into somewhere we must not touch
        if not self.is_within_src_dir(artifact.absolute_path):
            logger.error(
                "refusing to process artifact outside of source directory (%s): %s",
                self.src_dir,
                artifact.absolute_path,
            )
            result.skipped.append(
                f"{artifact.absolute_path}: outside of the source directory"
            )

            return video_metadata

        artifact = self.rename_artifact(
            artifact=artifact,
            video_metadata=generated_video_metadata,
            dry_run=dry_run,
            result=result,
        )

        # the rename may have been refused, in which case the contents are still processed in the
        # directory under its original name
        new_dir_artifacts = self.get_artifacts(tgt_dir=artifact.absolute_path)
        if new_dir_artifacts:
            self.process_artifacts(
                artifacts=new_dir_artifacts,
                video_metadata=generated_video_metadata,
                prompt_behavior=prompt_behavior,
                dry_run=dry_run,
                result=result,
            )

        return generated_video_metadata

    def _process_file_artifact(
        self,
        artifact: Artifact,
        video_metadata: Metadata,
        contested_destinations: set,
        dry_run: bool,
        result: RunResult,
    ) -> None:
        """
        Rename a whitelisted file artifact, or delete it if its file type isn't kept
        """

        if not video_metadata.metadata_found:
            raise ValueError(
                f"file artifact found ({artifact.name}) but no video metadata provided; unable to proceed"
            )

        logger.info(f"file artifact found, processing accordingly: {artifact.name}")

        # delete any files with file-types not whitelisted; rename whitelisted files accordingly
        if not self.is_whitelisted_artifact(artifact=artifact):
            self.delete_artifact(artifact=artifact, dry_run=dry_run, result=result)

            return

        logger.debug(
            "skipping delete operation; file artifact is a whitelisted file type: %s",
            artifact.mime_type,
        )

        # a sample is a few seconds of the movie under what would otherwise be the movie's exact
        # name; leaving it alone lets the real video take that name
        if self.get_artifact_qualifier(artifact).is_sample:
            logger.warning(
                "file artifact looks like a sample clip; leaving it as is: %s",
                artifact.name,
            )
            result.skipped.append(f"{artifact.absolute_path}: looks like a sample clip")

            return

        if self.check_artifact(artifact=artifact):
            logger.info(
                "file artifact already in a valid format, skipping rename operation"
            )

            return

        logger.info("file artifact is NOT in a valid format; renaming accordingly")

        dst_file = self.build_artifact_dst_path(
            artifact=artifact, video_metadata=video_metadata
        )

        if dst_file in contested_destinations:
            logger.error(
                "refusing to rename artifact: more than one file in this directory maps to %s",
                dst_file,
            )
            result.collisions.append(
                f"{dst_file}: claimed by more than one artifact, so {artifact.absolute_path} was left as is"
            )

            return

        self.rename_artifact(
            artifact=artifact,
            video_metadata=video_metadata,
            dry_run=dry_run,
            result=result,
        )
