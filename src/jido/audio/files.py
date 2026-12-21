"""Write synthesized audio to a file (design 8 and 12.5).

A rerun writes the audio under the same `jido-` name and replaces the
earlier file, so the newest audio is the one kept.
"""

from pathlib import Path


def write_audio(directory: Path, name: str, audio: bytes) -> Path:
    """Write `audio` to directory / name and return that path.

    An existing file of the same name is replaced. The directory is
    not created: a missing one raises the OSError that Python raises
    (FileNotFoundError), and no exception is caught. The name is not
    checked.
    """
    path = directory / name
    path.write_bytes(audio)
    return path
