import base64
import hashlib
import io
import json
import threading
import tempfile
from datetime import date
import re
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import FastAPI, UploadFile, HTTPException, Form
from fastapi.responses import FileResponse
from setup_model import REPO, REV
from character_scanner import lookup
from explain import explain_image
from setup_ai_model import REPO as AI_REPO, REV as AI_REV

ROOT = Path(__file__).parent
Image.MAX_IMAGE_PIXELS = 25_000_000
app = FastAPI(title='DeepCheck Local')
from fastapi.staticfiles import StaticFiles
app.mount('/demo', StaticFiles(directory=ROOT/'five-characters', html=True), name='demo')
lock = threading.Lock()
sessions = {}
# OpenCV's Windows file reader does not reliably handle Cyrillic paths.
_cascade_xml = Path(cv2.data.haarcascades, 'haarcascade_frontalface_default.xml').read_text(encoding='utf-8')
_cascade_storage = cv2.FileStorage(_cascade_xml, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
detector = cv2.CascadeClassifier()
detector.read(_cascade_storage.getFirstTopLevelNode())
_cascade_storage.release()
LIMIT = 100 * 1024 * 1024


@app.get('/api/face-database')
def face_database():
    from face_demo import engine
    service=engine()
    with service.lock:return dict(count=len(service.references))


@app.get('/api/face-reference/{identity}')
def face_reference(identity: str):
    if not re.fullmatch(r'[0-9a-f]{32}',identity):raise HTTPException(404,'Портрет не найден.')
    path=ROOT/'scanner-data'/(identity+'.png')
    if not path.is_file():raise HTTPException(404,'Портрет не найден.')
    return FileResponse(path,media_type='image/png')


@app.post('/api/face-database')
def add_face(file: UploadFile,name: str=Form(...),birth_date: str=Form(...),biography: str=Form(...)):
    from face_demo import engine
    try:
        name=name.strip();biography=biography.strip()
        if not 1<=len(name)<=120 or not 1<=len(biography)<=5000:
            raise HTTPException(422,'Укажите имя до 120 символов и биографию до 5000 символов.')
        try:date.fromisoformat(birth_date)
        except ValueError:raise HTTPException(422,'Укажите дату рождения в формате ГГГГ-ММ-ДД.')
        content=file.file.read(25*1024*1024+1)
        if len(content)>25*1024*1024:raise HTTPException(413,'Файл должен быть меньше 25 МБ.')
        with Image.open(io.BytesIO(content)) as image:
            return engine().enroll(image,name,birth_date,biography)
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as exc:
        raise HTTPException(422,'Не удалось прочитать или сохранить фотографию.') from exc
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    finally:file.file.close()


@app.post('/api/recognize')
@app.post('/api/demo/recognize')
def recognize_demo(file: UploadFile):
    from face_demo import engine
    try:
        content=file.file.read(25*1024*1024+1)
        if len(content)>25*1024*1024:
            raise HTTPException(413,'Файл должен быть меньше 25 МБ.')
        with Image.open(io.BytesIO(content)) as image:
            return engine().scan(image)
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as exc:
        raise HTTPException(422,'Не удалось прочитать изображение.') from exc
    finally:
        file.file.close()


def file_character(path):
    from face_demo import engine
    with Image.open(path) as image:
        result=engine().scan(image)
    if result['character']:
        return {**result['character'],'match_method':'sface_face_features',
                'similarity':result['similarity'],
                'match_note':'Совпадение по признакам лица. Сходство: '+str(result['similarity'])+'. Данные карточки заданы в каталоге.'}
    return None


def photo_description(path, character):
    if character and character.get('visual_description'):
        return character['visual_description']
    with path.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    catalog_path = ROOT / 'training/photo_descriptions.json'
    if not catalog_path.exists():
        return None
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    record = catalog.get(digest)
    return record['description'] if record else None


def get_session(model='base'):
    if model not in {'base', 'demo', 'ai'}:
        raise HTTPException(422, 'Неизвестная модель.')
    if model not in sessions:
        path = ROOT / ('model/ai-image/onnx/model.onnx' if model=='ai' else 'training/model-demo.onnx' if model == 'demo' else 'model/onnx/model.onnx')
        if not path.exists():
            raise HTTPException(503, 'Модель отсутствует. Запустите '+('setup_ai_model.py.' if model=='ai' else 'setup_model.py.'))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        sessions[model] = ort.InferenceSession(str(path), opts, providers=['CPUExecutionProvider'])
    return sessions[model]


def predict_image(image, model='base'):
    resized = image.convert('RGB').resize((224, 224), Image.Resampling.BILINEAR)
    x = (np.asarray(resized, dtype=np.float32) / 255.0 - 0.5) / 0.5
    sess = get_session(model)
    logits = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0]
    probs = np.exp(logits - logits.max())
    return float(probs[1] / probs.sum())


def inspect_frame(image, timestamp=None, model='base', explain=False):
    image = image.convert('RGB')
    w, h = image.size
    # Exact preprocessing from the pinned model's preprocessor_config.json.
    score = predict_image(image, model)
    preview = image.copy()
    preview.thumbnail((960, 720))
    rgb = np.asarray(preview).copy()
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    faces = detector.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
    for fx, fy, fw, fh in faces:
        cv2.rectangle(rgb, (fx, fy), (fx + fw, fy + fh), (79, 220, 180), 2)
    output = io.BytesIO()
    Image.fromarray(rgb).save(output, 'JPEG', quality=80)
    warnings = []
    if min(w, h) < 224:
        warnings.append('Низкое разрешение: оценка особенно ненадёжна.')
    if len(faces) == 0 and model!='ai':
        warnings.append('Лица не обнаружены. Детектор может пропустить лицо; модель обучена на изображениях лиц.')
    informative=float(gray.std())>2
    usable = (informative if model=='ai' else len(faces)>0) and min(w, h) >= 224
    if model=='ai' and not informative:warnings.append('Слишком однотонное изображение: недостаточно содержимого для общей оценки.')
    explanation = explain_image(image, lambda im: predict_image(im,model), score, class_name='ИИ-генерация' if model=='ai' else 'Deepfake') if explain and usable else None
    if explain and not usable:
        warnings.append('Объяснение по участкам пропущено: изображение не подходит для общего вывода.')
    return dict(score=round(score, 5), faces=len(faces), width=w, height=h,
                explanation=explanation,
                time=timestamp, usable=usable, warnings=warnings,
                preview='data:image/jpeg;base64,' + base64.b64encode(output.getvalue()).decode())


@app.get('/')
def index():
    return FileResponse(ROOT / 'index.html', headers={'Cache-Control': 'no-store'})


@app.get('/main-scanner.js')
def scanner_script():
    return FileResponse(ROOT/'main-scanner.js',media_type='text/javascript',headers={'Cache-Control':'no-store'})


@app.get('/database-form.js')
def database_script():
    return FileResponse(ROOT/'database-form.js',media_type='text/javascript',headers={'Cache-Control':'no-store'})


@app.get('/api/status')
def status():
    return dict(project_id=hashlib.sha256(str(ROOT.resolve()).encode('utf-8')).hexdigest()[:16], ready=(ROOT / 'model/onnx/model.onnx').exists(), ai_ready=(ROOT/'model/ai-image/onnx/model.onnx').exists(), demo_ready=(ROOT / 'training/model-demo.onnx').exists(), model=REPO, revision=REV)


@app.post('/api/analyze')
def analyze(file: UploadFile, model: str = Form('base')):
    if not lock.acquire(blocking=False):
        raise HTTPException(409, 'Анализ уже выполняется. Дождитесь завершения.')
    try:
        if model not in {'base', 'demo', 'ai'}:
            raise HTTPException(422, 'Неизвестная модель.')
        ext = Path(file.filename or '').suffix.lower()
        if ext not in {'.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov', '.avi', '.mkv', '.webm'}:
            raise HTTPException(415, 'Выберите JPG, PNG, WEBP, MP4, MOV, AVI, MKV или WEBM.')
        with tempfile.TemporaryDirectory(prefix='deepcheck-') as tmp:
            path = Path(tmp) / ('input' + ext)
            size = 0
            with path.open('wb') as out:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > LIMIT:
                        raise HTTPException(413, 'Файл больше 100 МБ.')
                    out.write(chunk)
            rows = []
            video = ext in {'.mp4', '.mov', '.avi', '.mkv', '.webm'}
            character = None if video else file_character(path)
            description = None if video else photo_description(path, character)
            if not video:
                with Image.open(path) as im:
                    rows.append(inspect_frame(ImageOps.exif_transpose(im), model=model, explain=True))
            else:
                cap = cv2.VideoCapture(str(path))
                try:
                    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    if not cap.isOpened() or count < 1 or not np.isfinite(fps) or fps <= 0:
                        raise HTTPException(422, 'Не удалось прочитать видео или частоту кадров.')
                    for idx in np.unique(np.linspace(0, count - 1, min(count, 12)).astype(int)):
                        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
                        ok, frame = cap.read()
                        if ok:
                            rows.append(inspect_frame(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), round(int(idx) / fps, 2), model=model))
                finally:
                    cap.release()
            if not rows:
                raise HTTPException(422, 'Нет доступных кадров.')
            if description is None and not video:
                frame = rows[0]
                description = (f"Изображение {frame['width']} × {frame['height']} пикселей. "
                               f"Обнаружено лиц: {frame['faces']}. "
                               'Проверка выполнена по содержимому изображения, независимо от каталога.')
            valid = [r['score'] for r in rows if r['usable']]
            average = float(np.mean(valid)) if valid else None
            verdict = 'Недостаточно данных'
            if average is not None:
                if average >= .8:
                    verdict = 'Есть признаки подделки'
                elif average <= .2:
                    verdict = 'Признаки подделки не обнаружены'
            if any(r.get('explanation') and r['explanation']['unstable'] for r in rows):
                verdict = 'Недостаточно данных'
            if model=='ai':
                verdict={'Есть признаки подделки':'Есть признаки ИИ-генерации','Признаки подделки не обнаружены':'Выраженные признаки ИИ-генерации не обнаружены'}.get(verdict,verdict)
            explanation_notes = [
                f'Итог получен по {len(valid)} пригодным кадрам из {len(rows)}. Пороги индекса: до 20 — низкий сигнал, от 80 — высокий; между ними — неопределённость.',
                'Совпадение с учебным персонажем, имя и биография не используются для оценки дипфейка.',
                'Происхождение файла, конкретный генератор, звук и синхронизация губ не проверены.'
            ]
            if video:
                explanation_notes.append('Видео проверено по выборке до 12 кадров без анализа движения. Карта влияния для видео не вычисляется; краткая подмена между кадрами может быть пропущена.')
            if model=='ai':
                explanation_notes.append('Отдельный классификатор CIFAKE оценивает ИИ-генерацию всего изображения; лицо не обязательно. Факт подмены лица, конкретный генератор и подлинность фото он не устанавливает. На новых генераторах возможны ошибки.')
            return dict(filename=file.filename, video=video, verdict=verdict, score=average,
                        analysis_kind='ai_generation' if model=='ai' else 'synthetic_face_signal',
                        deepfake_assessment='Подмена лица не установлена: модель не различает генерацию и монтаж.',
                        character=character,
                        visual_description=description,
                        explanation_notes=explanation_notes,
                        frames=rows, analyzed=len(rows), usable=len(valid), model=AI_REPO if model=='ai' else REPO if model=='base' else 'DeepCheck-demo-100', revision=AI_REV if model=='ai' else REV,
                        training_note='Последний слой обучен на 70 фото, выбран на 10, протестирован на 20. Пересечение с предобучением неизвестно; не независимый тест.' if model=='demo' else None,
                        note='Оценка модели — не вероятность подлинности. Пороги 20% и 80% экспериментальные. Видео проверяется только по выборке кадров, без звука и анализа движения. Рамки показывают лица, а не зоны подделки.')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, 'Файл повреждён, слишком велик или не поддерживается.') from exc
    finally:
        file.file.close()
        lock.release()
