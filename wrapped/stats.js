/* 年终总结指标：只做计算，不碰页面。输入是 data.js，账号可传多个（合并统计）。 */
(function (root) {
  'use strict';
  const MIN_STATIONS = 5;   // 纵向比较：两季各自至少参赛站数
  const MIN_PICKS = 30;     // 类型与灵魂搭档：最少选择次数 / 共同比赛日
  const NICHE_COUNT = 3;    // 剑走偏锋：同一账号选某球员的最少次数
  const NICHE_SHARE = 0.85; // 且次数超过这个比例的账号（所有账号，没选过的记 0 次）

  function create(D) {
    const E = D.events.map(e => ({ season: e[0], tour: e[1], name: e[2], days: e[3], final: !!e[4], losses: e[5] }));
    const name = p => D.players[p];

    // 每个条目拆成逐日选择：won 表示这一天活了下来；轮空与空位不算选择
    const picksOf = entry => {
      const [ev, day, , list] = entry;
      const out = [];
      for (let i = 0; i < list.length && i <= day; i++) {
        if (list[i] >= 0) out.push({ ev, day: i, p: list[i], won: i < day, slot: ev * 100 + i });
      }
      return out;
    };

    // 当天同一球员的人气（年终总决赛规则不同，不计入）
    const slots = new Map();
    const bySeason = {};  // season -> uid -> picks
    for (const [uid, u] of Object.entries(D.users)) {
      for (const season of ['2025', '2026']) {
        if (!u[season]) continue;
        const picks = u[season].flatMap(picksOf).filter(x => !E[x.ev].final);
        (bySeason[season] ||= {})[uid] = picks;
        for (const x of picks) {
          let s = slots.get(x.slot);
          if (!s) slots.set(x.slot, s = { total: 0, by: new Map() });
          s.total++;
          s.by.set(x.p, (s.by.get(x.p) || 0) + 1);
        }
      }
    }
    const share = x => slots.get(x.slot).by.get(x.p) / slots.get(x.slot).total;
    const weight = x => -Math.log(share(x));
    const mean = a => a.reduce((n, v) => n + v, 0) / a.length;

    // 单账号平均人气分布，用来换算“逆行指数”
    const popDist = {};
    for (const season of Object.keys(bySeason)) {
      popDist[season] = Object.values(bySeason[season])
        .filter(p => p.length >= MIN_PICKS).map(p => mean(p.map(share))).sort((a, b) => a - b);
    }
    const norm = {};
    for (const [uid, picks] of Object.entries(bySeason['2026'] || {})) {
      norm[uid] = Math.sqrt(picks.reduce((n, x) => n + weight(x) ** 2, 0));
    }

    // 每名球员：各账号本赛季选了几次。分布覆盖本季所有账号，不在表里的就是 0 次
    const countBy = picks => picks.reduce((m, x) => m.set(x.p, (m.get(x.p) || 0) + 1), new Map());
    const pickCounts = new Map();  // player -> uid -> count
    const everyone = Object.keys(D.users).filter(uid => D.users[uid]['2026']);
    for (const uid of everyone) {
      for (const [p, n] of countBy(D.users[uid]['2026'].flatMap(picksOf))) {
        if (!pickCounts.has(p)) pickCounts.set(p, new Map());
        pickCounts.get(p).set(uid, n);
      }
    }

    // 合并报告里逐个账号比，不把几个账号的次数加起来（否则对单账号不公平）
    function niche(accounts) {
      const best = new Map();
      for (const id of accounts) {
        for (const [p, count] of countBy((D.users[id]['2026'] || []).flatMap(picksOf))) {
          if (count < NICHE_COUNT) continue;
          const others = everyone.length - accounts.length;
          let asMany = 0;  // 选得不比你少的其他账号
          for (const [uid, n] of pickCounts.get(p)) {
            if (n >= count && !accounts.includes(uid)) asMany++;
          }
          const fewer = others - asMany;
          if (fewer / others < NICHE_SHARE) continue;
          const item = { name: name(p), count, id, share: fewer / others, percentile: Math.min(99, Math.floor(fewer / others * 100)) };
          const old = best.get(p);
          if (!old || item.share > old.share) best.set(p, item);
        }
      }
      return [...best.values()].sort((a, b) => b.share - a.share || b.count - a.count);
    }

    const rank = map => [...map.entries()].sort((a, b) => b[1].n - a[1].n || b[1].w - a[1].w);

    function season(ids, year) {
      const accounts = ids.filter(id => D.users[id] && D.users[id][year]);
      if (!accounts.length) return null;
      const entries = accounts.flatMap(id => D.users[id][year].map(e => ({ id, e })));
      let survived = 0, available = 0, picks = 0, hits = 0, titles = 0, zeros = 0;
      const stations = new Map(), trusted = new Map(), killers = new Map(), traps = new Map();
      let close = null, bold = null;
      const regular = [];

      for (const { id, e } of entries) {
        const [ev, day, status, list] = e, info = E[ev];
        const champion = day >= info.days;
        survived += day; available += info.days;
        if (champion) titles++;
        if (day === 0) zeros++;

        const depth = Math.min(1, day / info.days);
        const best = stations.get(ev);
        if (!best) stations.set(ev, { ev, depth, champion, zero: day === 0 });
        else if (depth > best.depth) Object.assign(best, { depth, champion, zero: day === 0 });

        if (!champion && !info.final && day > 0 &&
            (!close || depth > close.depth || (depth === close.depth && info.days > close.days))) {
          close = { ev, id, depth, day, days: info.days, station: info.name, tour: info.tour };
        }
        for (const x of picksOf(e)) {
          picks++; if (x.won) hits++;
          const t = trusted.get(x.p) || { n: 0, w: 0 };
          t.n++; if (x.won) t.w++;
          trusted.set(x.p, t);
          if (info.final) continue;
          regular.push(x);
          if (x.won && slots.get(x.slot).total >= MIN_PICKS && (!bold || share(x) < bold.share)) {
            bold = { share: share(x), player: name(x.p), station: info.name, tour: info.tour, day: x.day + 1, id };
          }
        }
        const failed = list[day];
        // 杀手：你选的球员输球(-2)或退赛(-1)带你出局；和杀手榜一样不含年终总决赛
        if ((status === -2 || status === -1) && failed >= 0 && !info.final) {
          const k = traps.get(failed) || { n: 0, w: 0 };
          k.n++;
          traps.set(failed, k);
        }
        // 克星：赢下你所选球员的对手
        if (status === -2 && failed >= 0 && info.losses[failed] !== undefined) {
          const k = killers.get(info.losses[failed]) || { n: 0, w: 0 };
          k.n++;
          killers.set(info.losses[failed], k);
        }
      }

      // 取最好的账号：2026 比名次，2025 只有百分位
      const better = (a, b) => year === '2026'
        ? (D.users[b].rank || 1e9) < (D.users[a].rank || 1e9)
        : (D.users[b].p[year] || 0) > (D.users[a].p[year] || 0);
      const pctId = accounts.reduce((a, b) => (better(a, b) ? b : a));
      let style = null;
      if (regular.length >= MIN_PICKS) {
        const pop = mean(regular.map(share));
        const dist = popDist[year];
        const meter = Math.round(dist.filter(v => v > pop).length / dist.length * 100);
        style = { meter, pop: Math.round(pop * 100), type: meter < 30 ? 'mainstream' : meter < 70 ? 'steady' : 'hunter' };
      }
      return {
        accounts, entries: entries.length,
        stations: [...stations.values()].sort((a, b) => a.ev - b.ev)
          .map(s => ({ ...s, station: E[s.ev].name, tour: E[s.ev].tour })),
        survived, available, picks, hits, titles, zeros,
        hitRate: picks ? Math.round(hits / picks * 100) : 0,
        depth: Math.round(survived / available * 100),
        firstDayRate: Math.round(zeros / entries.length * 100),
        percentile: D.users[pctId].p[year], percentileId: pctId,
        rank: year === '2026' ? D.users[pctId].rank : undefined,
        trusted: rank(trusted).slice(0, 5).map(([p, v]) => ({ name: name(p), picks: v.n, wins: v.w })),
        killers: rank(killers).slice(0, 3).map(([p, v]) => ({ name: name(p), count: v.n })),
        traps: rank(traps).map(([p, v]) => ({ name: name(p), count: v.n, picks: trusted.get(p).n })),
        niche: year === '2026' ? niche(accounts) : [],
        close, bold, style, regular,
      };
    }

    function soulmate(ids, cur) {
      if (!cur || cur.regular.length < MIN_PICKS) return null;
      const mine = new Map();  // slot -> {total, by: player -> {n, won}}
      for (const x of cur.regular) {
        let s = mine.get(x.slot);
        if (!s) mine.set(x.slot, s = { total: 0, by: new Map() });
        s.total++;
        const v = s.by.get(x.p) || { n: 0, won: x.won };
        v.n++;
        s.by.set(x.p, v);
      }
      let myNorm = 0;
      for (const [slot, s] of mine) for (const [p, v] of s.by) myNorm += (v.n * weight({ slot, p })) ** 2;
      myNorm = Math.sqrt(myNorm);

      let best = null;
      for (const [uid, picks] of Object.entries(bySeason['2026'])) {
        if (ids.includes(uid) || picks.length < MIN_PICKS) continue;
        let shared = 0, agree = 0, dot = 0;
        for (const x of picks) {
          const s = mine.get(x.slot);
          if (!s) continue;
          shared++;
          const v = s.by.get(x.p);
          if (v) { agree += v.n / s.total; dot += v.n * weight(x) ** 2; }
        }
        if (shared < MIN_PICKS) continue;
        const score = dot / (myNorm * norm[uid]);
        if (!best || score > best.score) best = { id: uid, score, shared, agreement: Math.round(agree / shared * 100) };
      }
      if (!best) return null;

      let win = null, fall = null;
      for (const x of bySeason['2026'][best.id]) {
        const v = mine.get(x.slot)?.by.get(x.p);
        if (!v) continue;
        const moment = { player: name(x.p), station: E[x.ev].name, tour: E[x.ev].tour, day: x.day + 1, share: share(x) };
        if (x.won && v.won && (!win || moment.share < win.share)) win = moment;
        if (!x.won && !v.won) fall = moment;  // 取赛季里最后一次
      }
      return { ...best, name: D.users[best.id].n, win, fall };
    }

    function compare(prev, cur) {
      if (!prev || !cur || prev.stations.length < MIN_STATIONS || cur.stations.length < MIN_STATIONS) return null;
      const metric = (key, tol, lowerIsBetter) => {
        const d = (cur[key] - prev[key]) * (lowerIsBetter ? -1 : 1);
        return { key, prev: prev[key], cur: cur[key], result: d > tol ? 'better' : d < -tol ? 'worse' : 'flat' };
      };
      const metrics = [metric('hitRate', 2), metric('depth', 3), metric('firstDayRate', 3, true), metric('percentile', 3)];
      const net = metrics.reduce((n, m) => n + (m.result === 'better' ? 1 : m.result === 'worse' ? -1 : 0), 0);
      const verdict = net >= 3 ? 'allUp' : net >= 1 ? 'up' : net === 0 ? 'flat' : net >= -2 ? 'dip' : 'down';
      let style = null;
      if (prev.style && cur.style) {
        const d = cur.style.meter - prev.style.meter;
        const before = prev.trusted.map(t => t.name);
        style = {
          direction: d >= 15 ? 'contrarian' : d <= -15 ? 'mainstream' : 'stable',
          prev: prev.style, cur: cur.style,
          trustedPrev: before[0], trustedCur: cur.trusted[0].name,
          kept: cur.trusted.filter(t => before.includes(t.name)).length,
        };
      }
      return { metrics, verdict, style };
    }

    function report(ids) {
      const cur = season(ids, '2026');
      if (!cur) return null;
      const prev = season(ids, '2025');
      return {
        ids, names: ids.map(id => D.users[id].n), cur, prev,
        vs: compare(prev, cur), mate: soulmate(ids, cur),
      };
    }

    return { report };
  }

  const api = { create };
  if (typeof module !== 'undefined') module.exports = api;
  else root.WrappedStats = api;
})(this);
