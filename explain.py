"""Perturbation-based model diagnostics; not a forensic authenticity proof."""
import base64
import io
import cv2
import numpy as np
from PIL import Image, ImageDraw

def band(score):
    return 'low' if score <= .2 else 'high' if score >= .8 else 'uncertain'

def explain_image(image, predict, original, class_name='Deepfake'):
    image=image.convert('RGB')
    sample=image.resize((224,224),Image.Resampling.BILINEAR)
    gray=cv2.cvtColor(np.asarray(sample),cv2.COLOR_RGB2GRAY)
    sharpness=float(cv2.Laplacian(gray,cv2.CV_64F).var())
    buffer=io.BytesIO()
    image.save(buffer,'JPEG',quality=75)
    with Image.open(io.BytesIO(buffer.getvalue())) as jpeg:
        jpeg_score=predict(jpeg)
    small=image.resize((160,160),Image.Resampling.BILINEAR)
    resize_score=predict(small)
    variants=[{'name':'Исходное изображение','score':original},
              {'name':'Повторное JPEG-сжатие, качество 75','score':jpeg_score},
              {'name':'Уменьшение до 160 × 160','score':resize_score}]
    unstable=any(band(v['score'])!=band(original) for v in variants[1:])
    regions=[]
    labels=['верхняя левая','верхняя центральная','верхняя правая',
            'средняя левая','центральная','средняя правая',
            'нижняя левая','нижняя центральная','нижняя правая']
    for row in range(3):
        for col in range(3):
            box=(col*224//3,row*224//3,(col+1)*224//3,(row+1)*224//3)
            occluded=sample.copy()
            ImageDraw.Draw(occluded).rectangle((box[0],box[1],box[2]-1,box[3]-1),fill=(128,128,128))
            score=predict(occluded)
            regions.append(dict(region=labels[row*3+col],box=list(box),score=score,delta=original-score))
    canvas=sample.resize((672,672),Image.Resampling.BILINEAR).convert('RGBA')
    overlay=Image.new('RGBA',canvas.size)
    draw=ImageDraw.Draw(overlay)
    for i,r in enumerate(regions):
        x0,y0,x1,y1=[v*3 for v in r['box']]
        # Fixed scale, so tiny changes do not become saturated highlights.
        strength=int(min(abs(r['delta'])/.25,1)*130)
        color=(250,135,45,strength) if r['delta']>0 else (65,145,255,strength)
        draw.rectangle((x0,y0,x1-1,y1-1),fill=color,outline=(255,255,255,170),width=2)
        draw.rectangle((x0+5,y0+5,x0+116,y0+28),fill=(10,15,25,210))
        draw.text((x0+10,y0+10),f"{i+1}: {r['delta']*100:+.1f} pp",fill='white')
    merged=Image.alpha_composite(canvas,overlay).convert('RGB')
    out=io.BytesIO();merged.save(out,'JPEG',quality=85)
    lines=[f'Исходный индекс класса {class_name}: {original*100:.1f}/100. Это выход модели, не вероятность подделки.']
    positive=sorted((r for r in regions if r['delta']>=.01),key=lambda r:r['delta'],reverse=True)[:3]
    if positive:
        for r in positive:
            lines.append(f"При закрытии участка «{r['region']}» индекс снижается на {r['delta']*100:.1f} пункта. Участок влияет на ответ модели, но это не доказательство дефекта в нём.")
    else:
        lines.append('Нет участка, закрытие которого снижает индекс хотя бы на 1 пункт. Локальная причина высокого сигнала не установлена.')
    lines.append('Ответ меняет категорию после сжатия или уменьшения; итоговый вывод понижен до «Недостаточно данных».' if unstable else 'Категория ответа сохранилась в двух проверенных преобразованиях. Это не проверка всех возможных изменений.')
    lines.append(f'Разрешение: {image.width} × {image.height}. Показатель резкости: {sharpness:.1f}; он зависит от содержимого и не служит признаком дипфейка.')
    if sharpness<50:
        lines.append('Мало резких границ на входе модели: возможны размытие или гладкое содержимое. Это ограничение анализа, не свидетельство подделки.')
    lines.append('Проверка не устанавливает наличие неправильных глаз, кожи, теней или монтажа. Серая маска сама меняет изображение; карта объясняет чувствительность модели, а не происхождение файла.')
    return dict(method='3x3 gray occlusion + JPEG and resize sensitivity', unstable=unstable,
                regions=regions,variants=variants,sharpness=round(sharpness,2),summary=lines,
                heatmap='data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode(),
                legend=f'Оранжевый: закрытие участка снижает индекс {class_name}. Синий: повышает. Число — изменение индекса в пунктах. Это не карта поддельных пикселей.')
