
(function(){
function ready(fn){ if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',fn); else fn(); }
ready(function(){
  const root=document.getElementById('cr'); if(!root) return;
  const $=id=>document.getElementById(id);
  const KEY='ts.watch.v1', HELP_KEY='ts.help.career.v1', STEP=50;
  const phone=window.matchMedia('(max-width:720px)');
  const still=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const STAR='<svg width="16" height="16" viewBox="0 0 24 24" stroke-width="1.8" aria-hidden="true"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/></svg>', CHEV='<svg class="cr-chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  const GO='<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>';
  const NEXT='<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';

  // ── dialogs: focus trap, Esc, backdrop (使用说明 and the delete confirm) ──
  const onClose={}; let from=null;
  function openModal(m){ from=document.activeElement; m.hidden=false; document.body.style.overflow='hidden'; m.querySelector('.rk-dlg').focus(); }
  function closeModal(m){ if(m.hidden) return; m.hidden=true; document.body.style.overflow=''; if(onClose[m.id]) onClose[m.id]();
    if(from&&from.isConnected&&from!==document.body) from.focus({preventScroll:true}); }
  root.querySelectorAll('.rk-modal').forEach(m=>{
    m.dataset.tour=root.dataset.tour; document.body.appendChild(m);
    m.addEventListener('click',e=>{ if(e.target===m||e.target.closest('[data-close]')) closeModal(m); });
    m.addEventListener('keydown',e=>{
      if(e.key==='Escape'){ e.stopPropagation(); closeModal(m); return; }
      if(e.key!=='Tab') return;
      const f=[...m.querySelectorAll('button:not([disabled])')].filter(x=>x.offsetParent!==null), a=f[0], z=f[f.length-1], d=document.activeElement;
      if(e.shiftKey&&(d===a||!f.includes(d))){ e.preventDefault(); z.focus(); }
      else if(!e.shiftKey&&d===z){ e.preventDefault(); a.focus(); }
    });
  });

  // ── 使用说明 (auto-advancing steps, opens once on the first visit) ──
  const help=$('rkHelp');
  (function(){
    const btn=$('rkHelpBtn'), dlg=help.querySelector('.rk-dlg'), steps=[...help.querySelectorAll('.hp-step')], bars=[...help.querySelectorAll('.hp-bar')];
    const seenIt=()=>{ try{ localStorage.setItem(HELP_KEY,'1'); }catch(e){} };
    let step=0, timer=0, left=5000, since=0;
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
    const open=()=>{ openModal(help); show(0); };
    onClose.rkHelp=()=>clearTimeout(timer);
    btn.addEventListener('click',open);
    $('rkHelpPrev').addEventListener('click',()=>show(step-1));
    $('rkHelpNext').addEventListener('click',()=>{ if(step===steps.length-1) closeModal(help); else show(step+1); });
    $('rkHelpMute').addEventListener('click',()=>{ seenIt(); closeModal(help); });
    dlg.addEventListener('pointerenter',e=>{ if(e.pointerType==='mouse'&&!bars[step].classList.contains('paused')) hold(); });
    dlg.addEventListener('pointerleave',e=>{ if(e.pointerType==='mouse'&&!help.hidden) run(left); });
    let seen=true; try{ seen=localStorage.getItem(HELP_KEY)==='1'; }catch(e){}
    // a link to a user or a shared list shows its target first
    if(!seen&&location.hash.length<2) setTimeout(()=>{ if(help.hidden){ seenIt(); open(); } },600);
  })();

  // ── data ──
  let D; try{ D=JSON.parse($('crData').textContent); }catch(e){ return; }
  if(!D.rows.length) return;
  const ALL=D.tour==='ALL', COLS=D.cols, AT={}; COLS.forEach((c,i)=>{ AT[c.k]=i; });
  const newest=ids=>ids.slice().reverse();   // the builder lists events oldest first
  const R=D.rows.map((r,i)=>({i,rank:i+1,n:r[0],low:r[0].toLowerCase(),v:r[1],T:newest(r[2]),U:newest(r[3]),W:r[4],L:r[5]}));
  const BY=new Map(R.slice().reverse().map(r=>[r.n,r]));   // a name used twice means the higher-ranked user
  const val=(r,k)=>k==='rank'?r.rank:r.v[AT[k]];
  // [text, unit]; 0 = nothing to show
  function fmt(k,v){ if(!v) return ['—','']; if(k==='rank') return ['#'+v,'']; const u=COLS[AT[k]].u;
    return u==='#'?['#'+v,'']:u==='%'?[v.toFixed(1),'%']:[String(v),u?' '+u:'']; }
  const num=(k,v,unit)=>{ const [t,u]=fmt(k,v); return esc(t)+(u&&unit!==false?'<span class="cr-u">'+u+'</span>':''); };

  // ── "我" and watch lists, shared with the ranking pages (storage throws on data: URLs) ──
  function loadS(){ try{ const v=JSON.parse(localStorage.getItem(KEY)||'null'); if(v&&Array.isArray(v.lists)) return v; }catch(e){} return {me:'',lists:[]}; }
  let S=loadS();
  const saveS=()=>{ try{ localStorage.setItem(KEY,JSON.stringify(S)); }catch(e){} };
  const inList=n=>S.lists.some(l=>l.users.includes(n));
  const tagsOf=n=>S.lists.filter(l=>l.users.includes(n)).map(l=>'★'+l.name).join(' ');
  const newId=()=>'l'+Date.now().toString(36);

  // ── state ──
  const st={q:'',f:{},sort:'rank',dir:1,fol:false,list:'*',lim:STEP,open:-1,drop:-1,edit:false,make:false};
  let shown=[];
  // re-render without losing keyboard focus: [data-fk] names the same control before and after
  function put(el,markup){
    if(el._m===markup) return; el._m=markup;
    const a=document.activeElement, k=a&&el.contains(a)?a.dataset.fk:'';
    el.innerHTML=markup;
    if(k){ const n=el.querySelector('[data-fk="'+CSS.escape(k)+'"]'); if(n) n.focus({preventScroll:true}); }
  }

  // ── search, filters, sorting ──
  const terms=q=>q.toLowerCase().split(/[,，、;；]/).map(s=>s.trim()).filter(Boolean);
  const followed=()=>{ const s=new Set(); S.lists.forEach(l=>{ if(st.list==='*'||l.id===st.list) l.users.forEach(u=>s.add(u)); }); return s; };
  const zh=new Intl.Collator('zh');
  const firstDir=k=>k==='rank'||k==='name'||k==='best'?1:-1;
  function compute(){
    // a whole name (spaces included), or any of several names
    const ts=terms(st.q), words=st.q.toLowerCase().split(/[,，、;；\s]+/).filter(Boolean);
    const hit=r=>ts.some(t=>r.low.includes(t))||words.length>1&&words.some(t=>r.low.includes(t));
    const fs=Object.keys(st.f), fol=st.fol?followed():null;
    shown=R.filter(r=>(!ts.length||hit(r))&&(!fol||fol.has(r.n)||r.n===S.me)
      &&fs.every(k=>{ const v=val(r,k), [lo,hi]=st.f[k]; return !(k==='best'&&!v)&&(lo===null||v>=lo)&&(hi===null||v<=hi); }));
    const k=st.sort, d=st.dir;
    if(k==='name') shown.sort((a,b)=>d*zh.compare(a.n,b.n)||a.i-b.i);
    else if(k==='best') shown.sort((a,b)=>{ const x=val(a,k), y=val(b,k); return x&&y?d*(x-y)||a.i-b.i:(y?1:0)-(x?1:0)||a.i-b.i; });  // never ranked: last
    else shown.sort((a,b)=>d*(val(a,k)-val(b,k))||a.i-b.i);
  }
  const dirty=()=>st.q.trim()!==''||st.fol||Object.keys(st.f).length>0;

  // ── row pieces ──
  const star=r=>'<button type="button" class="rk-star'+(inList(r.n)?' on':'')+'" data-act="star" data-i="'+r.i+'" data-fk="s'+r.i+'" aria-label="关注 '+esc(r.n)+'" aria-haspopup="dialog" aria-expanded="false">'+STAR+'</button>';
  const ME='<span class="rk-mebadge">我</span>';
  const tags=r=>{ const t=tagsOf(r.n); return t?'<span class="rk-tags" data-t="'+esc(t)+'"></span>':''; };
  const evName=e=>D.events[e][2]+' '+D.events[e][3];
  function evList(ids,none){
    return ids.length?'<ol class="cr-evs">'+ids.map(e=>{ const [t,id,y,n,lv]=D.events[e];
      return '<li>'+(ALL?'<span class="cr-tt" data-t="'+t+'" role="img" aria-label="'+t+'"></span>':'')+'<i>'+esc(y)+'</i>'
        +(id?'<a href="events/'+esc(y)+'/'+(t==='WTA'?'WS':'MS')+'_'+esc(id)+'.html" title="查看赛事战报">'+esc(n)+GO+'</a>':'<b>'+esc(n)+'</b>')
        +'<span class="cr-lv" data-lv="'+esc(lv)+'"></span></li>'; }).join('')+'</ol>':'<span class="cr-nil">'+none+'</span>';
  }
  const NOTE='<p class="cr-note">亚军 = 决赛日得分与第二名相同、但没有夺冠的用户 · 点赛事名打开该站战报</p>';
  const eye=t=>'<span class="rk-eye">'+t+'</span>';
  const titles=r=>'<div>'+eye('Titles · 冠军')+evList(r.T,'暂无冠军')+'</div>';
  const runners=r=>'<div>'+eye('Runner-up · 亚军')+evList(r.U,'暂无亚军')+'</div>';
  const tile=(k,r,label)=>'<span>'+(label||COLS[AT[k]].l)+'<b'+(val(r,k)?'':' class="cr-0"')+'>'+num(k,val(r,k))+'</b></span>';
  const tiles=(ks,r,full)=>'<div class="cr-tiles">'+ks.filter(k=>k in AT).map(k=>tile(k,r,full&&full[k])).join('')+'</div>';
  function streaks(r){
    if(ALL) return '';
    const row=(cls,label,k,txt)=>val(r,k)?'<span><b class="'+cls+'">'+label+' · '+val(r,k)+' 天</b>'+txt+'</span>':'';
    // one label per lost day: a repeated event becomes "× n"
    const lost=[]; r.L.forEach(e=>{ const z=lost[lost.length-1]; if(z&&z[0]===e) z[1]++; else lost.push([e,1]); });
    return '<div class="cr-stk">'+row('w','最长连胜','win',r.W.map(([e,d])=>esc(evName(e))+' '+d+' 天').join(' → '))
      +row('l','最长连败','lose',lost.map(([e,n])=>esc(evName(e))+(n>1?' × '+n:'')).join(' → '))+'</div>';
  }
  function links(r){
    const h='#u='+encodeURIComponent(r.n), a=(href,t)=>'<a class="cr-link" href="'+href+h+'">'+t+NEXT+'</a>';
    return ALL?['ATP','WTA'].filter(t=>r.T.concat(r.U).some(e=>D.events[e][0]===t)).map(t=>a(D.pages[t],t+' 生涯')).join(''):a(D.h2h,'H2H 对战记录');
  }
  function split(r){ const c=(ids,t)=>ids.filter(e=>D.events[e][0]===t).length;
    return ['ATP','WTA'].map(t=>t+' '+c(r.T,t)+' 冠 '+c(r.U,t)+' 亚').join(' · '); }
  function drawer(r){
    const none=!r.T.length&&!r.U.length;
    return '<div class="cr-drw'+(st.drop===r.i?' cr-in':'')+'" role="region" aria-label="'+esc(r.n)+' 的生涯明细"><div class="cr-drw-h"><div>'+eye('Career profile · '+(ALL?'ATP + WTA':D.tour))
      +'<span><b>'+esc(r.n)+'</b>'+(r.n===S.me?ME:'')+(r.T.length?'<span class="cr-tot t">'+r.T.length+' 冠</span>':'')+(r.U.length?'<span class="cr-tot">'+r.U.length+' 亚</span>':'')
      +'<span>生涯榜第 <b class="n">'+r.rank+'</b> 名'+(ALL&&!none?' · '+split(r):'')+'</span></span></div>'
      +'<span>'+links(r)+'<button type="button" class="cr-link q" data-act="open" data-i="'+r.i+'" aria-label="收起 '+esc(r.n)+' 的生涯明细">收起'+CHEV+'</button></span></div>'
      +'<div class="cr-3'+(none?' none':'')+'"><div>'+eye('Career · 生涯数据')+tiles(ALL?['no1','pts','sr','rate']:['best','no1','pts','rate','ev','sr'],r,{sr:'赛季存活率',rate:'历史存活率',ev:'周期参赛'})+streaks(r)+'</div>'
      +(none?'<div>'+titles(r)+runners(r)+'</div>':titles(r)+runners(r))+'</div>'+(none?'':NOTE)+'</div>';
  }
  function tableRow(r){
    const open=st.open===r.i;
    return '<tr class="cr-row'+(r.n===S.me?' mine':'')+(open?' open':'')+'" data-i="'+r.i+'"><td><span class="cr-rk" data-r="'+r.rank+'">'+r.rank+'</span></td>'
      +'<td><span class="cr-who">'+star(r)+'<button type="button" class="cr-nm" data-act="open" data-i="'+r.i+'" data-fk="o'+r.i+'" aria-expanded="'+open+'" title="'+esc(r.n)+'"><span>'+esc(r.n)+'</span>'+CHEV+'</button>'+(r.n===S.me?ME:'')+tags(r)+'</span></td>'
      +COLS.map((c,j)=>'<td class="'+(c.k==='t'?'b':'')+(r.v[j]?'':' cr-0')+'">'+num(c.k,r.v[j],c.u!=='站')+'</td>').join('')+'</tr>'
      +(open?'<tr class="cr-drw-r"><td colspan="'+(COLS.length+2)+'">'+drawer(r)+'</td></tr>':'');
  }
  function card(r){
    const open=st.open===r.i, k=['rank','name'].includes(st.sort)?'t':st.sort, g=(t,ks)=>'<div>'+eye(t)+tiles(ks,r)+'</div>';
    return '<article class="rk-card-row cr-card'+(r.n===S.me?' mine':'')+(open?' open':'')+'" data-i="'+r.i+'"><div class="cr-card-m"><span class="cr-rk" data-r="'+r.rank+'">'+r.rank+'</span>'
      +'<button type="button" class="cr-card-b" data-act="open" data-i="'+r.i+'" data-fk="o'+r.i+'" aria-expanded="'+open+'"><span class="n"><span class="cr-who"><b>'+esc(r.n)+'</b>'+(r.n===S.me?ME:'')+tags(r)+'</span>'
      +'<span>'+(r.T.length+' 冠 · '+r.U.length+' 亚')+('best' in AT?(val(r,'best')?' · 最佳 #'+val(r,'best'):''):' · 存活率 '+val(r,'rate').toFixed(1)+'%')+'</span></span>'
      +'<span class="v"><b>'+num(k,val(r,k))+'</b>'+COLS[AT[k]].f.replace(/数$|天数$/,'')+'</span>'+CHEV+'</button>'+star(r)+'</div>'
      +(open?'<div class="cr-more'+(st.drop===r.i?' cr-in':'')+'">'+g('周期 · 近 52 周',['ev'])+g('赛季 · '+D.season,['st','sr'])+g('历史 · 全部记录',['best','win','lose','no1','pts','rate'])
        +streaks(r)+titles(r)+runners(r)+(r.T.length||r.U.length?NOTE:'')+(links(r)?'<div class="cr-lks">'+links(r)+'</div>':'')+'</div>':'')+'</article>';
  }

  // ── painting ──
  function paintRows(){
    const list=shown.slice(0,st.lim), ph=phone.matches;
    put($('crRows'),ph?'':list.map(tableRow).join(''));
    put($('crCards'),ph?list.map(card).join(''):'');
    st.drop=-1;
    $('crShown').textContent=shown.length;
    const rest=shown.length-list.length; $('crMore').hidden=!rest; $('crMore').textContent='再显示 '+Math.min(STEP,rest)+(ph?' 人':' 行');
    paintNone();
  }
  function paintNone(){
    const q=st.q.trim(), nf=Object.keys(st.f).length, b=(a,t)=>'<button type="button" class="cr-link" data-act="'+a+'">'+t+'</button>';
    let h='';
    if(st.fol&&!q&&!nf&&!shown.some(r=>r.n!==S.me)) h=(followed().size?'列表里的人还没有'+(ALL?'':' '+D.tour+' ')+'生涯记录':(S.lists.length&&st.list!=='*'?'这个列表还是空的':'还没有关注任何人')+' · 点用户名旁的 '+STAR+' 加入关注列表')+b('fol','显示全部');
    else if(!shown.length) h=q&&!nf&&!st.fol?'没有找到包含「'+esc(q)+'」的用户'+b('reset','清除搜索'):'没有符合筛选条件的用户'+b('reset','清除筛选');
    $('crNone').hidden=!h; put($('crNone'),h);
  }
  function paintHead(){
    root.querySelectorAll('.cr-th th').forEach(th=>{ const on=th.dataset.c===st.sort;
      th.setAttribute('aria-sort',on?(st.dir>0?'ascending':'descending'):'none'); th.querySelector('span').textContent=on?(st.dir>0?'↑':'↓'):'↕'; });
    root.querySelectorAll('.cr-fbtn').forEach(b=>{ const f=st.f[b.dataset.v]; b.classList.toggle('on',!!f); b.firstElementChild.textContent=!f?'全部':f[0]===null?'≤ '+f[1]:f[1]===null?'≥ '+f[0]:f[0]+'~'+f[1]; });
    root.querySelectorAll('[data-q]').forEach(i=>{ if(i!==document.activeElement) i.value=st.q; });
    root.querySelector('.cr-fq').classList.toggle('on',!!st.q.trim());
    root.querySelector('.cr-reset').hidden=!dirty();
    $('crFol').setAttribute('aria-pressed',String(st.fol)); $('crSort').value=st.sort==='name'?'rank':st.sort;
  }
  function paintLists(){
    const cur=S.lists.find(l=>l.id===st.list); if(!cur) st.list='*';
    $('crLists').hidden=!st.fol; if(!st.fol) return;
    const all=new Set(S.lists.flatMap(l=>l.users));
    put($('crLists'),[['*','全部关注',all.size]].concat(S.lists.map(l=>[l.id,l.name,l.users.length])).map(([id,n,c])=>
        '<button type="button" class="rk-tab" data-act="list" data-v="'+esc(id)+'" data-fk="l'+esc(id)+'" aria-pressed="'+(st.list===id)+'">'+esc(n)+'<span class="n">'+c+'</span></button>').join('')
      +(st.make?'<form data-form="make"><input class="rk-input" name="n" aria-label="新列表名" placeholder="列表名"><button type="submit" class="rk-btn rk-btn-sm rk-btn-pri">创建</button><button type="button" class="rk-btn-text" data-act="make">取消</button></form>'
        :'<button type="button" class="rk-tab rk-tab-new" data-act="make" data-fk="make">+ 新建列表</button>')
      +(cur?'<form data-form="name"><input class="rk-input" name="n" aria-label="列表名称" value="'+esc(cur.name)+'"><button type="submit" class="rk-btn rk-btn-sm">改名</button><button type="button" class="rk-btn-text bad" data-act="del">删除列表</button></form>':''));
  }
  let sug=null;
  function paintMe(){
    const box=$('crMe'), r=BY.get(S.me), set=!r||st.edit;
    box.classList.toggle('set',set);
    const m=set?eye('My career')+'|'+(S.me||'')+'|'+st.edit:'';
    if(!set){
      const s=(k,l,wide)=>'<span class="cr-stat'+(wide?' wide':'')+'">'+l+'<b'+(val(r,k)?'':' class="cr-0"')+'>'+num(k,val(r,k))+'</b></span>';
      const cells=s('rank','生涯排名')+s('t','历史冠军')+s('ru','历史亚军')+(ALL?s('pts','最高得分'):s('best','最佳排名'))+s('sr','赛季存活率',1);
      put(box,'<div class="cr-me-on" style="--n:5"><span class="cr-me-who">'+eye('My career')+'<span><b title="'+esc(r.n)+'">'+esc(r.n)+'</b>'+ME+'</span></span>'+cells
        +'<span class="cr-me-act"><button type="button" class="rk-btn rk-btn-pri" data-act="mine"><span class="cr-w">查看</span>我的生涯</button><button type="button" class="rk-btn-text" data-act="edit" data-fk="edit">更换<span class="cr-w">用户名</span></button></span></div>');
      sug=null; return;
    }
    if(box._set===m&&sug) return;
    box._set=m; box._m=null;
    box.innerHTML='<div class="cr-me-set">'+eye('My career')+'<label for="crMeIn">'+(S.me&&!r?esc(S.me)+' 还没有'+(ALL?'':' '+D.tour+' ')+'生涯记录，可换一个用户名':'设置“我”，置顶显示你的生涯数据')+'</label>'
      +'<div class="rk-me-row"><input id="crMeIn" class="rk-input" autocomplete="off" placeholder="你的用户名"><button type="button" class="rk-btn rk-btn-pri" data-act="setme">设为我</button>'
      +(st.edit?'<button type="button" class="rk-btn-text" data-act="edit">取消</button>':'')+'<div class="rk-pop rk-sug" id="crMeSug" role="listbox" aria-label="用户名建议" hidden></div></div></div>';
    const inp=$('crMeIn'), names=R.map(x=>x.n);
    sug=tsSuggest(inp,$('crMeSug'),{match:q=>({opts:tsMatch(names,q).opts,note:'找不到包含「'+inp.value.trim()+'」的用户'}),
      meta:n=>'#'+BY.get(n).rank, pick:setMe, host:box});
  }
  function setMe(n){
    const inp=$('crMeIn');
    if(!BY.has(n)){ inp.setCustomValidity(n?'找不到这个用户名':'请输入用户名'); inp.reportValidity(); return; }
    S.me=n; st.edit=false; changed(); const b=root.querySelector('[data-act="mine"]'); if(b) b.focus({preventScroll:true});
  }
  function update(){ closeFlt(); compute(); paintHead(); paintLists(); paintRows(); }
  function refine(){ st.lim=STEP; compute(); paintHead(); paintRows(); }
  function changed(){ saveS(); paintMe(); compute(); paintLists(); paintHead(); paintRows(); }

  // open a user's profile and bring it into view; filters that hide the row are cleared
  function goTo(r){
    if(!shown.includes(r)) Object.assign(st,{q:'',f:{},fol:false});
    st.open=r.i; st.drop=r.i; compute(); st.lim=Math.max(st.lim,Math.ceil((shown.indexOf(r)+1)/STEP)*STEP);
    paintHead(); paintLists(); paintRows();
    const el=root.querySelector(':is(.cr-row,.cr-card)[data-i="'+r.i+'"]'); if(!el) return;
    const wrap=root.querySelector('.cr-wrap'), head=phone.matches?0:root.querySelector('thead').offsetHeight, how=still()||Math.abs(el.getBoundingClientRect().top)>2*window.innerHeight?'auto':'smooth';
    if(wrap.scrollHeight>wrap.clientHeight+1&&!phone.matches){ wrap.scrollTop=el.offsetTop-head-8; wrap.scrollIntoView({block:'start',behavior:how}); }
    else window.scrollTo({top:window.scrollY+el.getBoundingClientRect().top-head-12,behavior:how});
  }

  // ── column range popover (fixed: follows its button while the page scrolls) ──
  let flt=null;
  function placeFlt(){ if(!flt) return; const r=flt.btn.getBoundingClientRect(); flt.el.style.top=r.bottom+6+'px';
    flt.el.style.left=Math.max(12,Math.min(r.left,document.documentElement.clientWidth-248))+'px'; }
  function closeFlt(focus){ if(!flt) return; const b=flt.btn; flt.el.remove(); flt=null; b.setAttribute('aria-expanded','false'); if(focus) b.focus({preventScroll:true}); }
  function openFlt(btn){
    const k=btn.dataset.v, c=COLS[AT[k]]||{f:'生涯排名',u:''}, vs=R.map(r=>val(r,k)).filter(v=>k!=='best'||v), el=document.createElement('div');
    const lo=vs.reduce((a,b)=>Math.min(a,b),Infinity), hi=vs.reduce((a,b)=>Math.max(a,b),0), cur=st.f[k]||[null,null];
    el.className='rk-pop rk-picker cr-fpop'; el.setAttribute('role','dialog'); el.setAttribute('aria-label','筛选'+c.f);
    el.innerHTML='<span class="rk-eye rk-pop-eye">'+c.f+(c.u==='%'?'（%）':'')+' · Range</span><div class="cr-rg">'+[lo===Infinity?0:lo,hi].map((v,i)=>
      '<input class="rk-input" type="number" step="any" inputmode="decimal" placeholder="'+v+'" value="'+(cur[i]===null?'':cur[i])+'" aria-label="'+(i?'最大值':'最小值')+'">').join('<span>~</span>')
      +'</div><div class="rk-pop-ft"><button type="button" class="rk-btn-text" data-clear>清除</button><button type="button" class="rk-btn rk-btn-pri" data-done>完成</button></div>';
    el.addEventListener('input',()=>{ const v=[...el.querySelectorAll('input')].map(x=>x.value===''||isNaN(x.valueAsNumber)?null:x.valueAsNumber);
      if(v[0]===null&&v[1]===null) delete st.f[k]; else st.f[k]=v; refine(); });
    el.addEventListener('click',e=>{ if(e.target.closest('[data-clear]')){ delete st.f[k]; refine(); closeFlt(true); } else if(e.target.closest('[data-done]')) closeFlt(true); });
    el.addEventListener('keydown',e=>{ if(e.key==='Escape'||e.key==='Enter'&&e.target.tagName==='INPUT'){ e.preventDefault(); e.stopPropagation(); closeFlt(true); } });
    document.body.appendChild(el); btn.setAttribute('aria-expanded','true'); flt={el,btn}; placeFlt(); el.querySelector('input').focus({preventScroll:true});
  }
  window.addEventListener('scroll',placeFlt,{capture:true,passive:true});

  // ── ☆ menu (same lists and markup as the ranking pages) ──
  const picker=$('rkPicker'); let starI=-1;
  document.body.appendChild(picker);
  function openStar(btn){
    const i=Number(btn.dataset.i); if(starI===i&&!picker.hidden){ closeStar(true); return; }
    closeStar(); closeFlt(); starI=i; drawStar(); picker.hidden=false; btn.setAttribute('aria-expanded','true');
    const r=btn.getBoundingClientRect(), ph=phone.matches; picker.classList.toggle('cr-low',ph);
    picker.style.left=ph?'':Math.max(12,Math.min(window.scrollX+r.left,window.scrollX+document.documentElement.clientWidth-244))+'px';
    picker.style.top=ph?'':window.scrollY+r.bottom+6+'px';
    picker.querySelector('button').focus({preventScroll:true});
  }
  function closeStar(focus){ if(picker.hidden) return; picker.hidden=true; root.querySelectorAll('.rk-star[aria-expanded="true"]').forEach(b=>b.setAttribute('aria-expanded','false'));
    const b=focus&&root.querySelector('.rk-star[data-i="'+starI+'"]'); if(b) b.focus({preventScroll:true}); starI=-1; }
  function drawStar(){
    const n=R[starI].n;
    picker.innerHTML='<span class="rk-eye rk-pop-eye">Add to list · '+esc(n)+'</span>'
      +S.lists.map(l=>'<button type="button" class="rk-opt" data-l="'+esc(l.id)+'" aria-pressed="'+l.users.includes(n)+'"><span class="rk-box" aria-hidden="true"></span><span class="rk-opt-l">'+esc(l.name)+'</span></button>').join('')
      +'<form class="rk-pick-new"><input class="rk-input" name="n" placeholder="新建列表名" aria-label="新建列表名"><button type="submit" class="rk-btn rk-btn-sm">新建</button></form>'
      +'<button type="button" class="rk-pick-act rk-pick-me" data-me="1">'+(S.me===n?'取消设为“我”':'设为“我”')+'</button>';
  }
  picker.addEventListener('click',e=>{ const b=e.target.closest('button'); if(!b) return; const n=R[starI].n;
    if(b.dataset.l){ const l=S.lists.find(x=>x.id===b.dataset.l), i=l.users.indexOf(n); i<0?l.users.push(n):l.users.splice(i,1); changed(); drawStar(); picker.querySelector('[data-l="'+CSS.escape(l.id)+'"]').focus(); }
    else if(b.dataset.me){ S.me=S.me===n?'':n; st.edit=false; changed(); closeStar(true); } });
  picker.addEventListener('submit',e=>{ e.preventDefault(); const v=e.target.n.value.trim(); if(!v) return;
    S.lists.push({id:newId(),name:v,users:[R[starI].n]}); changed(); drawStar(); picker.querySelector('button').focus(); });
  picker.addEventListener('keydown',e=>{ if(e.key==='Escape'){ e.stopPropagation(); closeStar(true); } });
  window.addEventListener('resize',()=>{ placeFlt(); if(!phone.matches) closeStar(); });

  // ── delete confirm (window.confirm is blocked in embedded browsers) ──
  const ask=$('rkAsk'); let askFn=null;
  ask.addEventListener('click',e=>{ if(!e.target.closest('[data-v="1"]')) return; closeModal(ask); if(askFn) askFn(); askFn=null; });

  // ── share link (#w=, readable by every page with watch lists) ──
  const b64e=s=>btoa(unescape(encodeURIComponent(s))), b64d=s=>decodeURIComponent(escape(atob(s)));
  function share(){
    const out=$('crShareLbl'), say=t=>{ out.textContent=t; clearTimeout(out._t); out._t=setTimeout(()=>{ out.textContent='复制分享链接'; },1600); };
    if(!S.lists.length){ say('先新建一个列表'); return; }
    const url=location.href.split('#')[0]+'#w='+encodeURIComponent(b64e(JSON.stringify(S.lists.map(l=>({n:l.name,u:l.users})))));
    const old=()=>{ const t=document.createElement('textarea'); t.value=url; t.style.cssText='position:fixed;opacity:0'; document.body.appendChild(t); t.select(); let ok=false; try{ ok=document.execCommand('copy'); }catch(e){} t.remove(); say(ok?'已复制链接':'复制失败'); };
    try{ navigator.clipboard.writeText(url).then(()=>say('已复制链接'),old); }catch(e){ old(); }
  }
  function readShare(code){
    let data; try{ data=JSON.parse(b64d(decodeURIComponent(code))); }catch(e){ return; }
    if(!Array.isArray(data)||!data.length) return;
    const box=$('crShareIn'); box.hidden=false;
    box.innerHTML='<span>收到分享的关注列表 · <b>'+data.length+'</b> 个（'+esc(data.map(d=>d.n).join('、'))+'）</span><button type="button" class="rk-btn rk-btn-sm rk-btn-pri" data-a="merge">合并到我的列表</button><button type="button" class="rk-btn rk-btn-sm" data-a="replace">替换</button><button type="button" class="rk-btn-text" data-a="no">忽略</button>';
    box.addEventListener('click',e=>{ const a=e.target.dataset.a; if(!a) return;
      const inc=data.map((d,i)=>({id:newId()+i,name:String(d.n||'分享列表'),users:(d.u||[]).map(String)}));
      if(a==='replace') S.lists=inc;
      if(a==='merge') inc.forEach(x=>{ const same=S.lists.find(l=>l.name===x.name); if(same) x.users.forEach(u=>{ if(!same.users.includes(u)) same.users.push(u); }); else S.lists.push(x); });
      box.hidden=true; try{ history.replaceState(null,'',location.pathname+location.search); }catch(err){}
      if(a!=='no'){ st.fol=true; changed(); } });
  }

  // ── actions ──
  const ACT={
    sort:b=>{ const k=b.dataset.v; st.dir=st.sort===k?-st.dir:firstDir(k); st.sort=k; st.lim=STEP; update(); },
    flt:b=>{ if(flt&&flt.btn===b) closeFlt(true); else { closeFlt(); openFlt(b); } },
    fol:()=>{ st.fol=!st.fol; st.make=false; st.lim=STEP; update(); $('crFol').focus({preventScroll:true}); },
    list:b=>{ st.list=b.dataset.v; st.lim=STEP; update(); },
    make:()=>{ st.make=!st.make; paintLists(); const i=$('crLists').querySelector(st.make?'[data-form="make"] input':'[data-fk="make"]'); if(i) i.focus(); },
    del:()=>{ const cur=S.lists.find(l=>l.id===st.list); if(!cur) return;
      $('rkAskT').textContent='删除列表「'+cur.name+'」？'; $('rkAskD').textContent='列表里的 '+cur.users.length+' 人只会从这个列表移出，其他列表不受影响。'; $('rkAskOk').textContent='删除列表';
      askFn=()=>{ S.lists=S.lists.filter(l=>l!==cur); st.list='*'; changed(); $('crFol').focus({preventScroll:true}); };
      openModal(ask); ask.querySelector('[data-v="0"]').focus(); },
    star:openStar, share,
    open:b=>{ const i=Number(b.dataset.i), on=st.open!==i; st.open=on?i:-1; st.drop=on?i:-1; paintRows(); if(!on){ const n=root.querySelector('[data-fk="o'+i+'"]'); if(n) n.focus({preventScroll:true}); } },
    more:()=>{ st.lim+=STEP; paintRows(); },
    reset:()=>{ Object.assign(st,{q:'',f:{},fol:false,lim:STEP}); root.querySelectorAll('[data-q]').forEach(i=>{ i.value=''; }); update(); },
    mine:()=>goTo(BY.get(S.me)),
    edit:()=>{ st.edit=!st.edit; paintMe(); if(st.edit) $('crMeIn').focus(); },
    setme:()=>setMe(sug.current()||$('crMeIn').value.trim())
  };
  root.addEventListener('click',e=>{
    const b=e.target.closest('[data-act]');
    if(b){ ACT[b.dataset.act](b); return; }
    const row=e.target.closest('.cr-row'); if(row&&!String(window.getSelection())) ACT.open(row);
  });
  root.addEventListener('input',e=>{ if(e.target.dataset.q===undefined) return; st.q=e.target.value; refine(); });
  $('crSort').addEventListener('change',e=>{ st.sort=e.target.value; st.dir=firstDir(st.sort); st.lim=STEP; update(); });
  root.addEventListener('submit',e=>{ e.preventDefault(); const f=e.target.dataset.form, v=e.target.n.value.trim(); if(!f||!v) return;
    if(f==='make'){ const id=newId(); S.lists.push({id,name:v,users:[]}); st.list=id; st.make=false; } else S.lists.find(l=>l.id===st.list).name=v;
    changed(); });
  // pressing outside closes whatever is open
  document.addEventListener('pointerdown',e=>{
    if(flt&&!flt.el.contains(e.target)&&!flt.btn.contains(e.target)) closeFlt();
    if(!picker.hidden&&!picker.contains(e.target)&&!e.target.closest('.rk-star')) closeStar();
  });
  document.addEventListener('keydown',e=>{ if(e.key!=='Escape'||!help.hidden||!ask.hidden) return;
    if(flt) closeFlt(true); else if(st.open>=0&&!e.target.closest('input')){ const b=root.querySelector('[data-fk="o'+st.open+'"]'); if(b) ACT.open(b); } });
  phone.addEventListener('change',()=>{ closeFlt(); closeStar(); paintRows(); });
  window.addEventListener('storage',e=>{ if(e.key===KEY){ S=loadS(); paintMe(); update(); } });

  // ── start: #watch, #u=<name>, #w=<shared lists> ──
  paintMe();
  function readHash(){
    const h=location.hash;
    if(h==='#watch'&&S.lists.some(l=>l.users.length)) st.fol=true;
    update();
    const u=/^#u=(.+)$/.exec(h), w=/^#w=(.+)$/.exec(h);
    if(w) readShare(w[1]);
    if(u){ let n=''; try{ n=decodeURIComponent(u[1]); }catch(e){} if(BY.has(n)) goTo(BY.get(n)); }
  }
  readHash();
  window.addEventListener('hashchange',readHash);
});
})();
