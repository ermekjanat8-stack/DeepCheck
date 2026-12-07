"""Installation and local runtime checks for the macOS handoff."""
from pathlib import Path
import argparse, hashlib, importlib.metadata, json, platform, sys

ROOT=Path(__file__).resolve().parent
MARKER=ROOT/'.mac-setup.json'

def preflight():
    if platform.system()!='Darwin':raise RuntimeError('Нужна macOS; это отдельная сборка для MacBook.')
    if sys.version_info[:2]!=(3,12):raise RuntimeError('Установите Python 3.12 для macOS.')
    if int(platform.mac_ver()[0].split('.')[0])<13:raise RuntimeError('Нужна macOS 13 или новее.')
    if platform.machine() not in ('arm64','x86_64'):raise RuntimeError('Нужен Python для Apple Silicon или Intel x64.')
    print('macOS и Python подходят. Архитектура: '+platform.machine(),flush=True)

def lockfile():
    return ROOT/('requirements-macos-'+platform.machine()+'.lock')

def lock_digest():
    return hashlib.sha256(lockfile().read_bytes()).hexdigest()

def check_models(full=True):
    models=json.loads((ROOT/'MODEL-MANIFEST.json').read_text(encoding='utf-8'))
    for model in models:
        path=ROOT/model['path']
        if not path.is_file() or path.stat().st_size!=model['bytes']:
            raise RuntimeError('Модель отсутствует или скопирована не полностью: '+model['path'])
        if full:
            with path.open('rb') as source:digest=hashlib.file_digest(source,'sha256').hexdigest()
            if digest!=model['sha256']:raise RuntimeError('Повреждён файл модели: '+model['path'])
    print('Проверены файлы моделей: '+str(len(models)),flush=True)

def versions():
    packages=['fastapi','uvicorn','python-multipart','pillow','numpy','onnxruntime','opencv-python-headless']
    return {package:importlib.metadata.version(package) for package in packages}

def record():
    preflight()
    data=dict(root=str(ROOT),python=list(sys.version_info[:2]),architecture=platform.machine(),lock_sha256=lock_digest(),packages=versions())
    temporary=MARKER.with_suffix('.tmp')
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    temporary.replace(MARKER)
    print('Установка сохранена.',flush=True)

def verify():
    preflight()
    data=json.loads(MARKER.read_text(encoding='utf-8'))
    if data['root']!=str(ROOT):raise RuntimeError('Проект перенесён. Повторите INSTALL_MAC.command в новой папке.')
    if data['architecture']!=platform.machine() or data['python']!=list(sys.version_info[:2]):
        raise RuntimeError('Сменился Python или архитектура. Повторите установку.')
    if data['lock_sha256']!=lock_digest() or data['packages']!=versions():
        raise RuntimeError('Изменились зависимости. Повторите установку.')
    check_models(full=False)
    import cv2, onnxruntime
    if not hasattr(cv2,'FaceRecognizerSF'):raise RuntimeError('Неверная сборка OpenCV.')

def smoke():
    from PIL import Image
    from app import predict_image
    from face_demo import engine
    image_path=ROOT/'five-characters/timur/side.png'
    with Image.open(image_path) as image:
        result=engine().scan(image)
        if not result['character'] or result['character']['id']!='DEMO-005':
            raise RuntimeError('Проверочный портрет не найден. Проверьте модели и зависимости.')
        print('Поиск по другому ракурсу работает.',flush=True)
        for name in ['base','demo','ai']:
            score=predict_image(image,name)
            if not 0<=score<=1:raise RuntimeError('Некорректный ответ модели '+name)
            print(f'Модель {name}: вычисления работают, индекс {score:.4f}.',flush=True)
    print('Это проверка запуска моделей, а не гарантия точности детекции.',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['preflight','models','smoke','record','verify']);args=parser.parse_args()
    try:
        {'preflight':preflight,'models':check_models,'smoke':smoke,'record':record,'verify':verify}[args.action]()
    except Exception as error:
        print('Ошибка: '+str(error),file=sys.stderr)
        raise SystemExit(1)
