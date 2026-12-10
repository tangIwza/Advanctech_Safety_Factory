"""Install the exact checkpoint evaluated against this source file."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from prepare import LOADED, ROOT, RECORDINGS, add_clip_argument
from backend.clip_models import recording_profile


def install(recording=LOADED):
    payload = (recording.data/'weights'/f'{recording.prefix}.pt').read_bytes()
    report = json.loads((recording.data/'verified/report.json').read_text())
    digest = hashlib.sha256(recording.clip.read_bytes()).hexdigest()
    if digest != report['source_sha256'] or hashlib.sha256(payload).hexdigest() != report['weights_sha256']:
        raise ValueError('Checkpoint or clip differs from the files in the evaluation')
    dest = ROOT/'backend/data/clip_models'/str(recording.clip.stat().st_size)/(digest+'.crossing.pt')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=dest.parent,delete=False) as stream:
        staging = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.replace(staging,dest)
        finally:
            staging.unlink(missing_ok=True)
    print(recording_profile(ROOT/'backend/data',recording.clip))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_clip_argument(parser)
    install(RECORDINGS[parser.parse_args().clip])
