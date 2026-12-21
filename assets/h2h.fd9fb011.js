
(function(){
function ready(fn){ if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',fn); else fn(); }
ready(function(){
  const root=document.getElementById('h2'); if(!root) return;
  const $=id=>document.getElementById(id);
  let C; try{ C=JSON.parse($('h2Cfg').textContent); }catch(e){ return; }
  const T=C.tours, ALL=T.length>1, LV=C.levels, SF={h:'硬地',c:'红土',g:'草地'};
  const KEY='ts.watch.v1', RECENT_KEY='ts.h2h.recent.v1', HELP_KEY='ts.help.h2h.v1';
  const STEP=50, TOP=5, MAX_OPEN=200, OPTS=60, LINK_NAMES=60;
  const phone=window.matchMedia('(max-width:720px)');
  const still=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const STAR='<svg width="16" height="16" viewBox="0 0 24 24" stroke-width="1.8" aria-hidden="true"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/></svg>', SEARCH='<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>', CHEV='<svg class="h2-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  const CLOSE='<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const CHECK='<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>';
  const collator=new Intl.Collator('zh');
  // re-render without losing keyboard focus: [data-fk] names the same control before and after
  function put(el,markup){
    if(el._m===markup) return; el._m=markup;   // unchanged: no re-render, so nothing flickers
    const a=document.activeElement, k=a&&el.contains(a)&&a.dataset?a.dataset.fk:'';
    el.innerHTML=markup;
    if(k){ const n=el.querySelector('[data-fk="'+CSS.escape(k)+'"]'); if(n) n.focus({preventScroll:true}); }
  }

  // ── "我" and watch lists, shared with the ranking pages (storage throws on data: URLs) ──
  function loadS(){ try{ const v=JSON.parse(localStorage.getItem(KEY)||'null'); if(v&&Array.isArray(v.lists)) return v; }catch(e){} return {me:'',lists:[]}; }
  let S=loadS();
  const saveS=()=>{ try{ localStorage.setItem(KEY,JSON.stringify(S)); }catch(e){} };
  const tagsOf=name=>S.lists.filter(l=>l.users.includes(name)).map(l=>'★'+l.name).join(' ');
  const inList=name=>S.lists.some(l=>l.users.includes(name));
  let recent={u:[],p:[]};
  try{ const v=JSON.parse(localStorage.getItem(RECENT_KEY)||'null'); if(v&&Array.isArray(v.u)&&Array.isArray(v.p)) recent=v; }catch(e){}
  function remember(k,id){
    const n=k==='u'?UN[id]:PN[id]+'@'+PT[id];
    recent[k]=[n].concat(recent[k].filter(x=>x!==n)).slice(0,8);
    try{ localStorage.setItem(RECENT_KEY,JSON.stringify(recent)); }catch(e){}
  }

  // ── data ──
  // rows are columns of numbers, newest first: user, player, event, day, 1 = the player won
  let N=0, U, P, E, D, W;
  let UN=[], UID=new Map(), UORD=[], RK={}, PN=[], PT=[], PID=new Map(), EV=[], PORD, EORD, ELBL=[], ready_=false;
  const b36=(s,i)=>{ const c=s.charCodeAt(i); return c<58?c-48:c-87; };
  function decode(packs){
    UN=[]; UID=new Map(); PN=[]; PT=[]; PID=new Map(); EV=[]; RK={};
    N=T.reduce((a,t)=>a+packs[t].n,0);
    const u=new Uint16Array(N), p=new Uint16Array(N), e=new Uint16Array(N), d=new Uint8Array(N), w=new Uint8Array(N);
    let n=0;
    T.forEach(t=>{
      const k=packs[t], p0=PN.length, e0=EV.length;
      const ids=k.users.map(name=>{ if(!UID.has(name)){ UID.set(name,UN.length); UN.push(name); } return UID.get(name); });
      RK[t]={}; ids.forEach((id,i)=>{ if(k.ranks[i]) RK[t][id]=k.ranks[i]; });
      k.players.forEach(name=>{ PID.set(name+'@'+t,PN.length); PN.push(name); PT.push(t); });
      k.events.forEach(v=>EV.push({t,y:v[0],dt:v[1],city:v[2],lv:v[3],sf:v[4],id:v[5],rd:v[6],rounds:k.rounds}));
      // "eed" then one "pp" per day, closed by "-" (lost, out) or "+"
      k.picks.forEach((s,i)=>{
        for(let j=0;j<s.length;j++){
          const ev=e0+b36(s,j)*36+b36(s,j+1); let day=b36(s,j+2), c=s.charCodeAt(j+=3);
          for(;c!==43&&c!==45;c=s.charCodeAt(j+=2)){ u[n]=ids[i]; p[n]=p0+b36(s,j)*36+b36(s,j+1); e[n]=ev; d[n]=day++; w[n++]=1; }
          if(c===45) w[n-1]=0;
        }
      });
    });
    UORD=UN.map((_,i)=>i).sort((a,b)=>(bestRank(a)||1e6)-(bestRank(b)||1e6)||a-b);
    // newest first: event date, then day, wins before losses (counting sort, 166k rows in a few ms)
    const order=EV.map((_,i)=>i).sort((a,b)=>EV[a].dt<EV[b].dt?1:EV[a].dt>EV[b].dt?-1:a-b), at=new Uint16Array(EV.length);
    order.forEach((ev,i)=>{ at[ev]=i; });
    const slot=i=>(at[e[i]]<<5)|(Math.max(0,15-d[i])<<1)|(1-w[i]), start=new Uint32Array((EV.length<<5)+1);
    for(let i=0;i<N;i++) start[slot(i)+1]++;
    for(let i=1;i<start.length;i++) start[i]+=start[i-1];
    U=new Uint16Array(N); P=new Uint16Array(N); E=new Uint16Array(N); D=new Uint8Array(N); W=new Uint8Array(N);
    for(let i=0;i<N;i++){ const to=start[slot(i)]++; U[to]=u[i]; P[to]=p[i]; E[to]=e[i]; D[to]=d[i]; W[to]=w[i]; }
    // alphabetical positions, so name columns sort as numbers
    const rankBy=(n,cmp)=>{ const out=new Uint16Array(n); Array.from({length:n},(_,i)=>i).sort(cmp).forEach((x,i)=>{ out[x]=i; }); return out; };
    PORD=rankBy(PN.length,(a,b)=>collator.compare(PN[a],PN[b]));
    ELBL=[]; const seen=new Map();   // events with the same label ("2026 罗马" in both tours) filter as one
    order.forEach(i=>{ const v=EV[i]; v.label=v.y+' '+v.city; if(!seen.has(v.label)){ seen.set(v.label,ELBL.length); ELBL.push(v.label); } v.lb=seen.get(v.label); });
    EORD=rankBy(ELBL.length,(a,b)=>collator.compare(ELBL[a],ELBL[b]));
    UALPHA=null; ready_=true;
  }
  let UALPHA=null;
  const uAlpha=()=>UALPHA||(UALPHA=(()=>{ const o=new Uint16Array(UN.length); UN.map((_,i)=>i).sort((a,b)=>collator.compare(UN[a],UN[b])).forEach((x,i)=>{ o[x]=i; }); return o; })());

  const bestRank=u=>Math.min(...T.map(t=>RK[t][u]||Infinity))===Infinity?0:Math.min(...T.map(t=>RK[t][u]||Infinity));
  // on the 联合 page a user has two ranks: use the selected players' tour, else the better one
  function rankOf(u){ const t=X&&X.tour; return t?RK[t][u]||0:bestRank(u); }
  function rankText(u){
    if(!ALL) return RK[T[0]][u]?'#'+RK[T[0]][u]:'';
    return T.filter(t=>RK[t][u]).map(t=>t+' #'+RK[t][u]).join(' · ');
  }
  const day=i=>'Day '+D[i];
  const round=i=>{ const v=EV[E[i]], c=v.rd[D[i]-1]; return c?v.rounds[c]:''; };
  const dayRound=i=>day(i)+(round(i)?' · '+round(i):'');
  const date=i=>{ const m=EV[E[i]].dt; return Number(m.slice(5,7))+'/'+Number(m.slice(8)); };
  const lvName=(l,t)=>l<0?'':(/^\d/.test(LV[l])&&t?t:'')+LV[l];

  // ── state ──
  // u / p / s = selected users, players, seasons; f = column filters; the rest is how the list is shown
  const FRESH=()=>({view:'',lv:[],sf:[],sort:'',dir:-1,f:{},open:'',all:false,lim:STEP});
  const st=Object.assign({u:[],p:[],s:[],fol:false,panel:false,spread:{},multi:{u:false,p:false},note:''},FRESH());
  let X=null;   // what the selection resolves to, see select()

  const flags=(n,ids)=>{ const f=new Uint8Array(n); ids.forEach(i=>{ f[i]=1; }); return f; };
  const seasonFlags=()=>Uint8Array.from(EV,v=>!st.s.length||st.s.includes(v.y)?1:0);
  function pickRows(us,ps,se){
    const fu=us.length?flags(UN.length,us):null, fp=ps.length?flags(PN.length,ps):null, out=new Uint32Array(N); let n=0;
    for(let i=0;i<N;i++) if((!fu||fu[U[i]])&&(!fp||fp[P[i]])&&se[E[i]]) out[n++]=i;
    return out.subarray(0,n);
  }
  function agg(rows){
    const ys=new Set(), es=new Set(); let w=0, run=0, best=0;
    for(let j=rows.length-1;j>=0;j--){ const i=rows[j]; ys.add(EV[E[i]].y); es.add(E[i]); if(W[i]){ w++; run++; if(run>best) best=run; } else run=0; }
    let cur=0; while(cur<rows.length&&W[rows[cur]]===W[rows[0]]) cur++;
    return {n:rows.length,w,l:rows.length-w,best,cur,events:es.size,first:rows[rows.length-1],last:rows[0]};
  }
  function group(rows,col){
    const at=new Int32Array(col===U?UN.length:PN.length).fill(-1), out=[];
    for(let j=rows.length-1;j>=0;j--){
      const i=rows[j], k=col[i]; let g=at[k]<0?null:out[at[k]];
      if(!g){ at[k]=out.length; out.push(g={k,n:0,w:0,l:0,run:0,best:0,last:i}); }
      g.n++; g.last=i; if(W[i]){ g.w++; if(++g.run>g.best) g.best=g.run; } else { g.l++; g.run=0; }
    }
    out.forEach(g=>{ g.rate=g.w/g.n*100; });
    return out;
  }
  const wlKey=g=>g.w*1000-g.l;
  function select(){
    const tours=new Set(st.p.map(i=>PT[i]));
    X={mode:st.u.length&&st.p.length?'pair':st.u.length?'user':st.p.length?'player':'none', tour:!ALL?T[0]:tours.size===1?[...tours][0]:''};
    X.rows=X.mode==='none'?new Uint32Array(0):pickRows(st.u,st.p,seasonFlags());
    X.a=agg(X.rows);
    // one side open (or several names on it): the list groups by that side
    X.by=X.mode==='user'?'p':X.mode==='player'?'u':st.p.length>1?'p':st.u.length>1?'u':'';
    X.groups=X.by?group(X.rows,X.by==='u'?U:P):[];
  }
  const nameOf=(k,id)=>k==='u'?UN[id]:PN[id];
  const view=()=>X.by?st.view||'group':'rec';
  const canFol=()=>X.by==='u';
  const fresh=()=>{ closeFlt(); Object.assign(st,FRESH()); };
  // push = a drill-down the browser's back button should undo
  function setSel(o,push){ Object.assign(st,o); st.note=''; fresh(); update(); writeHash(push); }

  // ── link: #u=name,name&p=name&s=2026 ("*" = everyone, "@WTA" when both tours share a name) ──
  const pKey=id=>PN[id]+(ALL&&T.every(t=>PID.has(PN[id]+'@'+t))?'@'+PT[id]:'');
  const tooMany=()=>[['u',UN],['p',PN]].some(([k,n])=>st[k].length>LINK_NAMES&&st[k].length<n.length);
  function hashOf(){
    const part=(k,all,name)=>st[k].length?k+'='+(st[k].length===all.length?'*':st[k].map(i=>encodeURIComponent(name(i))).join(',')):'';
    const h=tooMany()?'':[part('u',UN,i=>UN[i]),part('p',PN,pKey),st.s.length?'s='+st.s.join(','):''].filter(Boolean).join('&');
    return h?'#'+h:'';
  }
  function writeHash(push){
    const h=hashOf();
    try{ history[push?'pushState':'replaceState'](null,'',location.pathname+location.search+h); }catch(e){}
    document.querySelectorAll('.hd-seg a').forEach(a=>{ a.href=a.getAttribute('href').split('#')[0]+h; });
  }
  const findP=n=>{ const m=/^(.*)@(ATP|WTA)$/.exec(n); if(m) return PID.get(n); const t=T.find(t=>PID.has(n+'@'+t)); return t&&PID.get(n+'@'+t); };
  function readHash(){
    const q={}, miss=[];
    location.hash.slice(1).split('&').forEach(x=>{ const i=x.indexOf('='); if(i>0) q[x.slice(0,i)]=x.slice(i+1); });
    const ids=(v,all,find)=>{
      if(!v) return []; if(v==='*') return all.map((_,i)=>i);
      const out=[]; v.split(',').forEach(x=>{ let n=x; try{ n=decodeURIComponent(x); }catch(e){}
        // some chat apps encode the commas too
        (find(n)===undefined&&n.includes(',')?n.split(','):[n]).forEach(m=>{ const id=find(m); if(id===undefined) miss.push(m.replace(/@(ATP|WTA)$/,'')); else if(!out.includes(id)) out.push(id); }); });
      return out;
    };
    st.u=ids(q.u,UN,n=>UID.get(n)); st.p=ids(q.p,PN,findP);
    st.s=(q.s||'').split(/,|%2C/).map(Number).filter(y=>C.seasons.includes(y));
    st.note=miss.length?'<b>'+(ALL?'':T[0]+' ')+'记录里没有“'+esc(miss.slice(0,3).join('、'))+'”</b><span>名字可能改过，或只出现在另一个巡回赛</span>':'';
  }

  // ── small markup ──
  const ME='<span class="rk-mebadge">我</span>';
  const tourChip=t=>'<i class="h2-tour" data-t="'+t+'"></i>';
  const wl=(w,l)=>'<span class="h2-wl"><b>'+w+'</b>-<i>'+l+'</i></span>';
  const res=i=>'<span class="h2-res '+(W[i]?'w">胜':'l">负')+'</span>';
  const star=u=>'<button type="button" class="rk-star'+(inList(UN[u])?' on':'')+'" data-act="star" data-u="'+u+'" data-fk="star'+u+'" aria-label="关注 '+esc(UN[u])+'" aria-haspopup="dialog" aria-expanded="false">'+STAR+'</button>';
  const tags=u=>{ const t=tagsOf(UN[u]); return t?'<span class="rk-tags" data-t="'+esc(t)+'"></span>':''; };
  const isMe=u=>!!S.me&&UN[u]===S.me;
  function evCell(i,cover){
    const v=EV[E[i]], lv=lvName(v.lv,v.t);
    return '<span class="h2-ev">'+(v.id?'<a'+(cover?' class="h2-cover"':'')+' href="events/'+v.y+'/'+(v.t==='WTA'?'WS':'MS')+'_'+esc(v.id)+'.html" title="查看赛事战报">'+esc(v.label)+'</a>':'<b>'+esc(v.label)+'</b>')
      +(lv?'<span class="h2-lv" data-sf="'+v.sf+'">'+esc(lv)+'</span>':'')+'</span>';
  }
  const chip=(act,v,label,on,n)=>'<button type="button" class="rk-chip" data-act="'+act+'" data-v="'+esc(v)+'" data-fk="'+act+esc(v)+'" aria-pressed="'+on+'">'+esc(label)+(n===undefined?'':'<span class="n">'+n+'</span>')+'</button>';

  // ── selection card ──
  function paintFields(){
    ['u','p'].forEach(k=>{
      const ids=st[k], many=ids.length>3, box=$('h2Sel-'+k);
      const one=id=>'<span class="rk-selchip">'+esc(nameOf(k,id))+'<button type="button" data-act="rm" data-k="'+k+'" data-v="'+id+'" data-fk="rm'+k+id+'" aria-label="移除 '+esc(nameOf(k,id))+'">'+CLOSE+'</button></span>';
      let h='';
      if(many) h='<span class="rk-selchip"><button type="button" class="h2-all" data-act="spread" data-k="'+k+'" data-fk="spread'+k+'" aria-expanded="'+!!st.spread[k]+'" title="'+esc(ids.slice(0,8).map(i=>nameOf(k,i)).join('、')+(ids.length>8?'…':''))+'">已选 '+ids.length+(k==='u'?' 位用户':' 名球员')+CHEV+'</button>'
        +'<button type="button" data-act="rmall" data-k="'+k+'" aria-label="清空已选'+(k==='u'?'用户':'球员')+'">'+CLOSE+'</button></span>';
      if(!many||st.spread[k]) h+=many?'<span class="h2-spread">'+ids.slice(0,200).map(one).join('')+(ids.length>200?'<span class="h2-dim">等 '+(ids.length-200)+' 个</span>':'')+'</span>':ids.map(one).join('');
      put(box,h);
      const f=box.closest('.h2-f'), inp=$('h2In-'+k), who=k==='u'?'用户':'球员';
      f.classList.toggle('has',ids.length>0);
      inp.placeholder=ids.length?'':k==='u'?'搜索用户名':'搜索球员';
      f.querySelector('.h2-open').textContent=ids.length?'更换':'选择'+who;
    });
    $('h2Me').hidden=st.u.length===1&&isMe(st.u[0]);
    put($('h2Seasons'),chip('se','','全部赛季',!st.s.length)+C.seasons.map(y=>chip('se',y,String(y),st.s.includes(y))).join(''));
    $('h2Clear').hidden=!(st.u.length||st.p.length||st.s.length);
    const eye=document.querySelector('.page-eye');
    if(eye) eye.textContent='Head to Head · '+T.join(' + ')+' · '+(st.s.length?st.s.slice().sort().join(' / '):'All Time');
  }
  const who=k=>{ const v=st[k]; return v.length===1?nameOf(k,v[0]):k==='u'?'这些用户':'这些球员'; };
  function paintHint(){
    const line=h=>h?'<div class="h2-hint">'+h+'</div>':'';
    let h='';
    if(X.mode==='none') h='<b>先选一位用户或一名球员</b><span>只选一边看汇总，两边都选看这一对的完整记录</span><button type="button" class="h2-link" data-act="me">从我自己开始</button>';
    else if(!X.a.n){
      const other=st.s.length?pickRows(st.u,st.p,new Uint8Array(EV.length).fill(1)).length:0;
      h='<b>'+esc(X.mode==='player'?who('p')+(st.s.length?' 在 '+st.s.join('、')+' 赛季':'')+'没有被选过':who('u')+(st.s.length?' 在 '+st.s.join('、')+' 赛季':' ')+'没有选'+(X.mode==='pair'?'过 '+who('p'):'人记录'))+'</b>'
        +(other?'<span>其他赛季有 '+other+' 次</span><button type="button" class="h2-link" data-act="se" data-v="">看全部赛季</button>'
          :X.mode==='pair'?'<button type="button" class="h2-link" data-act="only" data-k="u">看 '+esc(who('u'))+' 选过的球员</button><button type="button" class="h2-link" data-act="only" data-k="p">看谁选过 '+esc(who('p'))+'</button>':'');
    }
    put($('h2Hint'),line(st.note)+line(h));
  }

  // ── summary card ──
  function tile(label,value,sub,num){ return '<div><dt>'+label+'</dt><dd class="v'+(num?' num':'')+'">'+esc(value)+'</dd><dd class="s">'+(sub||'')+'</dd></div>'; }
  function tiles(){
    const a=X.a, rate=tile('存活率',(a.w/a.n*100).toFixed(1)+'%',a.w+'-'+a.l,1);
    if(!X.by){
      const at=i=>date(i)+' · '+day(i)+' · '+(W[i]?'胜':'负'), ev=i=>EV[E[i]].label;
      return rate+tile('首次选择',ev(a.first),at(a.first))+tile('最近一次',ev(a.last),at(a.last))
        +tile('最长连胜',a.best+' 连胜','目前 '+a.cur+(W[a.last]?' 连胜':' 连败'),1);
    }
    const g=X.groups, pl=X.by==='p', name=x=>nameOf(X.by,x.k);
    const most=g.reduce((m,x)=>x.n>m.n||(x.n===m.n&&x.w>m.w)?x:m), lost=g.reduce((m,x)=>x.l>m.l||(x.l===m.l&&x.rate<m.rate)?x:m);
    return rate+tile(pl?'选过的球员':'选过的用户',g.length+(pl?' 名':' 位'),(pl?'平均每名 ':'平均每人 ')+(a.n/g.length).toFixed(1)+' 次',1)
      +tile(pl?'选得最多':'选得最多的用户',name(most),most.n+' 次 · '+most.w+'-'+most.l)
      +tile(pl?'输得最多':'输得最多的用户',lost.l?name(lost):'还没输过',lost.l?lost.l+' 次因该球员出局':'');
  }
  const uniq=(rows,col)=>{ const s=new Set(); for(let j=0;j<rows.length;j++) s.add(col[rows[j]]); return s.size; };
  function paintSum(){
    const box=$('h2Sum'), a=X.a; box.hidden=!a.n; if(!a.n){ box.innerHTML=''; return; }
    const join=k=>st[k].slice(0,2).map(i=>nameOf(k,i)).join('、')+(st[k].length>2?' 等':'');
    const u1=st.u.length===1?st.u[0]:-1, p1=st.p.length===1?st.p[0]:-1;
    const uS=u1>=0?(rankText(u1)?'当前排名 <span class="h2-nb">'+rankText(u1)+'</span>':'当前未排名'):st.u.length?st.u.length+' 个账号合并统计':uniq(X.rows,U)+' 位用户选过';
    const pS=p1>=0?(X.mode==='player'?a.events+' 站赛事中被选过':'共被 '+uniq(pickRows([],st.p,new Uint8Array(EV.length).fill(1)),U)+' 位用户选过')
      :st.p.length?st.p.length+' 名球员合并统计':uniq(X.rows,P)+' 名球员';
    let tape='';
    if(!X.by&&a.n>1){ let y=0;
      for(let j=a.n-1;j>=0;j--){ const i=X.rows[j], v=EV[E[i]], tip=v.label+' '+day(i)+' '+(W[i]?'胜':'负');
        tape+='<li title="'+esc(tip)+'"><span>'+(v.y!==y?v.y:'')+'</span><i class="'+(W[i]?'w':'l')+'" role="img" aria-label="'+esc(tip)+'"></i></li>'; y=v.y; }
      tape='<div class="h2-tape"><span>由旧到新</span><ol aria-label="每次选择的胜负，由旧到新" tabindex="0">'+tape+'</ol></div>';
    }
    put(box,'<div class="h2-hero"><div class="h2-side"><span class="rk-eye">Survivor</span><span class="h2-name'+(st.u.length?'':' h2-dim')+'"><b>'+esc(st.u.length?join('u'):'全部用户')+'</b>'
      +(u1>=0?(isMe(u1)?ME:'')+star(u1)+tags(u1):'')+'</span><span class="h2-sub">'+uS+'</span></div>'
      +'<div class="h2-score"><span class="h2-wl" role="img" aria-label="'+a.w+' 胜 '+a.l+' 负"><b>'+a.w+'</b>-<i>'+a.l+'</i></span><span class="h2-split" aria-hidden="true"><i style="width:'+(a.w/a.n*100)+'%"></i></span></div>'
      +'<div class="h2-side r"><span class="rk-eye">Player</span><span class="h2-name'+(st.p.length?'':' h2-dim')+'">'+(p1>=0?tourChip(PT[p1]):'')+'<b>'+esc(st.p.length?join('p'):'全部球员')+'</b></span><span class="h2-sub">'+pS+'</span></div></div>'
      +'<dl class="h2-tiles">'+tiles()+'</dl>'+tape);
  }

  // ── list: columns, filters, sorting ──
  function columns(){
    if(view()==='rec') return [{k:'dt',l:'开赛周'}].concat(st.u.length===1?[]:[{k:'u',l:'用户',t:'pick'}],st.p.length===1?[]:[{k:'p',l:'球员',t:'pick'}],
      [{k:'ev',l:'赛事',t:'pick'},{k:'d',l:'天数',t:'num'},{k:'r',l:'结果',t:'pick'}]);
    return (X.by==='u'?[{k:'rk',l:'排名',t:'num'}]:[]).concat([{k:'nm',l:X.by==='u'?'用户':'球员',t:'text'},{k:'wl',l:'战绩'},{k:'rate',l:'存活率',t:'num'},{k:'n',l:'次数',t:'num'},{k:'best',l:'最长连胜',t:'num'},{k:'lt',l:'最近一次'}]);
  }
  const NONE=1e6;   // unranked: always sorted last, never inside a rank range
  const VAL={dt:i=>-i,u:i=>uAlpha()[U[i]],p:i=>PORD[P[i]],ev:i=>EORD[EV[E[i]].lb],d:i=>D[i],r:i=>W[i],
    rk:g=>rankOf(g.k)||NONE,nm:g=>X.by==='u'?uAlpha()[g.k]:PORD[g.k],wl:wlKey,rate:g=>g.rate,n:g=>g.n,best:g=>g.best,lt:g=>-g.last};
  const PICK={u:i=>U[i],p:i=>P[i],ev:i=>EV[E[i]].lb,r:i=>W[i]};
  const PICK_NAME={u:v=>UN[v],p:v=>PN[v],ev:v=>ELBL[v],r:v=>v?'胜':'负'};
  const terms=q=>q.toLowerCase().split(/[,，、;；\s]+/).filter(Boolean);
  // a whole name (spaces included) or any of several names
  const matcher=q=>{ const full=q.trim().toLowerCase(), ts=terms(q); return n=>{ const s=n.toLowerCase(); return s.includes(full)||ts.some(t=>s.includes(t)); }; };
  let L={rows:[],list:[],lv:[],sf:[],lvAll:0,sfAll:0};   // rows before / after the column filters, chip counts
  const folFlags=()=>{ const f=new Uint8Array(UN.length); S.lists.forEach(l=>l.users.forEach(n=>{ if(UID.has(n)) f[UID.get(n)]=1; })); if(UID.has(S.me)) f[UID.get(S.me)]=1; return f; };
  function compute(){
    const v=view(), fol=st.fol&&canFol()?folFlags():null;
    L={rows:[],list:[],lv:[],sf:[],lvAll:0,sfAll:0};
    if(v!=='rec'){ L.rows=fol?X.groups.filter(g=>fol[g.k]):X.groups; }
    else{
      let rows=fol?X.rows.filter(i=>fol[U[i]]):X.rows;
      // each chip's number counts what is left after the other row's filter
      const per=new Uint32Array(EV.length); for(let j=0;j<rows.length;j++) per[E[rows[j]]]++;
      const okLv=ev=>!st.lv.length||st.lv.includes(ev.lv), okSf=ev=>!st.sf.length||st.sf.includes(ev.sf), lv=new Map(), sf=new Map();
      EV.forEach((ev,i)=>{ if(!per[i]) return;
        if(ev.lv>=0) lv.set(ev.lv,(lv.get(ev.lv)||0)+(okSf(ev)?per[i]:0)); sf.set(ev.sf,(sf.get(ev.sf)||0)+(okLv(ev)?per[i]:0));
        L.lvAll+=okSf(ev)?per[i]:0; L.sfAll+=okLv(ev)?per[i]:0; });
      L.lv=[...lv].sort((a,b)=>a[0]-b[0]); L.sf=Object.keys(SF).filter(k=>sf.has(k)).map(k=>[k,sf.get(k)]);
      if(st.lv.length||st.sf.length){ const ok=Uint8Array.from(EV,ev=>okLv(ev)&&okSf(ev)?1:0); rows=rows.filter(i=>ok[E[i]]); }
      L.rows=rows;
    }
    const tests=columns().filter(c=>st.f[c.k]!==undefined).map(c=>{ const f=st.f[c.k], val=VAL[c.k], of=PICK[c.k];
      if(c.t==='num') return x=>{ const n=val(x); return n!==NONE&&n>=f[0]&&n<=f[1]; };
      if(c.t==='pick') return x=>f.has(of(x));
      const hit=matcher(f); return x=>hit(nameOf(X.by,x.k)); });
    let list=tests.length?L.rows.filter(x=>tests.every(t=>t(x))):L.rows;
    const k=st.sort||(v==='rec'?'dt':'wl'), dir=st.sort?st.dir:-1, val=VAL[k];
    if(v==='rec'&&k==='dt') L.list=dir<0?list:Array.from(list).reverse();
    else{
      const keyed=Array.from(list,x=>[val(x),x]);
      keyed.sort((a,b)=>(a[0]===NONE||b[0]===NONE?a[0]-b[0]:(a[0]-b[0])*dir)||(v==='rec'?a[1]-b[1]:wlKey(b[1])-wlKey(a[1])||VAL.nm(a[1])-VAL.nm(b[1])));
      L.list=keyed.map(x=>x[1]);
    }
  }
  const dirty=()=>Object.keys(st.f).length>0||st.lv.length>0||st.sf.length>0||(st.fol&&canFol());

  // ── list: toolbar ──
  function paintTools(){
    const v=view(), ph=phone.matches, by=X.by==='p'?'球员':'用户';
    const eye=v==='rec'?'Pick log':v==='score'?'By record':X.by==='p'?'By player':'By user', title=v==='rec'?'选人记录':v==='score'?'战绩分布':'各'+by+'战绩';
    const seg=X.by?'<div class="h2-seg" role="group" aria-label="显示方式">'+[['group','按'+by],['score','按战绩'],['rec','逐条记录']].map(([k,l])=>
      '<button type="button" data-act="view" data-v="'+k+'" data-fk="view'+k+'" aria-pressed="'+(v===k)+'">'+l+'</button>').join('')+'</div>':'';
    const lv=L.lv.length>1||st.lv.length?chip('lv','','全部',!st.lv.length,L.lvAll)+L.lv.map(([l,n])=>chip('lv',l,lvName(l,ALL?'':T[0]),st.lv.includes(l),n)).join(''):'';
    const sf=L.sf.length>1||st.sf.length?chip('sf','','全部',!st.sf.length,L.sfAll)+L.sf.map(([s,n])=>chip('sf',s,SF[s],st.sf.includes(s),n)).join(''):'';
    const row=(label,chips,lead)=>chips||lead?'<div class="h2-chips" role="group" aria-label="'+label+'，可多选">'+(lead||'')+(chips?'<span class="h2-lbl">'+label+'</span>'+chips:'')+'</div>':'';
    const fol=canFol()?'<button type="button" class="h2-fol" data-act="fol" data-fk="fol" aria-pressed="'+st.fol+'">'+STAR+'只看关注</button>':'';
    const nf=Object.keys(st.f).length;
    const flt=ph&&v!=='score'?'<button type="button" class="h2-fbtn h2-pbtn'+(nf?' on':'')+'" data-act="panel" data-fk="panel" aria-expanded="'+st.panel+'" aria-controls="h2Panel"><span>筛选'+(nf?' '+nf:'')+'</span>'+CHEV+'</button>':'';
    const sorts=ph&&v==='group'?'<span class="h2-lbl">排序</span>'+sortChips():'';
    put($('h2Tools'),'<div class="h2-ttl"><span class="rk-eye">'+eye+'</span><h2>'+title+'</h2></div>'+seg
      +(ph?row('级别',lv,flt+fol+sorts)+row('场地',sf):(lv||sf?'<div class="h2-facets">'+row('级别',lv)+row('场地',sf)+'</div>':'')
        +'<span class="h2-acts">'+(v==='rec'?'<button type="button" class="h2-link" data-act="reset" data-reset hidden>清除筛选</button>':'')+fol+'</span>'));
  }
  function sortChips(){
    const v=view(), cur=st.sort||(v==='rec'?'dt':'wl'), up=!!st.sort&&st.dir>0;
    const keys=v==='rec'?[['dt','时间'],['ev','赛事'],['d','天数'],['r','结果']]:[['wl','战绩'],['rate','存活率'],['n','次数'],['best','连胜'],['lt','最近']].concat(X.by==='u'?[['rk','排名']]:[]);
    return keys.map(([k,l])=>chip('sort',k,l+(k===cur?(up?' ↑':' ↓'):''),k===cur)).join('');
  }
  function filterCell(c){
    if(!c.t) return '';
    if(c.t==='text') return '<label class="h2-q">'+SEARCH+'<input type="search" data-q="'+c.k+'" autocomplete="off" aria-label="搜索'+c.l+'，可输入多个名字" placeholder="搜索，可多个"></label>';
    return '<button type="button" class="h2-fbtn" data-act="flt" data-v="'+c.k+'" aria-expanded="false" aria-haspopup="dialog" aria-label="按'+c.l+'筛选"><span>全部</span>'+CHEV+'</button>';
  }
  // the table head (or the phone's filter panel) is rebuilt only when the columns change, so typing keeps its focus
  let shape='';
  function paintFrame(){
    const v=view(), ph=phone.matches, cs=v==='score'?[]:columns(), id=[v,X.by,ph,cs.map(c=>c.k)].join('|');
    $('h2List').dataset.v=v;
    if(id!==shape){
      shape=id; closeFlt();
      if(ph){
        $('h2Panel').innerHTML=(v==='rec'?'<div class="h2-prow"><b>排序</b><div class="h2-chips" id="h2PSort" role="group" aria-label="排序"></div></div>':'')
          +cs.filter(c=>c.t).map(c=>'<div class="h2-prow"><b>'+c.l+'</b><div class="h2-fcell">'+filterCell(c)+'</div></div>').join('')+'<button type="button" class="h2-link" data-act="reset" data-reset hidden>清除筛选</button>';
        $('h2Body').innerHTML='<'+(v==='rec'?'ol':'div')+' class="h2-cards" id="h2Rows"></'+(v==='rec'?'ol':'div')+'><div id="h2None" hidden></div>';
      } else {
        const head=v==='score'?'<tr class="h2-th"><th scope="col">战绩</th><th scope="col">名单</th></tr>'
          :'<tr class="h2-th">'+cs.map(c=>'<th scope="col" data-c="'+c.k+'" aria-sort="none"><button type="button" data-act="sort" data-v="'+c.k+'">'+c.l+'<span aria-hidden="true">↕</span></button></th>').join('')+(v==='group'?'<th scope="col">选人记录</th>':'')+'</tr>'
           +'<tr class="h2-filters">'+cs.map(c=>'<th class="h2-fcell">'+filterCell(c)+'</th>').join('')+(v==='group'?'<th><button type="button" class="h2-link" data-act="reset" data-reset hidden>清除筛选</button></th>':'')+'</tr>';
        $('h2Body').innerHTML='<table class="h2-table" data-v="'+v+'"><colgroup>'+(v==='score'?['wl','names']:cs.map(c=>c.k).concat(v==='group'?['act']:[])).map(k=>'<col class="c-'+k+'">').join('')+'</colgroup><thead>'+head+'</thead><tbody id="h2Rows"></tbody></table><div id="h2None" hidden></div>';
      }
    }
    $('h2Panel').hidden=!(ph&&st.panel&&v!=='score');
    syncFrame();
  }
  function filterText(c){
    const f=st.f[c.k]; if(f===undefined) return '全部';
    if(c.t==='num') return f[0]+' ~ '+f[1];
    return f.size===1?PICK_NAME[c.k]([...f][0]):'已选 '+f.size+' 项';
  }
  function syncFrame(){
    const list=$('h2List'), v=view(), cur=st.sort||(v==='rec'?'dt':'wl'), up=!!st.sort&&st.dir>0, cs=v==='score'?[]:columns();
    list.querySelectorAll('.h2-th th[data-c]').forEach(th=>{ const on=th.dataset.c===cur;
      th.setAttribute('aria-sort',on?(up?'ascending':'descending'):'none'); th.querySelector('span').textContent=on?(up?'↑':'↓'):'↕'; });
    if($('h2PSort')) put($('h2PSort'),sortChips());
    cs.forEach(c=>{
      if(c.t==='text'){ const i=list.querySelector('[data-q="'+c.k+'"]'), q=st.f[c.k]||''; if(i&&i!==document.activeElement) i.value=q; if(i) i.closest('.h2-q').classList.toggle('on',!!q); return; }
      const b=list.querySelector('[data-act="flt"][data-v="'+c.k+'"]'); if(!b) return;
      b.classList.toggle('on',st.f[c.k]!==undefined); b.firstElementChild.textContent=filterText(c); });
    list.querySelectorAll('[data-reset]').forEach(b=>{ b.hidden=!dirty(); });
  }

  // ── list: rows ──
  const bar=r=>'<span class="h2-barc" aria-hidden="true"><i style="width:'+Math.round(r)+'%"></i></span>';
  function recRow(i){
    return '<tr><td class="h2-num h2-dim">'+date(i)+'</td>'
      +(st.u.length===1?'':'<td><span class="h2-who"><b title="'+esc(UN[U[i]])+'">'+esc(UN[U[i]])+'</b>'+(isMe(U[i])?ME:'')+'</span></td>')
      +(st.p.length===1?'':'<td><span class="h2-who"><b>'+esc(PN[P[i]])+'</b>'+(ALL?tourChip(PT[P[i]]):'')+'</span></td>')
      +'<td>'+evCell(i)+'</td><td class="h2-meta">'+dayRound(i)+'</td><td>'+res(i)+'</td></tr>';
  }
  function recCard(i){
    return '<li>'+evCell(i,1)+res(i)+'<span class="h2-meta">'+(st.u.length===1?'':'<b>'+esc(UN[U[i]])+'</b>')+(st.p.length===1?'':'<b>'+esc(PN[P[i]])+'</b>'+(ALL?tourChip(PT[P[i]]):''))
      +'<span>'+date(i)+' · '+dayRound(i)+'</span></span></li>';
  }
  const openAttrs=g=>' data-act="open-row" data-v="'+g.k+'" data-fk="row'+g.k+'" aria-expanded="'+(st.open===String(g.k))+'"';
  function groupRow(g){
    const isU=X.by==='u', n=nameOf(X.by,g.k), rk=isU?rankOf(g.k):0;
    return '<tr class="h2-row'+(isU&&isMe(g.k)?' mine':'')+'" data-id="'+g.k+'">'
      +(isU?'<td class="h2-num h2-dim"'+(ALL&&rankText(g.k)?' title="'+rankText(g.k)+'"':'')+'><b>'+(rk||'–')+'</b></td>':'')
      +'<td><span class="h2-who">'+(isU?star(g.k):'')+'<b title="'+esc(n)+'">'+esc(n)+'</b>'+(isU?(isMe(g.k)?ME:'')+tags(g.k):ALL?tourChip(PT[g.k]):'')+'</span></td>'
      +'<td>'+wl(g.w,g.l)+'</td><td><span class="h2-rate"><span>'+g.rate.toFixed(1)+'%</span>'+bar(g.rate)+'</span></td><td class="h2-num">'+g.n+'</td><td class="h2-num">'+g.best+'</td>'
      +'<td><span class="h2-who">'+res(g.last)+'<span class="h2-cut">'+esc(EV[E[g.last]].label)+'</span></span></td>'
      +'<td><button type="button" class="h2-link"'+openAttrs(g)+' aria-label="'+esc(n)+'的选人记录"><span>展开</span>'+CHEV+'</button></td></tr>';
  }
  function groupCard(g){
    const isU=X.by==='u';
    return '<article class="rk-card-row h2-card'+(isU&&isMe(g.k)?' mine':'')+'" data-id="'+g.k+'"><div class="h2-card-m">'+(isU?star(g.k):'')
      +'<button type="button" class="h2-card-b"'+openAttrs(g)+'><span class="h2-who"><b>'+esc(nameOf(X.by,g.k))+'</b>'+(isU?(isMe(g.k)?ME:'')+tags(g.k):ALL?tourChip(PT[g.k]):'')+'</span>'+wl(g.w,g.l)+CHEV
      +'<span class="s">'+(isU&&rankOf(g.k)?'#'+rankOf(g.k)+' · ':'')+'存活率 '+g.rate.toFixed(1)+'% · 最长 '+g.best+' 连胜'+(isU?'':' · <span class="h2-nb">最近 '+esc(EV[E[g.last]].label)+'</span>')+'</span></button></div></article>';
  }
  function drawer(g){
    const col=X.by==='u'?U:P, all=X.rows.filter(i=>col[i]===g.k), top=Math.min(all.length,MAX_OPEN), recs=all.subarray(0,st.all?top:TOP), ph=phone.matches, n=nameOf(X.by,g.k);
    const names=X.by==='p'&&st.u.length>1;
    const items=ph?[...recs].map(i=>'<li>'+evCell(i,1)+res(i)+'<span class="h2-meta">'+(names?'<b>'+esc(UN[U[i]])+'</b>':'')+'<span>'+date(i)+' · '+dayRound(i)+'</span></span></li>')
      :[...recs].map(i=>'<li><span class="h2-num h2-dim">'+date(i)+'</span>'+evCell(i)+'<span class="h2-meta">'+(names?'<b>'+esc(UN[U[i]])+'</b>':'')+dayRound(i)+'</span>'+res(i)+'</li>');
    const pair='<button type="button" class="h2-link h2-pair" data-act="pair" data-v="'+g.k+'">查看完整对战</button>';
    return '<div class="h2-drw" id="h2Drw" role="region" aria-label="'+esc(n)+'的选人记录">'+(ph?'':'<div class="h2-drw-h"><span class="rk-eye">Pick log</span><b>'+esc(n)+' · '+g.w+'-'+g.l+'</b>'+pair+'</div>')
      +'<ol>'+items.join('')+'</ol><div class="h2-drw-f">'+(all.length>TOP?'<button type="button" class="h2-link" data-act="all" data-fk="all" aria-expanded="'+st.all+'"><span>'+(st.all?'收起，只看最近 '+TOP+' 条':all.length>MAX_OPEN?'展开最近 '+MAX_OPEN+' 条':'展开全部 '+all.length+' 条')+'</span>'+CHEV+'</button>':'')+(ph?pair:'')+'</div></div>';
  }
  function scoreRows(){
    const by=new Map(), most=phone.matches?6:10;
    L.list.forEach(g=>{ const k=g.w+'-'+g.l; if(!by.has(k)) by.set(k,{k,w:g.w,l:g.l,gs:[]}); by.get(k).gs.push(g); });
    const rows=[...by.values()].sort((a,b)=>b.w-a.w||a.l-b.l);
    return {n:rows.length, html:rows.map(r=>{
      r.gs.sort((a,b)=>X.by==='u'?(rankOf(a.k)||NONE)-(rankOf(b.k)||NONE):PORD[a.k]-PORD[b.k]);
      const cap=r.gs.length>most+2?most:r.gs.length, open=st.open===r.k, names=(open?r.gs:r.gs.slice(0,cap)).map(g=>'<button type="button" class="h2-nm" data-act="pair" data-v="'+g.k+'"'+(X.by==='u'?' title="'+(rankText(g.k)?'当前排名 '+rankText(g.k):'当前未排名')+'"':'')+'>'+esc(nameOf(X.by,g.k))+(X.by==='p'&&ALL?tourChip(PT[g.k]):'')+'</button>').join('')
        +(r.gs.length>cap?'<button type="button" class="h2-link" data-act="open-score" data-v="'+r.k+'" data-fk="sc'+r.k+'" aria-expanded="'+open+'"><span>'+(open?'收起':'等 '+(r.gs.length-cap)+(X.by==='p'?' 名':' 位'))+'</span>'+CHEV+'</button>':'');
      return phone.matches?'<div class="h2-sc">'+wl(r.w,r.l)+'<span class="h2-nms">'+names+'</span></div>':'<tr><td>'+wl(r.w,r.l)+'</td><td><span class="h2-nms">'+names+'</span></td></tr>';
    }).join('')};
  }
  function paintRows(){
    const v=view(), ph=phone.matches, box=$('h2Rows'), unit=v==='rec'?'条记录':X.by==='p'?'名球员':'位用户';
    const total=v==='rec'?(st.fol&&canFol()?L.lvAll:X.rows.length):L.rows.length, shown=Math.min(st.lim,L.list.length);
    if(v==='score'){ const s=scoreRows(); put(box,s.html); $('h2Foot').textContent=s.n+' 种战绩 · 点名字查看这一对的记录'; $('h2More').hidden=true; }
    else{
      const f=v==='rec'?(ph?recCard:recRow):(ph?groupCard:groupRow);
      put(box,Array.from(L.list.slice(0,shown),f).join(''));
      $('h2Foot').textContent='显示 '+shown+' / '+(L.list.length<total?L.list.length+' '+unit+'（共 '+total+'）':total+' '+unit);
      $('h2More').hidden=L.list.length<=shown;
      $('h2More').innerHTML='再显示 '+Math.min(STEP,L.list.length-shown)+(v==='rec'?' 条':X.by==='p'?' 名':' 位')+CHEV;
    }
    const none=$('h2None'); none.hidden=L.list.length>0; $('h2Rows').hidden=!L.list.length&&ph;
    if(!none.hidden) none.innerHTML='<div class="h2-hint">'+(st.fol&&canFol()&&!L.rows.length?'<b>关注的人里没有记录</b><span>点用户名旁的 ☆ 可以加入关注</span>':'<b>没有符合条件的'+(v==='rec'?'记录':X.by==='p'?'球员':'用户')+'</b><span>放宽条件，或清除筛选</span>')+'<button type="button" class="h2-link" data-act="reset">清除筛选</button></div>';
    paintDrawer();
  }
  // the open row's records sit right under that row / inside that card
  function paintDrawer(){
    const old=$('h2Drw'); if(old) (old.closest('.h2-drw-r')||old).remove();
    const box=$('h2Rows');
    box.querySelectorAll('[data-id].open').forEach(x=>x.classList.remove('open'));
    box.querySelectorAll('[data-act="open-row"]').forEach(b=>{ const on=b.dataset.v===st.open; b.setAttribute('aria-expanded',String(on)); if(!phone.matches) b.firstElementChild.textContent=on?'收起':'展开'; });
    if(view()!=='group'||!st.open) return;
    const g=L.list.find(x=>String(x.k)===st.open), host=g&&box.querySelector('[data-id="'+g.k+'"]'); if(!host) return;
    host.classList.add('open');
    if(phone.matches) host.insertAdjacentHTML('beforeend',drawer(g));
    else host.insertAdjacentHTML('afterend','<tr class="h2-drw-r"><td colspan="'+host.cells.length+'">'+drawer(g)+'</td></tr>');
  }
  function paintList(){
    $('h2List').hidden=!X.a.n; if(!X.a.n) return;
    compute(); paintTools(); paintFrame(); paintRows();
  }
  const refine=()=>{ st.lim=STEP; compute(); paintRows(); syncFrame(); if(phone.matches) paintTools(); };
  function update(){ select(); paintFields(); paintHint(); paintSum(); paintList(); if(pick) paintPick(); }
  function setSort(k){
    const first=['rk','nm','u','p','ev'].includes(k)?1:-1, cur=st.sort||(view()==='rec'?'dt':'wl'), dir=st.sort?st.dir:-1;
    st.dir=cur===k?-dir:first; st.sort=k; st.lim=STEP; compute(); paintRows(); syncFrame(); if(phone.matches) paintTools();
  }

  // ── column filter popover ──
  let flt=null;
  function closeFlt(focus){ if(!flt) return; const b=flt.btn; flt.el.remove(); b.setAttribute('aria-expanded','false'); flt=null; if(focus) b.focus({preventScroll:true}); }
  function openFlt(btn){
    const k=btn.dataset.v, c=columns().find(x=>x.k===k), el=document.createElement('div');
    el.className='rk-pop h2-fpop'+(k==='r'||btn.closest('th:nth-last-child(-n+2)')?' r':''); el.setAttribute('role','dialog'); el.setAttribute('aria-label',c.l+'筛选');
    const foot='<div class="rk-pop-ft"><button type="button" class="rk-btn-text" data-clear>清除</button><button type="button" class="rk-btn rk-btn-pri" data-done>完成</button></div>';
    if(c.t==='num'){
      const vs=Array.from(L.rows,VAL[k]).filter(v=>v!==NONE), lo=Math.floor(vs.reduce((a,b)=>Math.min(a,b),Infinity)), hi=Math.ceil(vs.reduce((a,b)=>Math.max(a,b),-Infinity)), span=vs.length?[lo,hi]:[0,0], cur=st.f[k]||span;
      el.innerHTML='<span class="rk-eye">'+c.l+(k==='rate'?'（%）':'')+' · Range</span><div class="h2-range">'+[0,1].map(i=>'<input class="rk-input" type="number" inputmode="decimal" data-i="'+i+'" value="'+cur[i]+'" aria-label="'+(i?'最大值':'最小值')+'">').join('<span>~</span>')+'</div>'+foot;
      el.addEventListener('input',()=>{ const v=[...el.querySelectorAll('input')].map((x,i)=>x.value===''||isNaN(x.valueAsNumber)?span[i]:x.valueAsNumber);
        if(v[0]<=span[0]&&v[1]>=span[1]) delete st.f[k]; else st.f[k]=v; refine(); });
    } else {
      const n=new Map(), of=PICK[k]; for(let j=0;j<L.rows.length;j++){ const v=of(L.rows[j]); n.set(v,(n.get(v)||0)+1); }
      const opts=[...n.keys()]; if(k==='u'||k==='p') opts.sort((a,b)=>n.get(b)-n.get(a)); if(k==='r') opts.sort((a,b)=>b-a);
      let q='', cap=OPTS;
      const hits=()=>{ const m=matcher(q); return q.trim()?opts.filter(v=>m(PICK_NAME[k](v))):opts; };
      const draw=()=>{ const f=st.f[k], h=hits(), box=el.querySelector('.rk-opts');
        box.innerHTML=h.slice(0,cap).map(v=>'<button type="button" class="rk-opt" role="option" data-v="'+v+'" aria-selected="'+!!(f&&f.has(v))+'"><span class="rk-box" aria-hidden="true"></span><span class="rk-opt-l">'+esc(PICK_NAME[k](v))+(k==='p'&&ALL?tourChip(PT[v]):'')+'</span><span class="n">'+n.get(v)+'</span></button>').join('')||'<span class="rk-note h2-none">没有找到“'+esc(q.trim())+'”</span>';
        const a=el.querySelector('[data-all]'); if(a) a.textContent=h.length&&f&&h.every(v=>f.has(v))?'取消全选':q.trim()?'全选搜索结果':'全选'; };
      el.innerHTML=(opts.length>8?'<label class="h2-q">'+SEARCH+'<input type="search" autocomplete="off" aria-label="搜索'+c.l+'，可输入多个" placeholder="搜索，可多个"></label><button type="button" class="h2-link" data-all></button>':'')
        +'<div class="rk-opts" role="listbox" aria-multiselectable="true" aria-label="'+c.l+'"></div>'+foot;
      const save=f=>{ if(f.size) st.f[k]=f; else delete st.f[k]; refine(); };
      el.addEventListener('input',e=>{ q=e.target.value; cap=OPTS; draw(); });
      el.querySelector('.rk-opts').addEventListener('scroll',e=>{ const b=e.target; if(cap<opts.length&&b.scrollTop+b.clientHeight>b.scrollHeight-200){ cap+=OPTS; const y=b.scrollTop; draw(); b.scrollTop=y; } });
      el.addEventListener('click',e=>{
        const f=new Set(st.f[k]||[]), o=e.target.closest('.rk-opt');
        if(o){ const v=Number(o.dataset.v); f.has(v)?f.delete(v):f.add(v); save(f); o.setAttribute('aria-selected',String(f.has(v))); }
        else if(e.target.closest('[data-all]')){ const h=hits(), on=h.every(v=>f.has(v)); h.forEach(v=>on?f.delete(v):f.add(v)); save(f); draw(); } });
      draw();
    }
    el.addEventListener('click',e=>{ if(e.target.closest('[data-clear]')){ delete st.f[k]; refine(); closeFlt(true); } else if(e.target.closest('[data-done]')) closeFlt(true); });
    btn.parentNode.appendChild(el); btn.setAttribute('aria-expanded','true'); flt={el,btn};
    const i=el.querySelector('input'); if(i&&!phone.matches) i.focus({preventScroll:true});
  }

  // ── user / player picker: popover under the field, bottom sheet on phones ──
  let pick=null;
  function counts(k){
    const n=k==='u'?UN.length:PN.length, w=new Uint32Array(n), l=new Uint32Array(n), other=st[k==='u'?'p':'u'], col=k==='u'?U:P, oc=k==='u'?P:U;
    const fo=other.length?flags(k==='u'?PN.length:UN.length,other):null, se=seasonFlags();
    for(let i=0;i<N;i++) if((!fo||fo[oc[i]])&&se[E[i]]) (W[i]?w:l)[col[i]]++;
    return {w,l,other:other.length>0};
  }
  function openPick(k){
    if(pick&&pick.k===k) return;
    closePick(); closeFlt(); closeStar();
    const ph=phone.matches, isU=k==='u', title=isU?'选择用户':'选择球员', el=document.createElement('div');
    const inner=(isU?'<button type="button" class="h2-fol" data-act="pfol" aria-pressed="false">'+STAR+'只看关注</button>':'')+'<div class="h2-lb" id="h2Lb" role="listbox" aria-label="'+title+'"'+(st.multi[k]?' aria-multiselectable="true"':'')+'></div>'
      +'<div class="rk-pop-ft h2-pft"><button type="button" class="rk-opt h2-multi" data-act="multi"><span class="rk-box" aria-hidden="true"></span>'+(isU?'多选（合并多个账号）':'多选')+'</button><button type="button" class="h2-link" data-act="pall" hidden></button><button type="button" class="rk-btn rk-btn-pri" data-act="pdone">完成</button></div>';
    if(ph){
      el.className='rk-modal h2-sheet'; el.dataset.tour=root.dataset.tour;
      el.innerHTML='<div class="rk-dlg" role="dialog" aria-modal="true" aria-label="'+title+'" tabindex="-1"><div class="rk-dlg-hd"><div class="rk-dlg-ttl"><span class="rk-eye rk-eye-me">'+(isU?'User':'Player')+'</span><h2>'+title+'</h2></div><button type="button" class="rk-x" data-act="pdone" aria-label="关闭">'+CLOSE+'</button></div>'
        +'<label class="h2-q">'+SEARCH+'<input type="search" role="combobox" aria-expanded="true" aria-controls="h2Lb" autocomplete="off" aria-label="'+title+'" placeholder="'+(isU?'搜索用户名':'搜索球员')+'"></label>'+inner+'</div>';
      document.body.appendChild(el); document.body.style.overflow='hidden';
      el.addEventListener('click',e=>{ if(e.target===el){ closePick(true); return; } onAct(e); });
    } else {
      el.className='rk-pop h2-pop'; el.innerHTML=inner;
      const f=root.querySelector('.h2-f[data-k="'+k+'"]'); f.appendChild(el); f.classList.add('open');
    }
    const input=ph?el.querySelector('input'):$('h2In-'+k);
    pick={k,q:'',hi:0,cap:OPTS,fol:false,el,input,ph,recent:recent[k].slice()};
    input.setAttribute('aria-expanded','true');
    if(ph){ input.addEventListener('input',onType); input.addEventListener('keydown',onKey); el.querySelector('.rk-dlg').focus({preventScroll:true}); }
    el.querySelector('.h2-lb').addEventListener('scroll',e=>{ const b=e.target; if(pick&&pick.cap<pick.flat.length&&b.scrollTop+b.clientHeight>b.scrollHeight-300){ pick.cap+=OPTS; drawOpts(); } });
    paintPick();
  }
  function closePick(focus){
    if(!pick) return; const p=pick; pick=null; p.el.remove();
    const i=$('h2In-'+p.k); i.value=''; i.setAttribute('aria-expanded','false'); i.removeAttribute('aria-activedescendant');
    root.querySelectorAll('.h2-f.open').forEach(f=>f.classList.remove('open'));
    if(p.ph){ document.body.style.overflow=''; if(focus) root.querySelector('.h2-f[data-k="'+p.k+'"] .h2-open').focus({preventScroll:true}); }
  }
  function paintPick(){
    const p=pick, k=p.k, isU=k==='u';
    p.el.querySelector('.h2-multi').setAttribute('aria-pressed',String(st.multi[k]));
    if(!ready_){ p.flat=[]; p.secs=[]; p.el.querySelector('.h2-lb').innerHTML='<span class="rk-note h2-none">'+(failed?'对战数据没有加载成功':'正在读取数据…')+'</span>'; return; }
    const c=p.c=counts(k), n=i=>c.w[i]+c.l[i], fol=isU?folFlags():null;
    let uni=isU?UORD:PN.map((_,i)=>i).sort((a,b)=>n(b)-n(a)||PORD[a]-PORD[b]);
    if(p.fol) uni=uni.filter(i=>fol[i]);
    const q=p.q.trim().toLowerCase();
    p.secs=[]; const add=(eye,zh,ids)=>{ if(ids.length) p.secs.push({eye,zh,ids}); };
    if(q){
      const hit=matcher(q), byRank=/^#\d+$/.test(q)?Number(q.slice(1)):0, full=i=>nameOf(k,i).toLowerCase().includes(q)?0:1;
      p.hits=uni.filter(i=>byRank&&isU?T.some(t=>RK[t][i]===byRank):hit(nameOf(k,i))).sort((a,b)=>full(a)-full(b));   // stable: keeps rank / popularity order
      add('Results',p.hits.length+' 个结果',p.hits);
    } else {
      p.hits=uni; const used=new Set(), has=new Set(uni), take=ids=>[...new Set(ids)].filter(i=>has.has(i)&&!used.has(i));
      if(isU) add('Following','我和关注',take([UID.get(S.me)].concat(uni.filter(i=>fol[i]))));
      p.secs.forEach(s=>s.ids.forEach(i=>used.add(i)));
      add('Recent','最近查询',take(p.recent.map(x=>isU?UID.get(x):PID.get(x))).slice(0,4));
      p.secs.forEach(s=>s.ids.forEach(i=>used.add(i)));
      add('All',isU?'全部用户 · 按排名':c.other?'全部球员 · 按选择次数':'全部球员 · 按热度',uni.filter(i=>!used.has(i)));
    }
    p.flat=[].concat(...p.secs.map(s=>s.ids)); p.hi=Math.min(p.hi,Math.max(0,p.flat.length-1));
    const all=p.el.querySelector('[data-act="pall"]'), sel=new Set(st[k]);
    all.hidden=!st.multi[k]||!p.hits.length; all.textContent=p.hits.every(i=>sel.has(i))?'取消全选':q?'全选搜索结果':'全选';
    const pf=p.el.querySelector('[data-act="pfol"]'); if(pf) pf.setAttribute('aria-pressed',String(p.fol));
    drawOpts();
  }
  function drawOpts(){
    const p=pick, k=p.k, isU=k==='u', c=p.c, sel=new Set(st[k]), box=p.el.querySelector('.h2-lb'), y=box.scrollTop; let i=0;
    box.innerHTML=p.secs.map(s=>{
      const ids=s.ids.slice(0,Math.max(0,p.cap-i)), from=i; i+=s.ids.length;
      if(!ids.length) return '';
      return '<div role="group" aria-label="'+s.zh+'"><span class="h2-lbh"><span class="rk-eye">'+s.eye+'</span>'+s.zh+'</span>'+ids.map((id,j)=>{
        const on=sel.has(id), n=c.w[id]+c.l[id], at=from+j;
        return '<button type="button" role="option" tabindex="-1" class="rk-opt'+(c.other&&!n?' dim':'')+(at===p.hi?' hi':'')+'" id="h2O'+at+'" data-act="opt" data-v="'+id+'" aria-selected="'+on+'">'+(st.multi[k]?'<span class="rk-box" aria-hidden="true"></span>':'')
          +'<span class="h2-ol">'+esc(nameOf(k,id))+'</span>'+(isU?(isMe(id)?ME:'')+tags(id):ALL?tourChip(PT[id]):'')
          +'<span class="h2-or">'+(c.other?(n?wl(c.w[id],c.l[id]):'没选过'):isU?'':'<span>'+n+' 次</span>')+(isU?'<span class="h2-ork">'+(rankText(id)||'未排名')+'</span>':'')+(on&&!st.multi[k]?CHECK:'')+'</span></button>'; }).join('')+'</div>';
    }).join('')||'<span class="rk-note h2-none">'+(p.q.trim()?'没有找到“'+esc(p.q.trim())+'”，换个写法，或输入名字的一部分':'还没有关注的用户，点用户名旁的 ☆ 加入')+'</span>';
    box.scrollTop=y;
    if(p.flat.length) p.input.setAttribute('aria-activedescendant','h2O'+p.hi); else p.input.removeAttribute('aria-activedescendant');
  }
  function moveHi(d){
    const p=pick, n=p.flat.length; if(!n) return;
    p.hi=(p.hi+d+n)%n; if(p.hi>=p.cap){ p.cap=p.hi+OPTS; drawOpts(); }
    p.el.querySelectorAll('.rk-opt.hi').forEach(o=>o.classList.remove('hi'));
    const o=$('h2O'+p.hi); if(o){ o.classList.add('hi'); o.scrollIntoView({block:'nearest'}); } p.input.setAttribute('aria-activedescendant','h2O'+p.hi);
  }
  function take(id){
    const k=pick.k, cur=st[k];
    if(st.multi[k]){ remember(k,id); setSel({[k]:cur.includes(id)?cur.filter(x=>x!==id):cur.concat(id)}); }
    else { remember(k,id); closePick(true); setSel({[k]:[id]}); }
  }
  function onType(e){ if(!pick) return; pick.q=e.target.value; pick.hi=0; pick.cap=OPTS; paintPick(); pick.el.querySelector('.h2-lb').scrollTop=0; }
  function onKey(e){
    if(e.isComposing) return;
    const k=pick?pick.k:e.target.id.slice(5);
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){ e.preventDefault(); if(!pick) openPick(k); else moveHi(e.key==='ArrowDown'?1:-1); }
    else if(e.key==='Enter'){ e.preventDefault(); if(pick&&pick.flat.length) take(pick.flat[pick.hi]); }
    else if(e.key==='Escape'){ if(pick){ e.stopPropagation(); closePick(true); } }
    else if(e.key==='Tab'){ if(pick&&!pick.ph&&e.shiftKey) closePick(); }
    else if(e.key==='Backspace'&&!e.target.value&&st[k].length&&!phone.matches) setSel({[k]:st[k].slice(0,-1)});
  }
  ['u','p'].forEach(k=>{ const i=$('h2In-'+k);
    i.addEventListener('focus',()=>{ openPick(k); });
    i.addEventListener('click',()=>openPick(k));
    i.addEventListener('input',e=>{ openPick(k); onType(e); });
    i.addEventListener('keydown',onKey); });

  // ── ☆ menu (same lists and markup as the ranking pages) ──
  const picker=$('rkPicker'); let starU=-1;
  document.body.appendChild(picker);
  function openStar(btn){
    const u=Number(btn.dataset.u); if(starU===u&&!picker.hidden){ closeStar(true); return; }
    closePick(); closeFlt(); starU=u; drawStar(); picker.hidden=false; btn.setAttribute('aria-expanded','true');
    const r=btn.getBoundingClientRect();
    picker.classList.toggle('h2-low',phone.matches);
    picker.style.left=phone.matches?'':Math.max(12,Math.min(window.scrollX+r.left,window.scrollX+document.documentElement.clientWidth-244))+'px';
    picker.style.top=phone.matches?'':(window.scrollY+r.bottom+6)+'px';
    picker.querySelector('button').focus({preventScroll:true});
  }
  function closeStar(focus){ if(picker.hidden) return; picker.hidden=true; const b=root.querySelector('[data-act="star"][data-u="'+starU+'"]'); root.querySelectorAll('[data-act="star"][aria-expanded="true"]').forEach(x=>x.setAttribute('aria-expanded','false')); if(focus&&b) b.focus({preventScroll:true}); starU=-1; }
  function drawStar(){
    const n=UN[starU];
    picker.innerHTML='<span class="rk-eye rk-pop-eye">Add to list · '+esc(n)+'</span>'
      +S.lists.map(l=>'<button type="button" class="rk-opt" data-l="'+esc(l.id)+'" aria-pressed="'+l.users.includes(n)+'"><span class="rk-box" aria-hidden="true"></span><span class="rk-opt-l">'+esc(l.name)+'</span></button>').join('')
      +'<form class="rk-pick-new"><input class="rk-input" name="n" placeholder="新建列表名" aria-label="新建列表名"><button type="submit" class="rk-btn rk-btn-sm">新建</button></form>'
      +'<button type="button" class="rk-pick-act rk-pick-me" data-me="1">'+(S.me===n?'取消设为“我”':'设为“我”')+'</button>';
  }
  function changed(){ saveS(); repaintS(); }
  function repaintS(){ if(!ready_) return; st.note=''; paintFields(); paintHint(); paintSum(); paintList(); }
  picker.addEventListener('click',e=>{ e.stopPropagation(); const b=e.target.closest('button'), n=UN[starU]; if(!b) return;
    if(b.dataset.l){ const l=S.lists.find(x=>x.id===b.dataset.l), i=l.users.indexOf(n); i<0?l.users.push(n):l.users.splice(i,1); changed(); drawStar(); picker.querySelector('[data-l="'+CSS.escape(l.id)+'"]').focus(); }
    else if(b.dataset.me){ S.me=S.me===n?'':n; changed(); closeStar(true); } });
  picker.addEventListener('submit',e=>{ e.preventDefault(); const v=e.target.n.value.trim(); if(!v) return;
    S.lists.push({id:'l'+Date.now().toString(36),name:v,users:[UN[starU]]}); changed(); drawStar(); picker.querySelector('button').focus(); });
  picker.addEventListener('keydown',e=>{ if(e.key==='Escape'){ e.stopPropagation(); closeStar(true); } });
  window.addEventListener('resize',()=>{ if(!phone.matches) closeStar(); });

  // ── actions ──
  function chooseMe(){
    const id=UID.get(S.me);
    if(id!==undefined){ closePick(); remember('u',id); setSel({u:[id]}); return; }
    st.note=S.me?'<b>'+esc(S.me)+' 还没有'+(ALL?'':' '+T[0]+' ')+'选人记录</b>':'<b>还没有设置“我”</b><span>在任意用户的 ☆ 菜单里设为“我”，之后可一键选中自己</span><a href="watchlist.html">去我的关注 →</a>';
    paintHint();
  }
  function copyLink(){
    const out=$('h2Copy'), say=t=>{ out.textContent=t; clearTimeout(out._t); out._t=setTimeout(()=>{ out.textContent='复制链接'; },1600); };
    if(tooMany()){ say('名字太多，放不进链接'); return; }
    const url=location.href.split('#')[0]+hashOf();
    const old=()=>{ const t=document.createElement('textarea'); t.value=url; t.style.cssText='position:fixed;opacity:0'; document.body.appendChild(t); t.select(); let ok=false; try{ ok=document.execCommand('copy'); }catch(e){} t.remove(); say(ok?'已复制链接':'复制失败'); };
    try{ navigator.clipboard.writeText(url).then(()=>say('已复制链接'),old); }catch(e){ old(); }
  }
  const flip=(a,v)=>a.includes(v)?a.filter(x=>x!==v):a.concat(v);
  const ACT={
    open:b=>{ const k=b.closest('.h2-f').dataset.k; if(phone.matches) openPick(k); else if(pick&&pick.k===k) closePick(); else $('h2In-'+k).focus({preventScroll:true}), openPick(k); },
    me:chooseMe, copy:copyLink,
    clear:()=>{ st.spread={}; setSel({u:[],p:[],s:[]}); },
    rm:b=>setSel({[b.dataset.k]:st[b.dataset.k].filter(x=>x!==Number(b.dataset.v))}),
    rmall:b=>{ st.spread[b.dataset.k]=false; setSel({[b.dataset.k]:[]}); },
    spread:b=>{ st.spread[b.dataset.k]=!st.spread[b.dataset.k]; paintFields(); },
    se:b=>setSel({s:b.dataset.v?flip(st.s,Number(b.dataset.v)):[]}),
    only:b=>setSel({[b.dataset.k==='u'?'p':'u']:[],s:[]},true),
    pair:b=>{ setSel({[X.by]:[Number(b.dataset.v)]},true); root.scrollIntoView({block:'start',behavior:still()?'auto':'smooth'}); },
    view:b=>{ const v=b.dataset.v; if(v===view()) return; fresh(); st.view=v; st.panel=false; paintList(); },
    lv:b=>{ st.lv=b.dataset.v===''?[]:flip(st.lv,Number(b.dataset.v)); st.f={}; st.lim=STEP; closeFlt(); paintList(); },
    sf:b=>{ st.sf=b.dataset.v===''?[]:flip(st.sf,b.dataset.v); st.f={}; st.lim=STEP; closeFlt(); paintList(); },
    fol:()=>{ st.fol=!st.fol; st.open=''; st.lim=STEP; closeFlt(); paintList(); },
    sort:b=>setSort(b.dataset.v),
    panel:()=>{ st.panel=!st.panel; closeFlt(); paintTools(); $('h2Panel').hidden=!st.panel; },
    flt:b=>{ const same=flt&&flt.btn===b; closeFlt(); if(!same) openFlt(b); },
    reset:()=>{ closeFlt(); st.f={}; st.lv=[]; st.sf=[]; st.fol=false; st.lim=STEP; paintList(); root.querySelectorAll('[data-q]').forEach(i=>{ i.value=''; }); },
    more:()=>{ st.lim+=STEP; paintRows(); },
    'open-row':b=>{ st.open=st.open===b.dataset.v?'':b.dataset.v; st.all=false; paintDrawer(); },
    'open-score':b=>{ st.open=st.open===b.dataset.v?'':b.dataset.v; paintRows(); },
    all:()=>{ st.all=!st.all; paintDrawer(); const n=root.querySelector('[data-act="all"]'); if(n) n.focus({preventScroll:true}); },
    star:b=>openStar(b), retry:()=>load(),
    opt:b=>take(Number(b.dataset.v)), pdone:()=>closePick(true),
    pfol:()=>{ pick.fol=!pick.fol; pick.hi=0; pick.cap=OPTS; paintPick(); },
    multi:()=>{ const k=pick.k; st.multi[k]=!st.multi[k]; paintPick(); },
    pall:()=>{ const k=pick.k, sel=new Set(st[k]), on=pick.hits.every(i=>sel.has(i)); pick.hits.forEach(i=>on?sel.delete(i):sel.add(i)); setSel({[k]:[...sel]}); }
  };
  const NO_DATA=new Set(['open','pdone','retry','multi','copy']);
  function onAct(e){
    const b=e.target.closest('[data-act]');
    if(b){ if(!ready_&&!NO_DATA.has(b.dataset.act)) return; if(!picker.hidden&&b.dataset.act!=='star') closeStar(); ACT[b.dataset.act](b); return; }
    const row=e.target.closest('.h2-row'); if(row&&!e.target.closest('a')&&!String(window.getSelection())) ACT['open-row'](row.querySelector('[data-act="open-row"]'));
  }
  root.addEventListener('click',onAct);
  root.addEventListener('input',e=>{ const k=e.target.dataset&&e.target.dataset.q; if(!k) return; if(e.target.value.trim()) st.f[k]=e.target.value; else delete st.f[k]; refine(); });
  // pressing outside closes whatever is open (pointerdown: a click may have already re-rendered its target)
  document.addEventListener('pointerdown',e=>{
    if(pick&&!pick.ph&&!e.target.closest('.h2-f.open')) closePick();
    if(flt&&!e.target.closest('.h2-fcell')) closeFlt();
    if(!picker.hidden&&!picker.contains(e.target)&&!e.target.closest('[data-act="star"]')) closeStar();
  });
  document.addEventListener('keydown',e=>{
    if(e.key!=='Escape'||document.querySelector('#rkHelp:not([hidden])')) return;
    if(pick){ closePick(true); return; } if(flt){ closeFlt(true); return; }
    if(st.open){ const b=root.querySelector('[data-act="open-row"][data-v="'+CSS.escape(st.open)+'"]'); if(b){ ACT['open-row'](b); b.focus({preventScroll:true}); } }
  });
  const relayout=()=>{ closePick(); closeFlt(); closeStar(); if(ready_) paintList(); };
  if(phone.addEventListener) phone.addEventListener('change',relayout); else phone.addListener(relayout);
  window.addEventListener('storage',e=>{ if(e.key===KEY){ S=loadS(); repaintS(); } });
  window.addEventListener('popstate',()=>{ if(!ready_) return; closePick(); readHash(); fresh(); update(); writeHash(); });

  // ── loading ──
  let failed=false;
  function fetchPack(t){
    return new Promise((ok,no)=>{
      if(window.__H2H&&window.__H2H[t]){ ok(); return; }
      const s=document.createElement('script'); s.src=C.data[t]; s.async=true;
      s.onload=()=>window.__H2H&&window.__H2H[t]?ok():no(new Error('empty')); s.onerror=()=>{ s.remove(); no(new Error('load failed')); };
      document.head.appendChild(s);
    });
  }
  function load(){
    failed=false;
    put($('h2Hint'),location.hash.length>1?'<div class="h2-skel" aria-label="正在读取数据" role="status"><i></i><i></i><i></i></div>':'<div class="h2-hint"><b>正在读取数据…</b></div>');
    Promise.all(T.map(fetchPack)).then(()=>{ decode(window.__H2H); window.__H2H=null; readHash(); update(); writeHash(); })
      .catch(()=>{ failed=true; ready_=false; put($('h2Hint'),'<div class="h2-hint"><b>对战数据没有加载成功</b><span>检查网络后重试，链接里的选择会保留</span><button type="button" class="h2-link" data-act="retry">重试</button></div>'); if(pick) paintPick(); });
  }
  put($('h2Seasons'),chip('se','','全部赛季',true)+C.seasons.map(y=>chip('se',y,String(y),false)).join(''));
  load();

  // ── dialog: 使用说明 (auto-advancing steps, opens once on the first visit) ──
  const help=$('rkHelp');
  if(help){
    const btn=$('rkHelpBtn'), dlg=help.querySelector('.rk-dlg'), steps=[...help.querySelectorAll('.hp-step')], bars=[...help.querySelectorAll('.hp-bar')];
    const seenIt=()=>{ try{ localStorage.setItem(HELP_KEY,'1'); }catch(e){} };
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
    const open=()=>{ closePick(); closeFlt(); closeStar(); from=document.activeElement; help.hidden=false; document.body.style.overflow='hidden'; dlg.focus(); show(0); };
    const close=()=>{ if(help.hidden) return; clearTimeout(timer); help.hidden=true; document.body.style.overflow=''; if(from&&from!==document.body) from.focus({preventScroll:true}); else if(btn) btn.focus({preventScroll:true}); };
    if(btn) btn.addEventListener('click',open);
    $('rkHelpPrev').addEventListener('click',()=>show(step-1));
    $('rkHelpNext').addEventListener('click',()=>{ if(step===steps.length-1) close(); else show(step+1); });
    $('rkHelpMute').addEventListener('click',()=>{ seenIt(); close(); });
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
    // a shared link goes straight to its result; the guide then waits for the next plain visit
    let seen=true; try{ seen=localStorage.getItem(HELP_KEY)==='1'; }catch(e){}
    if(!seen&&location.hash.length<2) setTimeout(()=>{ if(help.hidden&&!pick){ seenIt(); open(); } },600);
  }
});
})();
