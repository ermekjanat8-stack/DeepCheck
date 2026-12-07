"""Whole-image duplicate search for synthetic artwork. No face embeddings."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).parent

def signature(image):
    gray = ImageOps.exif_transpose(image).convert('L')
    small = np.asarray(gray.resize((32,32), Image.Resampling.LANCZOS),dtype=np.float32)
    freq = cv2.dct(small)[:8,:8].ravel()[1:]
    ph = freq > np.median(freq)
    grid = np.asarray(gray.resize((9,8), Image.Resampling.LANCZOS),dtype=np.int16)
    dh = (grid[:,1:] > grid[:,:-1]).ravel()
    return ph, dh

@lru_cache(maxsize=1)
def catalog():
    profiles=json.loads((ROOT/'training/synthetic_characters.json').read_text(encoding='utf-8'))
    extra=ROOT/'five-characters/catalog.json'
    if extra.exists():
        profiles.update(json.loads(extra.read_text(encoding='utf-8')))
    rows=[]
    for digest, profile in profiles.items():
        with Image.open(ROOT/'training'/profile['source_path']) as image:
            ph,dh=signature(image)
        rows.append((digest,profile,ph,dh))
    return rows

def lookup(path):
    with path.open('rb') as source:
        digest=hashlib.file_digest(source,'sha256').hexdigest()
    rows=catalog()
    for sha,profile,_,_ in rows:
        if digest==sha:
            return {**profile,'match_method':'sha256_exact_file','match_note':'Точное совпадение файла с синтетическим портретом из каталога.'}
    with Image.open(path) as image:
        if min(image.size)<96:
            return None
        ph,dh=signature(image)
    scores=sorted([(int(np.count_nonzero(ph!=p))+int(np.count_nonzero(dh!=d)),i,
                    int(np.count_nonzero(ph!=p)),int(np.count_nonzero(dh!=d)))
                   for i,(_,_,p,d) in enumerate(rows)])
    total,i,pdist,ddist=scores[0]
    next_other=next((s[0] for s in scores[1:] if rows[s[1]][1]['id']!=rows[i][1]['id']),999)
    if pdist>6 or ddist>6 or total>9 or next_other-total<12:
        return None
    return {**rows[i][1],'match_method':'whole_image_perceptual_hash',
            'match_note':'Похожая копия синтетического портрета: совпадение изображения, не лица. Проверьте карточку; возможны ошибки.',
            'hash_distance':total}
