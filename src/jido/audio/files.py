"""Write synthesized audio to a file (design 8 and 12.5).

A rerun writes the audio under the same `jido-` name and replaces the
earlier file, so the newest audio is the one kept. The bytes go to a
temporary file first, which then replaces the final file in one step:
two workers can write the same name at the same time, and the final
file is always one whole clip.
"""

import os
from pathlib import Path
from uuid import uuid4

# The ending of a temporary file. It is not .mp3, so a file left by a
# killed process is never taken for a clip.
TEMPORARY_SUFFIX = ".tmp"


def write_audio(directory: Path, name: str, audio: bytes) -> Path:
    """Write `audio` to directory / name and return that path.

    The bytes are written to a temporary file in the same directory,
    which then replaces an existing file of the same name in one
    step. When the write or the replacement fails, the temporary file
    is removed, an existing file keeps its bytes, and the exception
    propagates. The directory is not created: a missing one raises
    FileNotFoundError. The name is not checked.
    """
    path = directory / name
    # The unique part keeps parallel writers of one name apart.
    temporary_path = directory / f"{name}.{uuid4().hex}{TEMPORARY_SUFFIX}"
    try:
        temporary_path.write_bytes(audio)
        os.replace(temporary_path, path)
    except BaseException:
        # A missing file means that the write could not create it.
        temporary_path.unlink(missing_ok=True)
        raise
    return path
