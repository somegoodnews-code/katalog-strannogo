(()=>{'use strict';
const posts=(window.CATALOG_POSTS||[]).slice().sort((a,b)=>a.date.localeCompare(b.date));
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const todayISO=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const formatDate=d=>{const [y,m,day]=d.split('-');return `${day}.${m}.${y}`};
const dayDate=d=>new Date(d+'T12:00:00');
const publicationIndex=()=>{const candidates=posts.map((p,i)=>({...p,i})).filter(p=>p.date<=todayISO());return candidates.length?candidates[candidates.length-1].i:posts.length-1};
const state={current:publicationIndex(),month:new Date(),filter:'ВСЕ',transitioning:false,photoToken:0};
if(state.current<0) state.current=0;
function getLatestParagraph(post){return post.paragraphs?.[post.paragraphs.length-1]||post.intro||''}
function renderImage(post){
  const img=$('storyImage'), fallback=$('storyArt'), shell=$('imageShell');
  const token=++state.photoToken;
  shell.style.background=post.accent||'#cfc9bf';
  img.style.display='none';
  fallback.style.display='grid';
  fallback.innerHTML=window.catalogArt?window.catalogArt(post.art):'<span>ИЗОБРАЖЕНИЕ ГОТОВИТСЯ</span>';
  if(!post.photo){img.removeAttribute('src');return}
  img.alt=`${post.title}`;
  img.onload=()=>{if(token!==state.photoToken)return;img.style.display='block';fallback.style.display='none'};
  img.onerror=()=>{img.style.display='none';fallback.style.display='grid'};
  img.src=post.photo;
}
function renderPost(){
  if(!posts.length)return;
  const post=posts[state.current];
  $('storyRubric').textContent=post.eyebrow.toUpperCase();
  $('storyRubricBottom').textContent=post.eyebrow.toUpperCase();
  $('storyCategoryTop').textContent=post.category.toUpperCase();
  $('storyCategoryBottom').textContent=(post.tags||[post.category]).join(' / ').toUpperCase();
  $('storyType').textContent=post.category.toUpperCase();
  $('storyDate').textContent=formatDate(post.date);
  $('storyIntro').textContent=post.intro;
  $('storySecond').textContent=post.paragraphs?.[0]||'';
  $('storyExcerpt').textContent=getLatestParagraph(post);
  $('storyHeadline').textContent=post.headline.toUpperCase();
  $('storyName').textContent=post.title.toUpperCase();
  $('prevStory').disabled=state.current===0;
  $('nextStory').disabled=state.current===posts.length-1;
  $('sourceLink').href=post.source_url||'#';
  $('sourceLink').textContent=`${(post.source_name||'Источник').toUpperCase()} ↗`;
  if(post.photo_credit?.page){
    $('photoLink').hidden=false;
    $('photoLink').href=post.photo_credit.page;
    $('photoLink').textContent=`ФОТО: ${post.photo_credit.author} ↗`;
  }else{$('photoLink').hidden=true;$('photoLink').removeAttribute('href')}
  renderImage(post);
  requestAnimationFrame(fitPageTypography);
  renderCalendar();
  renderRelated();
  const url=new URL(location.href);url.searchParams.set('post',post.slug||post.id);if(location.protocol==='http:'||location.protocol==='https:')history.replaceState(null,'',url.pathname+url.search+url.hash);
}

function fitPageTypography(){
  const inner=document.querySelector('.page__inner--dark');
  const columns=$('storyColumns');
  const excerpt=$('storyExcerpt');
  const header=document.querySelector('.page__header');
  const foot=document.querySelector('.page__footer-meta');
  if(!inner||!columns||!excerpt||!foot||!header)return;
  $('book').style.minHeight='';
  columns.style.fontSize='';excerpt.style.fontSize='';
  const mobile=matchMedia('(max-width:920px)').matches;
  if(mobile)return; // на узком экране высота страницы определяется содержимым
  const available=inner.clientHeight-parseFloat(getComputedStyle(inner).paddingTop)-parseFloat(getComputedStyle(inner).paddingBottom);
  const extra=header.offsetHeight+parseFloat(getComputedStyle(header).marginBottom)+foot.offsetHeight+parseFloat(getComputedStyle(foot).paddingTop)+parseFloat(getComputedStyle(excerpt).paddingTop);
  let size=parseFloat(getComputedStyle(columns).fontSize);
  for(let i=0;i<14;i++){
    const needed=columns.scrollHeight+excerpt.scrollHeight+extra;
    if(needed<=available-6)break;
    size-=.5;
    columns.style.fontSize=`${Math.max(10,size)}px`;
    excerpt.style.fontSize=`${Math.max(10,size)}px`;
  }
  // Размер разворота не увеличиваем: первый экран всегда помещается целиком.

}
function go(index,direction='next'){if(index<0||index>=posts.length||state.transitioning)return;state.transitioning=true;const book=$('book');book.classList.remove('is-turning-next','is-turning-prev');book.classList.add(direction==='prev'?'is-turning-prev':'is-turning-next');setTimeout(()=>{state.current=index;renderPost()},280);setTimeout(()=>{book.classList.remove('is-turning-next','is-turning-prev');state.transitioning=false},720)}
function nextWeekday(weekday){const d=new Date();const shift=(weekday-d.getDay()+7)%7||7;d.setDate(d.getDate()+shift);return `${String(d.getDate()).padStart(2,'0')}.${String(d.getMonth()+1).padStart(2,'0')}.${d.getFullYear()}`}
function renderSchedule(){$('nextMon').textContent=`СЛЕДУЮЩИЙ ВЫПУСК / ${nextWeekday(1)}`;$('nextWed').textContent=`СЛЕДУЮЩИЙ ВЫПУСК / ${nextWeekday(3)}`;$('nextFri').textContent=`СЛЕДУЮЩИЙ ВЫПУСК / ${nextWeekday(5)}`}
function renderCalendar(){
  const d=state.month,y=d.getFullYear(),m=d.getMonth();
  $('calendarMonth').textContent=d.toLocaleDateString('ru-RU',{year:'numeric',month:'long'}).toUpperCase();
  const days=new Date(y,m+1,0).getDate();
  const empty=(new Date(y,m,1).getDay()+6)%7;
  const byDate={};
  posts.forEach((p,i)=>{const t=dayDate(p.date);if(t.getFullYear()===y&&t.getMonth()===m)(byDate[t.getDate()]??=[]).push(i)});
  $('calendarCells').innerHTML=Array.from({length:empty},()=>'<span aria-hidden="true"></span>').join('')+Array.from({length:days},(_,k)=>{const day=k+1;const items=byDate[day];const has=Boolean(items);const selected=has&&items.includes(state.current);return `<button class="${has?'has-post':''} ${selected?'selected':''}" ${has?`data-post="${items[0]}"`:'disabled'}>${day}</button>`}).join('');
  $('calendarCells').querySelectorAll('[data-post]').forEach(b=>b.onclick=()=>go(+b.dataset.post,+b.dataset.post<state.current?'prev':'next'));
}
function renderDirectory(){
  const filters=['ВСЕ',...new Set(posts.flatMap(p=>p.tags||[]))];
  $('categoryFilters').innerHTML=filters.map(tag=>`<button data-filter="${esc(tag)}" class="${state.filter===tag?'selected':''}">${esc(tag)}</button>`).join('');
  $('categoryFilters').querySelectorAll('button').forEach(btn=>btn.onclick=()=>{state.filter=btn.dataset.filter;renderDirectory()});
  const selected=posts.map((p,i)=>({...p,i})).filter(p=>state.filter==='ВСЕ'||(p.tags||[]).includes(state.filter)).reverse();
  $('countArchive').textContent=String(selected.length);
  $('directoryList').innerHTML=selected.map(item=>`<button class="directory-row" data-index="${item.i}"><span class="directory-date">${formatDate(item.date)}</span><strong>${esc(item.title)}<small class="directory-format">${esc(item.eyebrow)} / ${esc(item.category)}</small></strong><span class="directory-arrow">↗</span></button>`).join('');
  $('directoryList').querySelectorAll('button').forEach(btn=>btn.onclick=()=>go(+btn.dataset.index,+btn.dataset.index<state.current?'prev':'next'));
}
function matches(){const current=posts[state.current];return posts.map((p,i)=>({p,i,score:(p.tags||[]).filter(t=>(current.tags||[]).includes(t)).length})).filter(x=>x.i!==state.current).sort((a,b)=>b.score-a.score).slice(0,3)}
function renderRelated(){
  $('relatedGrid').innerHTML=matches().map(({p,i})=>{const art=window.catalogArt?window.catalogArt(p.art):esc(p.title);const image=p.photo?`<img src="${esc(p.photo)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.display='none';this.nextElementSibling.style.display='grid'"><span class="fallback-art" style="display:none">${art}</span>`:`<span class="fallback-art">${art}</span>`;return `<button class="related-card" data-index="${i}"><span class="related-img">${image}</span><span class="related-meta"><span>${formatDate(p.date)}</span><span>${esc(p.category)}</span></span><strong>${esc(p.title)}</strong></button>`}).join('');
  $('relatedGrid').querySelectorAll('button').forEach(btn=>btn.onclick=()=>go(+btn.dataset.index,+btn.dataset.index<state.current?'prev':'next'));
}
function setupDrawers(){
 const triggers=[...document.querySelectorAll('[data-panel]')];
 triggers.forEach(btn=>btn.onclick=()=>{
  const id=btn.dataset.panel,already=btn.classList.contains('active');
  triggers.forEach(x=>x.classList.remove('active'));
  document.querySelectorAll('.drawer').forEach(d=>d.classList.remove('is-open'));
  document.body.classList.toggle('details-open',!already);
  if(!already){btn.classList.add('active');$(id).classList.add('is-open');requestAnimationFrame(()=>$(id).scrollIntoView({block:'start',behavior:'smooth'}))}
  else{window.scrollTo({top:0,behavior:'instant'})}
 });
}
$('prevStory').onclick=()=>go(state.current-1,'prev');
$('nextStory').onclick=()=>go(state.current+1,'next');
$('calPrev').onclick=()=>{state.month=new Date(state.month.getFullYear(),state.month.getMonth()-1,1);renderCalendar()};
$('calNext').onclick=()=>{state.month=new Date(state.month.getFullYear(),state.month.getMonth()+1,1);renderCalendar()};
document.addEventListener('keydown',e=>{if(['INPUT','TEXTAREA'].includes(document.activeElement?.tagName))return;if(e.key==='ArrowLeft')go(state.current-1,'prev');if(e.key==='ArrowRight')go(state.current+1,'next')});
const urlId=new URLSearchParams(location.search).get('post');if(urlId){const idx=posts.findIndex(p=>p.id===urlId||p.slug===urlId);if(idx>=0)state.current=idx}
state.month=dayDate(posts[state.current]?.date||todayISO());
renderPost();renderSchedule();renderDirectory();setupDrawers();
window.addEventListener('resize',()=>requestAnimationFrame(fitPageTypography));
})();
