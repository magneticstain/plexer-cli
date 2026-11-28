#!/usr/bin/env bash

set -euo pipefail
IFS=$'\n\t'

BASE_DIR="/tmp/plexer-e2e"
SRC_MEDIA_DIR="$BASE_DIR/plexer-cli-test"
DST_MEDIA_DIR="$BASE_DIR/plexer-cli-test-dst"

rm -rf $BASE_DIR && \
    mkdir -p $SRC_MEDIA_DIR $DST_MEDIA_DIR

# create media dirs
mkdir $SRC_MEDIA_DIR/'Blade Runner (1982) {edition-Final Cut}' \
    $SRC_MEDIA_DIR/'Blade Runner 2049 (2017)' \
    $SRC_MEDIA_DIR/'Once Upon A Time In China And America (1997) [BluRay] [1080p] [YTS.AM]' \
    $SRC_MEDIA_DIR/The.Black.Phone.2021.1080p.WEBRip.x265-RARBG

# media dirs covering the name qualifiers and collisions from #177
mkdir $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP \
    $SRC_MEDIA_DIR/Seven.Samurai.1954.1080p.BluRay \
    $SRC_MEDIA_DIR/Heat.1995.720p \
    $SRC_MEDIA_DIR/Heat.1995.1080p

# generate test media files
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/'Blade Runner (1982) {edition-Final Cut}'/Blade.Runner.1982.Final.Cut.1080p.BluRay.x264.DTS-WiKi.mkv
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/'Blade Runner 2049 (2017)'/Blade.Runner.2049.1080p.BluRay.x264.BONE.mkv
cp tests/bootstrap/blank.mp4 $SRC_MEDIA_DIR/'Once Upon A Time In China And America (1997) [BluRay] [1080p] [YTS.AM]'/'Once Upon A Time In China And America (1997) [BluRay] [1080p] [YTS.AM].mp4'
cp tests/bootstrap/blank.mp4 $SRC_MEDIA_DIR/The.Black.Phone.2021.1080p.WEBRip.x265-RARBG/The.Black.Phone.2021.1080p.WEBRip.x265-RARBG.mkv

# qualifiers: a sample clip, language-tagged subtitles, and a trailer all beside the real video
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP/the.matrix.1999.1080p.mkv
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP/the.matrix.1999.sample.mkv
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP/the.matrix.1999-trailer.mkv
printf '1\n00:00:01,000 --> 00:00:02,000\nEnglish\n' > $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP/the.matrix.1999.en.srt
printf '1\n00:00:01,000 --> 00:00:02,000\nForced\n' > $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP/the.matrix.1999.en.forced.srt
printf '1\n00:00:01,000 --> 00:00:02,000\nEspanol\n' > $SRC_MEDIA_DIR/The.Matrix.1999.1080p.BluRay.x264-GROUP/the.matrix.1999.es.srt

# qualifiers: a multi-part rip, plus two subtitles with nothing to tell them apart (a collision
# that qualifiers cannot resolve, so both are left as is and reported)
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/Seven.Samurai.1954.1080p.BluRay/CD1.avi
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/Seven.Samurai.1954.1080p.BluRay/CD2.avi
printf '1\n00:00:01,000 --> 00:00:02,000\nFirst\n' > $SRC_MEDIA_DIR/Seven.Samurai.1954.1080p.BluRay/seven.samurai.srt
printf '1\n00:00:01,000 --> 00:00:02,000\nSecond\n' > $SRC_MEDIA_DIR/Seven.Samurai.1954.1080p.BluRay/subs.srt

# collision: two copies of one movie map to the same directory name
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/Heat.1995.720p/heat.1995.720p.mkv
cp tests/bootstrap/blank.mkv $SRC_MEDIA_DIR/Heat.1995.1080p/heat.1995.1080p.mkv
