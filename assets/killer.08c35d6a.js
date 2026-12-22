
(function(){
function ready(fn){ if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',fn); else fn(); }
ready(function(){
  const root=document.getElementById('kb'); if(!root) return;
  const $=id=>document.getElementById(id);
  let C; try{ C=JSON.parse($('kbCfg').textContent); }catch(e){ return; }
  const D=window.__KB||{}, W=C.text, LV=C.levels, KILLER=C.board==='killer', ALL=C.tours.length>1;
  const HELP_KEY='ts.help.killer.v1', STEP=50, TOP_RECS=5;
  const phone=window.matchMedia('(max-width:720px)');
  const still=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const CHEV='<svg class="kb-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  if(C.tours.some(t=>!D[t])){ $('kbCount').textContent='数据没有加载成功，请刷新页面'; return; }

  // ── ranking ──
  // records: [loser, event, round, winner or -1, kills], costliest first; picks / wins: [player, season, level, n]
  const cache={};
  function ranked(lv){
    const key=String(lv); if(cache[key]) return cache[key];
    const out=[];
    C.tours.forEach(t=>{
      const d=D[t], by=new Map();
      const get=p=>{ if(!by.has(p)) by.set(p,{id:t+p,t,name:d.players[p],kills:0,max:0,n:0,den:0,recs:[]}); return by.get(p); };
      const okLv=l=>lv<0||l===lv;
      if(KILLER) d.picks.forEach(r=>{ if((!C.season||r[1]===C.season)&&okLv(r[2])){ const o=get(r[0]); o.den+=r[3]; o.n=o.den; } });
      d.records.forEach(r=>{
        const e=d.events[r[1]], who=KILLER?r[0]:r[3], vs=KILLER?r[3]:r[0];
        if(who<0||(C.season&&e[0]!==C.season)||!okLv(e[2])) return;
        const o=get(who); o.kills+=r[4]; o.max=Math.max(o.max,r[4]); if(!KILLER) o.n++;
        o.recs.push({e,round:r[2],vs:vs<0?'':d.players[vs],k:r[4]});
      });
      if(!KILLER) d.wins.forEach(r=>{ if((!C.season||r[1]===C.season)&&okLv(r[2])&&by.has(r[0])) by.get(r[0]).den+=r[3]; });
      by.forEach(o=>{ o.rate=o.den?o.kills/o.den*(KILLER?100:1):-1; out.push(o); });
    });
    out.sort((a,b)=>b.kills-a.kills||b.rate-a.rate||b.max-a.max);
    out.forEach((o,i)=>{ o.rank=i+1; });
    return cache[key]=out;
  }
  const rateText=o=>o.den?o.rate.toFixed(2)+(KILLER?'%':''):'-';
  const lvName=(l,t)=>(/^\d/.test(LV[l])&&t?t:'')+LV[l];

  // ── state ──
  const NUM=['rank','kills','rate','max','n'], SORTS=[['kills',W.kills],['rate',W.rate],['max','最高单次'],['n',W.n]];
  const st={lv:-1,q:'',f:{},sort:'',dir:-1,open:'',all:false,lim:STEP};
  const levels=LV.map((_,l)=>l).filter(l=>C.tours.some(t=>D[t].events.some(e=>e[2]===l&&(!C.season||e[0]===C.season))));
  // #lv=1000 carries the level across the board / range links
  const hash=/(?:^#|&)lv=([^&]+)/.exec(location.hash);
  if(hash){ let v=''; try{ v=decodeURIComponent(hash[1]); }catch(e){} const l=LV.indexOf(v); if(levels.includes(l)) st.lv=l; }
  let base=[], list=[];

  function extent(k){
    if(!base.length) return [0,0];
    let a=Infinity,z=-Infinity; base.forEach(o=>{ a=Math.min(a,o[k]); z=Math.max(z,o[k]); });
    return [Math.floor(Math.max(0,a)),Math.ceil(z)];
  }
  const collator=new Intl.Collator('zh');
  function compute(){
    base=ranked(st.lv);
    const terms=st.q.toLowerCase().split(/[,，、;；\s]+/).filter(Boolean);
    list=base.filter(o=>(!terms.length||terms.some(x=>o.name.toLowerCase().includes(x)))
      &&Object.keys(st.f).every(k=>o[k]>=st.f[k][0]&&o[k]<=st.f[k][1]));
    if(st.sort){ const k=st.sort; list.sort((a,b)=>(k==='name'?collator.compare(a.name,b.name):a[k]-b[k])*st.dir||a.rank-b.rank); }
  }

  // ── markup ──
  const tourChip=o=>ALL?'<i class="kb-tour" data-t="'+o.t+'"></i>':'';
  const nameCell=o=>'<span class="kb-name"><b title="'+esc(o.name)+'">'+esc(o.name)+'</b>'+tourChip(o)+'</span>';
  function recHtml(r,o,i){
    const e=r.e, label=e[0]+' '+e[1];
    const ev=e[4]?'<a href="events/'+e[0]+'/'+D[o.t].code+'_'+esc(e[4])+'.html" title="查看赛事战报">'+esc(label)+'</a>':'<b>'+esc(label)+'</b>';
    const where='<span class="kb-ev">'+ev+'<span class="kb-lv" data-sf="'+e[3]+'">'+esc(lvName(e[2],o.t))+'</span></span>';
    const k='<span class="kb-k"><b>'+r.k+'</b> 人</span>';
    const vs=r.vs?'<i>'+W.verb+'</i>'+esc(r.vs):'对手待更新';
    if(phone.matches) return '<li class="kb-rec">'+where+'<span class="kb-sub">'+esc(r.round)+' · '+(r.vs?W.verb+' '+esc(r.vs):vs)+'</span>'+k+'</li>';
    return '<li class="kb-rec"><span class="kb-rec-i">'+(i+1)+'</span>'+where+'<span class="kb-rd">'+esc(r.round)+'</span><span class="kb-vs'+(r.vs?'':' none')+'">'+vs+'</span>'
      +'<span class="kb-bar-t" aria-hidden="true"><i style="width:'+Math.max(1,Math.round(r.k/(o.max||1)*100))+'%"></i></span>'+k+'</li>';
  }
  function logHtml(o){
    const recs=st.all?o.recs:o.recs.slice(0,TOP_RECS);
    return '<div class="kb-log" id="kbLog" role="region" aria-label="'+esc(o.name+' '+W.log)+'"><span class="rk-eye">'+W.logEye+' · '+(C.season||'All time')+'</span>'
      +'<div class="kb-log-h"><b>'+(phone.matches?'':esc(o.name)+' · ')+W.log+'</b><em>'+W.total+' '+o.kills+' 人</em>'
      +'<span>'+o.recs.length+' '+W.many+(st.lv>=0?' · 仅 '+LV[st.lv]:'')+' · 按人数排序</span></div>'
      +'<ol>'+recs.map((r,i)=>recHtml(r,o,i)).join('')+'</ol>'
      +(o.recs.length>TOP_RECS?'<button type="button" class="kb-link" data-all aria-expanded="'+st.all+'">'+(st.all?'收起，只看前 '+TOP_RECS+' 条':'展开全部 '+o.recs.length+' 条')+CHEV+'</button>':'')+'</div>';
  }
  const toggleAttrs=o=>' data-open="'+o.id+'" aria-expanded="'+(st.open===o.id)+'"';
  function rowHtml(o){
    const top=base[0].kills||1;
    return '<tr class="kb-row" data-id="'+o.id+'"><td><span class="kb-rank" data-r="'+o.rank+'">'+o.rank+'</span></td><td>'+nameCell(o)+'</td>'
      +'<td><span class="kb-kills"><b>'+o.kills+'</b><span class="kb-bar-t" aria-hidden="true"><i data-t="'+o.t+'" style="width:'+Math.round(o.kills/top*100)+'%"></i></span></span></td>'
      +'<td class="kb-num">'+rateText(o)+'</td><td class="kb-num">'+o.max+'</td><td class="kb-num">'+o.n+'</td><td>'
      +(o.recs.length?'<button type="button" class="kb-link"'+toggleAttrs(o)+' aria-label="'+esc(o.name+' '+W.log+'，'+o.recs.length+' '+W.many)+'">'+o.recs.length+' '+W.many+CHEV+'</button>':'<span class="kb-none">'+W.none+'</span>')+'</td></tr>';
  }
  function cardHtml(o){
    return '<article class="kb-card" data-id="'+o.id+'"><button type="button" class="kb-card-b"'+(o.recs.length?toggleAttrs(o):' disabled')+'>'
      +'<span class="kb-rank" data-r="'+o.rank+'">'+o.rank+'</span>'+nameCell(o)+'<span class="kb-k"><b>'+o.kills+'</b> 人</span>'+(o.recs.length?CHEV:'<span></span>')
      +'<span class="s">'+W.rate+' '+rateText(o)+' · '+W.n+' '+o.n+(o.recs.length?' · 最高单次 '+o.max:' · '+W.none)+'</span></button></article>';
  }

  // ── painting ──
  const pressed=(on,attrs,label)=>'<button type="button" '+attrs+' aria-pressed="'+on+'">'+esc(label)+'</button>';
  function paintLevels(){
    $('kbLevels').innerHTML=pressed(st.lv<0,'data-lv="-1"','全部')+levels.map(l=>pressed(st.lv===l,'data-lv="'+l+'"',lvName(l,ALL?'':C.tours[0]))).join('');
    const h=st.lv<0?'':'#lv='+encodeURIComponent(LV[st.lv]);
    root.querySelectorAll('.kb-seg a').forEach(a=>{ a.href=a.getAttribute('href').split('#')[0]+h; });
    try{ history.replaceState(null,'',location.pathname+location.search+h); }catch(e){}
  }
  function paintPodium(){
    const pod=base.filter(o=>o.kills>0).slice(0,3), box=$('kbPod');
    box.hidden=!!st.q.trim()||Object.keys(st.f).length>0||!pod.length;
    if(box.hidden) return;
    box.innerHTML=[0,1,2].map(i=>{ const o=pod[i];
      if(!o) return '<div class="kb-p wait" data-r="'+(i+1)+'"><span class="kb-step">虚位以待</span></div>';
      return '<button type="button" class="kb-p" data-r="'+(i+1)+'" data-pod="'+o.id+'" aria-label="第 '+(i+1)+' 名 '+esc(o.name)+'，'+o.kills+' '+W.unit+'，查看'+W.log+'">'
        +'<span class="kb-p-name"><b>'+esc(o.name)+'</b>'+tourChip(o)+'</span><span class="kb-step"><b>'+o.kills+'</b>'+(phone.matches?'人':W.unit)+'</span></button>';
    }).join('');
  }
  function paintHead(){
    const cur=st.sort||'kills', up=!!st.sort&&st.dir>0;
    root.querySelectorAll('.kb-th th[data-k]').forEach(th=>{ const on=th.dataset.k===cur;
      th.setAttribute('aria-sort',on?(up?'ascending':'descending'):'none');
      th.querySelector('button span').textContent=on?(up?'↑':'↓'):'↕'; });
    $('kbSorts').innerHTML='<span class="kb-lbl" aria-hidden="true">排序</span>'+SORTS.map(([k,l])=>pressed(k===cur,'data-sort="'+k+'"',l+(k===cur?(up?' ↑':' ↓'):''))).join('');
    root.querySelectorAll('.kb-fbtn').forEach(b=>{ const r=st.f[b.dataset.f]; b.classList.toggle('on',!!r); b.firstElementChild.textContent=r?r[0]+' ~ '+r[1]:'全部'; });
    const dirty=!!st.q.trim()||Object.keys(st.f).length>0||st.lv>=0;
    root.querySelector('.kb-filters [data-reset]').hidden=!dirty;
    root.querySelectorAll('.kb-q').forEach(q=>q.classList.toggle('on',!!st.q.trim()));
  }
  function paintRows(){
    const shown=list.slice(0,st.lim), ph=phone.matches;
    $('kbRows').innerHTML=ph?'':shown.map(rowHtml).join('');
    $('kbCards').innerHTML=ph?shown.map(cardHtml).join(''):'';
    $('kbNone').hidden=list.length>0;
    $('kbNoneT').textContent=st.q.trim()?'没有找到“'+st.q.trim()+'”，换个名字，或清除筛选':'放宽数值范围，或清除筛选';
    $('kbFoot').textContent='显示 '+shown.length+' / '+base.length+' 名球员 · '+W.formula;
    $('kbMore').hidden=list.length<=st.lim;
    $('kbCount').textContent=(C.season?C.season+' 赛季':'历年总榜')+' · '+list.length+' 名球员';
    paintLog();
  }
  // the open player's records sit right under that row / inside that card
  function paintLog(){
    const old=$('kbLog'); if(old) (old.closest('.kb-drw')||old).remove();
    root.querySelectorAll('[data-id].open').forEach(x=>x.classList.remove('open'));
    root.querySelectorAll('[data-open]').forEach(b=>b.setAttribute('aria-expanded',String(b.dataset.open===st.open)));
    const o=st.open&&list.find(x=>x.id===st.open), host=o&&root.querySelector('[data-id="'+o.id+'"]');
    if(!host) return;
    host.classList.add('open');
    if(phone.matches) host.insertAdjacentHTML('beforeend',logHtml(o));
    else host.insertAdjacentHTML('afterend','<tr class="kb-drw"><td colspan="7">'+logHtml(o)+'</td></tr>');
  }
  function update(){ compute(); paintHead(); paintPodium(); paintRows(); }
  function toggle(id){ st.open=st.open===id?'':id; st.all=false; paintLog(); }
  function setSort(k){
    const first=k==='rank'||k==='name'?1:-1, cur=st.sort||'kills', dir=st.sort?st.dir:-1;
    if(cur!==k){ st.sort=k; st.dir=first; }
    else if(dir===first){ st.sort=k; st.dir=-first; }
    else{ st.sort=''; st.dir=-1; }
    st.lim=STEP; update();
  }
  function reset(){ st.q=''; st.f={}; st.lv=-1; st.lim=STEP; closePop(); root.querySelectorAll('[data-q]').forEach(i=>{ i.value=''; }); paintLevels(); update(); }

  // ── range filter popover ──
  let pop=null;
  function closePop(focus){ if(!pop) return; const b=pop.btn; pop.el.remove(); b.setAttribute('aria-expanded','false'); pop=null; if(focus) b.focus({preventScroll:true}); }
  function openPop(btn){
    const k=btn.dataset.f, [min,max]=extent(k), cur=st.f[k]||[min,max], label=k==='rank'?'排名':W[k];
    const el=document.createElement('div');
    el.className='rk-pop kb-fpop'; el.setAttribute('role','dialog'); el.setAttribute('aria-label',label+'范围');
    const num=(i,t)=>'<input type="number" data-i="'+i+'" step="any" aria-label="'+t+'">', rng=i=>'<input type="range" data-i="'+i+'" min="'+min+'" max="'+max+'" step="1" aria-label="'+label+(i?'最大值':'最小值')+'滑块">';
    el.innerHTML='<span class="rk-eye">'+label+(k==='rate'&&KILLER?'（%）':'')+' · Range</span><div class="filter-slider-readout">'+num(0,'最小值')+'<span class="filter-slider-sep">~</span>'+num(1,'最大值')+'</div>'
      +'<div class="filter-slider-range"><span class="filter-slider-track"></span><span class="filter-slider-fill"></span>'+rng(0)+rng(1)+'</div>'
      +'<div class="kb-fpop-ft"><button type="button" class="kb-link" data-clear>清除</button><button type="button" class="kb-link" data-done>完成</button></div>';
    const nums=[...el.querySelectorAll('[type=number]')], rngs=[...el.querySelectorAll('[type=range]')], fill=el.querySelector('.filter-slider-fill');
    const pct=v=>Math.max(0,Math.min(100,(v-min)/((max-min)||1)*100));
    const draw=(v,skip)=>{ [nums,rngs].forEach(g=>g.forEach((x,i)=>{ if(x!==skip) x.value=v[i]; })); fill.style.left=pct(v[0])+'%'; fill.style.right=(100-pct(v[1]))+'%'; };
    const set=(v,skip)=>{ draw(v,skip); if(v[0]<=min&&v[1]>=max) delete st.f[k]; else st.f[k]=v; st.lim=STEP; update(); };
    el.addEventListener('input',e=>{ const x=e.target, i=Number(x.dataset.i), v=(st.f[k]||[min,max]).slice(), n=parseFloat(x.value);
      v[i]=isNaN(n)?[min,max][i]:n;
      if(x.type==='range'&&v[0]>v[1]) v[i]=v[1-i];
      set(v,x.type==='range'&&v[i]!==n?null:x); });
    el.addEventListener('click',e=>{ if(e.target.closest('[data-clear]')) set([min,max]); else if(e.target.closest('[data-done]')) closePop(true); });
    draw(cur); btn.parentNode.appendChild(el); btn.setAttribute('aria-expanded','true'); pop={el,btn}; nums[0].focus({preventScroll:true});
  }

  // ── events ──
  root.addEventListener('click',e=>{
    const hit=s=>e.target.closest(s); let b;
    if((b=hit('.kb-fbtn'))){ const same=pop&&pop.btn===b; closePop(); if(!same) openPop(b); return; }
    if(hit('[data-reset]')){ reset(); return; }
    if((b=hit('[data-lv]'))){ st.lv=Number(b.dataset.lv); st.open=''; st.f={}; st.lim=STEP; closePop(); paintLevels(); update(); const on=root.querySelector('#kbLevels [aria-pressed="true"]'); if(on) on.focus({preventScroll:true}); return; }
    if((b=hit('[data-sort]'))){ const k=b.dataset.sort, chip=!!b.closest('#kbSorts'); setSort(k); if(chip){ const n=$('kbSorts').querySelector('[data-sort="'+k+'"]'); if(n) n.focus({preventScroll:true}); } return; }
    if(hit('#kbMore')){ st.lim+=STEP; paintRows(); return; }
    if(hit('[data-all]')){ st.all=!st.all; paintLog(); const n=root.querySelector('[data-all]'); if(n) n.focus({preventScroll:true}); return; }
    if((b=hit('[data-pod]'))){
      const id=b.dataset.pod;
      if(st.open===id){ toggle(id); return; }
      if(list.findIndex(o=>o.id===id)>=st.lim){ st.sort=''; st.dir=-1; update(); }
      toggle(id);
      const row=root.querySelector('[data-id="'+id+'"]'); if(row) row.scrollIntoView({block:'nearest',behavior:still()?'auto':'smooth'});
      return;
    }
    if((b=hit('[data-open]'))){ toggle(b.dataset.open); return; }
    if((b=hit('.kb-row'))&&!String(window.getSelection())&&b.querySelector('[data-open]')) toggle(b.dataset.id);
  });
  root.addEventListener('input',e=>{ if(!e.target.matches('[data-q]')) return; st.q=e.target.value; st.lim=STEP;
    root.querySelectorAll('[data-q]').forEach(i=>{ if(i!==e.target) i.value=st.q; }); update(); });
  document.addEventListener('click',e=>{ if(pop&&!e.target.closest('.kb-f')) closePop(); });
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||document.querySelector('.rk-modal:not([hidden])')) return;
    if(pop){ closePop(true); return; }
    if(st.open){ const b=root.querySelector('[data-open="'+st.open+'"]'); toggle(st.open); if(b) b.focus({preventScroll:true}); }
  });
  const relayout=()=>{ closePop(); paintPodium(); paintRows(); };
  if(phone.addEventListener) phone.addEventListener('change',relayout); else phone.addListener(relayout);

  // ── dialog: 使用说明 (auto-advancing steps, opens once on the first visit) ──
  const help=$('rkHelp');
  if(help){
    const btn=$('rkHelpBtn'), dlg=help.querySelector('.rk-dlg'), steps=[...help.querySelectorAll('.hp-step')], bars=[...help.querySelectorAll('.hp-bar')];
    const remember=()=>{ try{ localStorage.setItem(HELP_KEY,'1'); }catch(e){} };
    let step=0, timer=0, left=5000, since=0, from=null;
    help.dataset.tour=root.dataset.tour; document.body.appendChild(help);
    const hold=()=>{ clearTimeout(timer); left=Math.max(300,left-(Date.now()-since)); bars[step].classList.add('paused'); };
    const run=ms=>{ clearTimeout(timer); left=ms; since=Date.now(); bars[step].classList.remove('paused'); if(!still()) timer=setTimeout(()=>show(step===steps.length-1?0:step+1),ms); };
    const show=i=>{
      step=Math.max(0,Math.min(steps.length-1,i));
      steps.forEach((s,k)=>{ s.hidden=k!==step; });
      bars.forEach((b,k)=>{ b.classList.toggle('done',k<step); b.classList.remove('now','paused'); });
      void help.offsetWidth; bars[step].classList.add('now');
      $('rkHelpNo').textContent=step+1; $('rkHelpPrev').disabled=step===0; $('rkHelpNext').textContent=step===steps.length-1?'开始使用':'下一步';
      run(5000); if(dlg.matches(':hover')&&window.matchMedia('(hover:hover)').matches) hold();
    };
    const open=()=>{ from=document.activeElement; help.hidden=false; document.body.style.overflow='hidden'; dlg.focus(); show(0); };
    const close=()=>{ if(help.hidden) return; clearTimeout(timer); help.hidden=true; document.body.style.overflow=''; if(from&&from!==document.body) from.focus({preventScroll:true}); else if(btn) btn.focus({preventScroll:true}); };
    if(btn) btn.addEventListener('click',open);
    $('rkHelpPrev').addEventListener('click',()=>show(step-1));
    $('rkHelpNext').addEventListener('click',()=>{ if(step===steps.length-1) close(); else show(step+1); });
    $('rkHelpMute').addEventListener('click',()=>{ remember(); close(); });
    dlg.addEventListener('pointerenter',e=>{ if(e.pointerType==='mouse'&&!bars[step].classList.contains('paused')) hold(); });
    dlg.addEventListener('pointerleave',e=>{ if(e.pointerType==='mouse'&&!help.hidden) run(left); });
    help.addEventListener('click',e=>{ if(e.target===help||e.target.closest('[data-close]')) close(); });
    help.addEventListener('keydown',e=>{
      if(e.key==='Escape'){ e.stopPropagation(); close(); return; }
      if(e.key!=='Tab') return;
      const f=[...help.querySelectorAll('button:not([disabled])')].filter(x=>x.offsetParent!==null), a=f[0], z=f[f.length-1];
      if(e.shiftKey&&(document.activeElement===a||document.activeElement===dlg)){ e.preventDefault(); z.focus(); }
      else if(!e.shiftKey&&document.activeElement===z){ e.preventDefault(); a.focus(); }
    });
    let seen=true; try{ seen=localStorage.getItem(HELP_KEY)==='1'; }catch(e){}
    if(!seen){ remember(); setTimeout(()=>{ if(help.hidden) open(); },600); }
  }

  // ── first paint ──
  if(!ranked(-1).length){
    root.querySelector('.kb-bar-lv').hidden=root.querySelector('.kb-q-m').hidden=$('kbPod').hidden=$('kbSorts').hidden=$('kbList').hidden=true;
    const s=$('kbSoon'); s.hidden=false;
    s.innerHTML='<b>'+W.soon+'</b><span>首个比赛日结束后开始统计</span>'+(C.season?'<a href="'+esc(C.allTime)+'">先看历年总榜 →</a>':'');
    $('kbCount').textContent=(C.season?C.season+' 赛季':'历年总榜')+' · 0 名球员';
    return;
  }
  paintLevels(); update();
});
})();
