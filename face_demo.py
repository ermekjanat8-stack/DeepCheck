"""Appearance matching against the five generated demonstration characters."""
import base64, io, json, threading, uuid, os
from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT=Path(__file__).parent
THRESHOLD=0.45
MARGIN=0.08

class FaceDemo:
    def __init__(self,storage=None):
        self.storage=Path(storage) if storage is not None else ROOT/'scanner-data'
        folder=ROOT/'model/faces'
        buf=lambda name:np.frombuffer((folder/name).read_bytes(),dtype=np.uint8)
        self.detector=cv2.FaceDetectorYN.create('onnx',buf('face_detection_yunet_2023mar.onnx'),np.empty(0,np.uint8),(320,320),0.9,0.3,5000)
        self.recognizer=cv2.FaceRecognizerSF.create('onnx',buf('face_recognition_sface_2021dec.onnx'),np.empty(0,np.uint8))
        self.lock=threading.Lock()
        self.references=[]
        for card in json.loads((ROOT/'five-characters/cards.json').read_text(encoding='utf-8')):
            reference=next(i['path'] for i in card['images'] if i['pose']=='front')
            with Image.open(ROOT/'five-characters'/reference) as im:frame=self.frame(im)
            faces=self.faces(frame)
            if len(faces)!=1:raise ValueError('Reference must contain exactly one face: '+reference)
            feature=self.feature(frame,faces[0])
            self.references.append((card,reference,feature))
        registry=self.storage/'profiles.json'
        if registry.exists():
            for card in json.loads(registry.read_text(encoding='utf-8')):
                with Image.open(self.storage/(card['id']+'.png')) as image:frame=self.frame(image)
                faces=self.faces(frame)
                if len(faces)!=1:raise ValueError('Saved reference has no single face: '+card['id'])
                self.references.append((card,'/api/face-reference/'+card['id'],self.feature(frame,faces[0])))

    def enroll(self,image,name,birth_date,biography):
        with self.lock:
            normalized=ImageOps.exif_transpose(image).convert('RGB')
            normalized.thumbnail((1600,1600))
            frame=self.frame(normalized);faces=self.faces(frame)
            if len(faces)!=1:raise ValueError('На фотографии должно быть одно хорошо видимое лицо.')
            feature=self.feature(frame,faces[0])
            scores=[float(self.recognizer.match(feature,ref,cv2.FaceRecognizerSF_FR_COSINE)) for _,_,ref in self.references]
            if max(scores)>=THRESHOLD:
                known=self.references[int(np.argmax(scores))][0]
                raise ValueError('Похожее лицо уже есть в базе: '+known['name']+'. Выберите фотографию нового персонажа.')
            identity=uuid.uuid4().hex
            card=dict(id=identity,name=name,birth_date=birth_date,biography=biography,fictional=True,synthetic=True,disclaimer='Данные персонажа внесены пользователем.')
            self.storage.mkdir(parents=True,exist_ok=True)
            path=self.storage/(identity+'.png')
            registry=self.storage/'profiles.json'
            existing=json.loads(registry.read_text(encoding='utf-8')) if registry.exists() else []
            temporary=self.storage/(identity+'.json.tmp')
            try:
                normalized.save(path,'PNG')
                temporary.write_text(json.dumps(existing+[card],ensure_ascii=False,indent=2),encoding='utf-8')
                os.replace(temporary,registry)
            except Exception:
                path.unlink(missing_ok=True);temporary.unlink(missing_ok=True)
                raise
            self.references.append((card,'/api/face-reference/'+identity,feature))
            return dict(character=card,count=len(self.references),message='Персонаж добавлен в базу.')

    def frame(self,image):
        image=ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((960,960))
        return cv2.cvtColor(np.asarray(image),cv2.COLOR_RGB2BGR)

    def faces(self,frame):
        self.detector.setInputSize((frame.shape[1],frame.shape[0]))
        _,faces=self.detector.detect(frame)
        return faces if faces is not None else []

    def feature(self,frame,face):
        return self.recognizer.feature(self.recognizer.alignCrop(frame,face)).copy()

    def scan(self,image):
        with self.lock:
            frame=self.frame(image);faces=self.faces(frame)
            result=dict(face_count=len(faces),character=None,similarity=None,threshold=THRESHOLD,margin_required=MARGIN,method='YuNet + SFace · сравнение признаков лица',reference_pose='front')
            for f in faces:
                x,y,w,h=np.round(f[:4]).astype(int)
                cv2.rectangle(frame,(x,y),(x+w,y+h),(180,220,79),2)
            # Extract features from the unmarked image.
            if len(faces)==1:
                feature=self.feature(self.frame(image),faces[0])
                scores=sorted([(float(self.recognizer.match(feature,ref,cv2.FaceRecognizerSF_FR_COSINE)),n) for n,(_,_,ref) in enumerate(self.references)],reverse=True)
                score,n=scores[0];gap=score-scores[1][0]
                result.update(similarity=round(score,4),margin=round(gap,4))
                if score>=THRESHOLD and gap>=MARGIN:
                    card,reference,_=self.references[n]
                    result.update(character=card,reference_image=reference if reference.startswith('/') else '/demo/'+reference,state='matched',message='Найден персонаж по признакам лица.')
                else:result.update(state='unknown',message='Надёжного совпадения с базой нет.')
            else:
                result.update(state='no_face' if len(faces)==0 else 'multiple_faces',message='Лицо не обнаружено. Выберите чёткий портрет.' if len(faces)==0 else 'В кадре несколько лиц. Оставьте одно лицо.')
            ok,data=cv2.imencode('.jpg',frame)
            if ok:result['preview']='data:image/jpeg;base64,'+base64.b64encode(data).decode()
            return result

_engine=None
_engine_lock=threading.Lock()
def engine():
    global _engine
    with _engine_lock:
        if _engine is None:_engine=FaceDemo()
        return _engine
