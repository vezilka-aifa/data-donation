"""Best-effort audio-duration probing for AudioSubmission.

`AudioSubmission.audio_duration` (seconds) feeds the /profile details overlay
and the admin "total hours donated" dashboard metric. It is computed
server-side at submit time (AudioSubmissionSerializer.create) and backfilled
for legacy rows (migration 0024).

Design notes:
- **Never raises.** A duration is a nice-to-have stat; a probe failure must
  never block a donation or wedge a data migration. Every path returns an int
  or None.
- **WAV is the hot path.** The browser recorder forces `audio/wav`
  (vezilka-fe RecorderEngine), so virtually every stored file is WAV, read
  here with the **stdlib `wave` module - zero dependencies**.
- **Other containers** (mp3 / m4a / mp4 / ogg / opus / flac) that users may
  *manually* upload are read via `mutagen` **iff it is installed**. It is an
  optional soft dependency: absent it, non-WAV files simply return None
  (unchanged from before this feature). webm needs ffmpeg and is not handled -
  the recorder no longer emits it.
"""

import logging
import wave
from pathlib import Path

logger = logging.getLogger(__name__)


def compute_audio_duration_seconds(path) -> int | None:
    """Return whole-second duration of the audio file at `path`, or None.

    `path` is a filesystem path (str / os.PathLike), e.g.
    `submission.audio_file.path`. Returns None for a missing/empty path, an
    unreadable or unrecognised file, or a zero-length clip.
    """
    if not path:
        return None
    try:
        suffix = Path(path).suffix.lower()
    except (TypeError, ValueError):
        return None

    if suffix == ".wav":
        seconds = _duration_via_wave(path)
        if seconds is not None:
            return seconds
        # A mislabeled / non-PCM ".wav" can still be parsed by mutagen - fall
        # through rather than giving up.

    return _duration_via_mutagen(path)


def _duration_via_wave(path) -> int | None:
    """PCM-WAV duration via the stdlib. Reads the header only (O(1))."""
    try:
        with wave.open(str(path), "rb") as wav:
            frame_count = wav.getnframes()
            frame_rate = wav.getframerate()
    except (wave.Error, EOFError, OSError, ValueError):
        return None
    if not frame_rate or frame_rate <= 0:
        return None
    return round(frame_count / frame_rate)


def _duration_via_mutagen(path) -> int | None:
    """Duration for non-WAV containers via the optional `mutagen` dep."""
    try:
        from mutagen import File as MutagenFile
    except ImportError:
        return None
    try:
        audio = MutagenFile(str(path))
        info = getattr(audio, "info", None)
        length = getattr(info, "length", None)
    except Exception:
        # mutagen raises a zoo of format-specific errors; none should escape.
        logger.warning(
            "mutagen failed to probe audio duration for %s", path, exc_info=True
        )
        return None
    if not length or length <= 0:
        return None
    return round(length)
