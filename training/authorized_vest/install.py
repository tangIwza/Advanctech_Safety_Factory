"""Install the audited checkpoint for matching copies of the original video."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from prepare import CLIP, DATA, ROOT
from backend.clip_models import recording_profile

if __name__ == '__main__':
    weights = DATA/'weights/vest.pt'
    report = json.loads((DATA/'verified/report.json').read_text())
    if report['summary']['all']['correct_frames'] != 124:
        raise ValueError('Review the full recording audit before installation')
    digest = hashlib.sha256(CLIP.read_bytes()).hexdigest()
    if digest != report['source_sha256'] or hashlib.sha256(weights.read_bytes()).hexdigest() != report['weights_sha256']:
        raise ValueError('Video or weights differ from the files that passed the audit')
    target = ROOT/'backend/data/clip_models'/str(CLIP.stat().st_size)/(digest+'.vest.pt')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        staging = Path(stream.name)
    try:
        shutil.copyfile(weights, staging)
        os.replace(staging, target)
    finally:
        staging.unlink(missing_ok=True)
    print(recording_profile(ROOT/'backend/data', CLIP))
