"""Camera controls shared by local and owner dashboards."""
HTML = """
<details id="failure-panel"><summary role="button">실패사례 등록하기</summary>
<p>이 프린터의 판독에 참고할 사진을 서버에 저장합니다. 최근 300장까지 보관합니다.</p>
<button type="button" id="failure-current">현재 화면 등록</button>
<button type="button" id="failure-choose">사진 선택 후 등록</button>
<input type="file" accept="image/png,image/jpeg,image/webp" id="failure-file" hidden>
<p id="failure-receipt" role="status"></p></details>
<details id="case-library"><summary role="button">정상 · 엉킴 · 실패사례 목록</summary>
<label>사진 구분 <select id="case-filter">
<option value="normal">정상 확인</option><option value="loose_filament">실제 엉킴 확인</option>
<option value="">일반 실패 사례</option></select></label>
<p>종류별로 최근 300장까지 보관합니다. 학습과 평가에는 정상과 엉킴 각각 최소 2건의 출력이 필요합니다. 일반 실패 사례는 비교할 때만 사용합니다.</p>
<p role="status" id="case-status"></p><div id="case-photos"></div>
<div id="case-nav" hidden><button type="button" id="case-prev">이전</button>
<span id="case-page"></span> <button type="button" id="case-next">다음</button></div></details>"""

SCRIPT = """
(() => {
 const get = id => document.getElementById(id);
 const current = get('failure-current'), choose = get('failure-choose'), file = get('failure-file');
 if (!current || !choose) return;
 const notice = get('failure-receipt');
 const library = get('case-library'), photos = get('case-photos'), status = get('case-status');
 const filter = get('case-filter');
 let page = 0, generation = 0, urls = [];
 function clearPage() {
   generation++;
   photos.replaceChildren();
   urls.forEach(url => URL.revokeObjectURL(url));
   urls = [];
   get('case-nav').hidden = true;
 }
 async function loadPage(index) {
   clearPage();
   const request = generation;
   status.textContent = '불러오는 중…';
   try {
     const kind = filter.value, title = filter.selectedOptions[0].textContent;
     const result = await submitCase(kind ? {page:index,label:kind} : {page:index});
     if (request !== generation) return;
     if (index && index * 4 >= result.count) return loadPage(Math.max(0, Math.ceil(result.count/4)-1));
     page = index;
     status.textContent = result.count ? '총 ' + result.count + '장 · 최신순' : '저장한 사진이 없습니다.';
     if (kind && Number.isInteger(result.jobs)) status.textContent += ' · 학습 및 평가 대상 출력 ' + result.jobs + '건';
     for (const item of result.items) {
       const image = new Image(), label = document.createElement('p');
       const bytes = Uint8Array.from(atob(item.photo), c => c.charCodeAt(0));
       const url = URL.createObjectURL(new Blob([bytes], {type:'image/jpeg'}));
       urls.push(url);
       image.src = url;
       image.width = 360;
       image.style.maxWidth = '100%';
       label.textContent = new Date(item.saved).toLocaleString('ko-KR');
       image.alt = label.textContent + ' ' + title;
       if (item.eligible === false) label.textContent += ' · 학습 제외';
       photos.append(image, label);
       if (kind && item.digest) {
         const box = document.createElement('details'), prompt = document.createElement('summary');
         const remove = document.createElement('button');
         prompt.textContent = '사진 삭제';
         remove.type = 'button';
         remove.textContent = '이 사진을 서버에서 삭제';
         remove.onclick = async () => {
           if (generation !== request || remove.disabled) return;
           remove.disabled = true;
           try {
             await submitCase({label:kind,remove:item.digest});
             if (generation === request) loadPage(index);
           } catch {
             remove.disabled = false;
             if (generation === request) status.textContent = '삭제 결과를 확인하려면 목록을 다시 열어 주세요.';
           }
         };
         box.append(prompt,remove);
         photos.append(box);
       }
     }
     get('case-nav').hidden = result.count <= 4;
     get('case-prev').disabled = page === 0;
     get('case-next').disabled = (page + 1) * 4 >= result.count;
     get('case-page').textContent = (page + 1) + ' / ' + Math.ceil(result.count / 4);
   } catch {
     if (request !== generation) return;
     clearPage();
     status.textContent = '목록을 불러오지 못했습니다. 다시 열어 주세요.';
   }
 }
 library.addEventListener('toggle', () => library.open ? loadPage(0) : clearPage());
 filter.onchange = () => loadPage(0);
 document.addEventListener('click', async event => {
   const button = event.target.closest('button[data-tangle]');
   if (!button || button.disabled || !button.dataset.tangle) return;
   const id = button.dataset.tangle;
   button.disabled = true;
   try {
     const result = await submitCase({tangle:id});
     if (button.dataset.tangle !== id || !result.saved) return;
     button.nextElementSibling.textContent = ' 실제 엉킴으로 저장했습니다.';
     if (library.open && filter.value === 'loose_filament') loadPage(0);
   } catch {
     if (button.dataset.tangle !== id) return;
     button.disabled = false;
     button.nextElementSibling.textContent = ' 저장 여부를 목록에서 확인하세요.';
   }
 });
 get('case-prev').onclick = () => loadPage(page - 1);
 get('case-next').onclick = () => loadPage(page + 1);
 async function save(img) {
   if (current.disabled) return;
   current.disabled = choose.disabled = true;
   notice.textContent = '저장 중…';
   try {
     if (!img || img.hidden || !img.naturalWidth) throw Error();
     const scale = Math.min(1, 1024 / Math.max(img.naturalWidth, img.naturalHeight));
     const canvas = document.createElement('canvas');
     canvas.width = Math.round(img.naturalWidth * scale);
     canvas.height = Math.round(img.naturalHeight * scale);
     canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
     const photo = canvas.toDataURL('image/jpeg', .84).split(',')[1];
     const saved = await submitCase({photo});
     if (library.open) { filter.value = ''; loadPage(0); }
     notice.textContent = (saved.added ? '등록했습니다' : '이미 등록된 사진입니다') + ' · 총 ' + saved.count + '장';
   } catch {
     notice.textContent = '등록하지 못했습니다. 사진과 프린터 연결을 확인하세요.';
   } finally {
     current.disabled = choose.disabled = false;
   }
 }
 current.addEventListener('click', () => save(get('frame') || get('camera-image')));
 choose.addEventListener('click', () => file.click());
 file.addEventListener('change', async () => {
   const source = file.files[0];
   if (!source) return;
   file.value = '';
   const url = URL.createObjectURL(source);
   try {
     const photo = new Image();
     photo.src = url;
     await photo.decode();
     await save(photo);
   } catch { notice.textContent = '사진을 읽지 못했습니다.'; }
   finally { URL.revokeObjectURL(url); }
 });
 async function submitCase(data) { SUBMIT_CASE }
})();
"""
REMOTE = SCRIPT.replace("SUBMIT_CASE", "return json('/api/v1/vision/failure', data);")
LOCAL = HTML + "<script>" + SCRIPT.replace("SUBMIT_CASE", """
 const reply = await fetch('/vision/failure', {method:'POST', headers:{'Content-Type':'application/json'},
     body:JSON.stringify(data), signal:AbortSignal.timeout(12000)});
 if (!reply.ok) throw Error();
 return reply.json();
""") + "</script>"
