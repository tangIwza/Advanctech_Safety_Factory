"""Register a checked checkpoint for the two original video files."""
import argparse
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile

from prepare import DIGESTS, ROOT, checked_recording


def install(directory, checkpoint, data_dir):
    from ultralytics import YOLO
    model = YOLO(str(checkpoint))
    if set(model.ckpt.get("proposal_heads", {})) != {"person", "glasses"}:
        raise ValueError("Expected the exported glasses checkpoint")
    files = [checked_recording(directory, name) for name in DIGESTS]
    for path in files:
        parent = data_dir / "clip_models" / str(path.stat().st_size)
        parent.mkdir(parents=True, exist_ok=True)
        target = parent / (DIGESTS[path.name] + ".glasses.pt")
        with NamedTemporaryFile(dir=parent, delete=False) as stream:
            temp = Path(stream.name)
        try:
            shutil.copyfile(checkpoint, temp)
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "backend/data")
    args = parser.parse_args()
    install(args.directory, args.checkpoint, args.data_dir)
