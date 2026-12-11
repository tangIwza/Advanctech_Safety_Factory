"""Export reviewed boxes on the decoded frames of the two workshop recordings."""
import argparse
import csv
import hashlib
from pathlib import Path

import cv2
import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "test_videos/glasses_recordings"
DIGESTS = {
    "IMG_1176.mov": "58520ac201855936f639a53276fcd1e210e01d25a32a2276ed30589dd442dd8a",
    "IMG_1178.mov": "3f58015c030810dd20739ea0398873a6ea568b0bac5948c71388d2f694b97a39",
}


def checked_recording(directory, name):
    path = directory / name
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGESTS[name]:
            raise ValueError(f"{name} does not match the labelled recording")
    return path


def prepare(directory):
    schema = yaml.safe_load((ROOT / "data.yaml").read_text())
    class_ids = {name: idx for idx, name in schema["names"].items()}
    with Path(__file__).with_name("labels.csv").open(newline="") as stream:
        labels = list(csv.DictReader(stream))
    for name in DIGESTS:
        frames = {}
        for row in labels:
            if row["clip"] == name:
                frames.setdefault(int(row["frame"]), []).append(row)
        capture = cv2.VideoCapture(str(checked_recording(directory, name)))
        try:
            for index in range(max(frames) + 1):
                if not capture.grab():
                    raise ValueError(f"Missing frame {index} in {name}")
                if index not in frames:
                    continue
                ok, frame = capture.retrieve()
                if not ok:
                    raise ValueError(f"Cannot decode frame {index} in {name}")
                image = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_AREA)
                rows = frames[index]
                split = rows[0]["split"]
                stem = f"{Path(name).stem.removeprefix('IMG_')}_{index:03}"
                # Keep the original monitor pixels for the small eye-region classifier.
                if split in ("train", "proposal"):
                    patches = DATA / "proposals"
                    patches.mkdir(parents=True, exist_ok=True)
                    if not cv2.imwrite(str(patches / f"{stem}.png"), image):
                        raise OSError(f"Could not save {stem}.png")
                images = DATA / "images" / split
                targets = DATA / "labels" / split
                for folder in (images, targets):
                    folder.mkdir(parents=True, exist_ok=True)
                if not cv2.imwrite(str(images / f"{stem}.jpg"), image, [cv2.IMWRITE_JPEG_QUALITY, 96]):
                    raise OSError(f"Could not save {stem}.jpg")
                with (targets / f"{stem}.txt").open("w") as output:
                    for row in rows:
                        x, y, right, bottom = (int(row[k]) for k in ("x1", "y1", "x2", "y2"))
                        output.write(f"{class_ids[row['class']]} {(x+right)/2560:.6f} {(y+bottom)/1440:.6f} "
                                     f"{(right-x)/1280:.6f} {(bottom-y)/720:.6f}\n")
        finally:
            capture.release()
    schema.update(path=str(DATA), test="images/test")
    (DATA / "data.yaml").write_text(yaml.safe_dump(schema))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing both original MOV files")
    prepare(parser.parse_args().directory)
