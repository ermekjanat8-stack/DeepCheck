"""Download the separately pinned general AI-image classifier."""
from pathlib import Path
import urllib.request,shutil,json,hashlib
ROOT=Path(__file__).parent
REPO='onnx-community/ai-image-detection-ONNX'
REV='e3cfe99f2841930a040a6281682c10c989965603'
SHA256='44cb205f596f2530686bf4895e3678f08f9483c926b6bdc0e02998d5b54978a2'
if __name__=='__main__':
    folder=ROOT/'model/ai-image'
    for name in ['config.json','preprocessor_config.json','README.md','onnx/model.onnx']:
        dest=folder/name;dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():continue
        print('Downloading',name,flush=True)
        partial=dest.with_suffix(dest.suffix+'.part')
        with urllib.request.urlopen(f'https://huggingface.co/{REPO}/resolve/{REV}/{name}',timeout=120) as source,partial.open('wb') as out:shutil.copyfileobj(source,out)
        partial.replace(dest)
    path=folder/'onnx/model.onnx'
    with path.open('rb') as source:digest=hashlib.file_digest(source,'sha256').hexdigest()
    if digest!=SHA256:raise RuntimeError('AI model checksum mismatch; remove the damaged model and run setup again.')
    (folder/'source.json').write_text(json.dumps(dict(repo=REPO,revision=REV,sha256=digest),indent=2))
    print('AI-image model installed',digest)
