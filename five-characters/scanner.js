let previewUrl=null,busy=false;
const $=id=>document.getElementById(id);
function loading(value){busy=value;document.querySelectorAll('.scan-button').forEach(b=>b.disabled=value);$('upload').disabled=value;$('result').setAttribute('aria-busy',String(value));}
async function scan(file){
 if(busy)return;loading(true);$('status').textContent='СКАНИРОВАНИЕ ЛИЦА…';$('name').textContent='Сравниваем с пятью персонажами';$('birthday').textContent='';$('bio').textContent='';$('method').textContent='Первый запуск может занять несколько секунд.';$('reference').hidden=true;
 if(previewUrl)URL.revokeObjectURL(previewUrl);previewUrl=URL.createObjectURL(file);$('preview').src=previewUrl;$('preview').hidden=false;
 try{
  if(file.size>25*1024*1024)throw Error('Файл должен быть меньше 25 МБ.');
  const form=new FormData();form.append('file',file,'portrait.jpg');
  const response=await fetch('/api/recognize',{method:'POST',body:form});const r=await response.json();if(!response.ok)throw Error(r.detail||'Ошибка сканирования');
  const c=r.character;$('status').textContent=c?'ПЕРСОНАЖ НАЙДЕН':r.face_count===1?'НЕИЗВЕСТНОЕ ЛИЦО':'ПРОВЕРЬТЕ КАДР';$('name').textContent=c?c.name:r.message;
  $('birthday').textContent=c?'Дата рождения: '+c.birth_date+' · '+c.id:'';$('bio').textContent=c?c.biography:'';
  $('method').textContent='Найдено лиц: '+r.face_count+'. '+(r.similarity!==null?'Сходство признаков: '+r.similarity.toFixed(3)+'; порог: '+r.threshold+'. ':'')+(c?'Сравнение с портретом анфас из базы.':'При слабом или неоднозначном совпадении карточка не выдаётся.');
  if(r.preview)$('preview').src=r.preview;
  if(c){$('reference-img').src=r.reference_image;$('reference-img').alt='Портрет анфас: '+c.name;$('reference').hidden=false;}
 }catch(e){$('status').textContent='ОШИБКА';$('name').textContent=e.message;$('method').textContent='Проверьте, что сайт запущен, и попробуйте ещё раз.';}
 finally{loading(false);}
}
$('upload').addEventListener('change',e=>{if(e.target.files[0])scan(e.target.files[0]);});
fetch('cards.json').then(r=>{if(!r.ok)throw Error('Каталог недоступен');return r.json();}).then(cards=>{for(const c of cards){const card=document.createElement('article');card.className='card';const img=document.createElement('img');img.src=c.images[0].path;img.alt=c.name;const title=document.createElement('h2');title.textContent=c.name;card.append(img,title);for(const i of c.images){const b=document.createElement('button');b.className='scan-button';b.textContent=i.pose==='front'?'Анфас · в базе':'Поворот · тест';b.setAttribute('aria-label',c.name+' — '+(i.pose==='front'?'Анфас':'Поворот'));b.onclick=async()=>{try{const r=await fetch(i.path);if(!r.ok)throw Error('Портрет недоступен');await scan(await r.blob());}catch(e){$('status').textContent=e.message;}};card.append(b);} $('gallery').append(card);}}).catch(e=>{$('status').textContent=e.message;});
