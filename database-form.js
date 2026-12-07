(()=>{
const $=id=>document.getElementById(id);const dialog=$('add-person-dialog'),form=$('add-person-form');let saving=false,previewUrl=null;
$('person-preview').onerror=()=>{$('person-preview').hidden=true;};
async function refresh(){try{const r=await fetch('/api/face-database');if(!r.ok)throw Error();const data=await r.json();$('database-count').textContent='Персонажей в базе: '+data.count;}catch{$('database-count').textContent='База временно недоступна';}}
$('add-person-open').onclick=()=>{dialog.showModal();$('person-name').focus();};
$('add-person-close').onclick=()=>{if(!saving)dialog.close();};
dialog.addEventListener('cancel',e=>{if(saving)e.preventDefault();});
$('person-photo').onchange=e=>{if(previewUrl)URL.revokeObjectURL(previewUrl);const file=e.target.files[0];$('person-preview').hidden=!file;if(file){previewUrl=URL.createObjectURL(file);$('person-preview').src=previewUrl;}};
form.onsubmit=async e=>{e.preventDefault();if(saving)return;const photo=$('person-photo').files[0];if(!photo)return;if(photo.size>25*1024*1024){$('person-status').textContent='Выберите фото меньше 25 МБ.';return;}saving=true;$('person-submit').disabled=true;$('add-person-close').disabled=true;form.setAttribute('aria-busy','true');$('person-status').textContent='Проверяем лицо и сохраняем карточку…';
try{const response=await fetch('/api/face-database',{method:'POST',body:new FormData(form)});const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Проверьте заполнение формы.');$('database-count').textContent='Добавлен: '+data.character.name+'. Персонажей в базе: '+data.count;form.reset();$('person-preview').hidden=true;dialog.close();$('add-person-open').focus();$('person-status').textContent='';}
catch(error){$('person-status').textContent=error.message;}
finally{saving=false;$('person-submit').disabled=false;$('add-person-close').disabled=false;form.setAttribute('aria-busy','false');}};
refresh();
})();
