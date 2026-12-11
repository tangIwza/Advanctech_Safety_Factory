"""Opt-in detector checkpoints for individual recordings."""
from functools import lru_cache
import hashlib
from pathlib import Path


@lru_cache(maxsize=64)
def _sha256(path, size, modified_ns):
    # Size and modification time invalidate the cached digest when a file changes.
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def recording_profile(data_dir, recording):
    path = Path(recording)
    parent = data_dir / "clip_models"
    if not parent.is_dir():
        return None
    stat = path.stat()
    by_size = parent / str(stat.st_size)
    if by_size.is_dir():
        digest = _sha256(path, stat.st_size, stat.st_mtime_ns)
        for suffix in (".glasses.pt", ".firetrace.pt", ".vest.pt", ".crossing.pt", ".pt"):
            weights = by_size / (digest + suffix)
            if suffix == ".firetrace.pt" and not weights.with_suffix(".npz").is_file():
                continue
            if weights.is_file():
                return weights.relative_to(parent).as_posix()
    return None
