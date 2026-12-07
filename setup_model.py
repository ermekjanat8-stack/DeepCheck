from pathlib import Path
import hashlib
import shutil
import urllib.request

ROOT = Path(__file__).parent
REPO = 'onnx-community/Deep-Fake-Detector-v2-Model-ONNX'
REV = '4ea3d66dfb1bedca29727c6a0c6fa061d5f3f9c9'
SHA256 = '2e0662a81744aca769e240fd1daa3f44225c50d0565fd8fb8f702d1f26609c91'

if __name__ == '__main__':
    for name in ['config.json', 'preprocessor_config.json', 'README.md', 'onnx/model.onnx']:
        dest = ROOT / 'model' / name
        if dest.exists():
            if name != 'onnx/model.onnx' or hashlib.sha256(dest.read_bytes()).hexdigest() == SHA256:
                continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        partial = dest.with_suffix(dest.suffix + '.part')
        print('Downloading', name, flush=True)
        with urllib.request.urlopen(f'https://huggingface.co/{REPO}/resolve/{REV}/{name}', timeout=120) as source, partial.open('wb') as out:
            shutil.copyfileobj(source, out)
        if name == 'onnx/model.onnx' and hashlib.sha256(partial.read_bytes()).hexdigest() != SHA256:
            raise RuntimeError('Model checksum mismatch. Run setup again.')
        partial.replace(dest)
    print('Model downloaded. Analysis now works offline.')
