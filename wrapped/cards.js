/* 分享图片：Canvas 直接画 1080×1920，不依赖第三方库。 */
window.WrappedCards = (function () {
  const W = 1080, H = 1920, PAD = 96;
  const FONT = '-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei","Noto Sans SC",sans-serif';
  const THEME = {
    summary: ['#0f1a14', '#f6f3ea', '#d7f23c'],
    type: ['#1e6b3c', '#f2ffe8', '#d7f23c'],
    growth: ['#2456c8', '#ffffff', '#d7f23c'],
    mate: ['#b5451f', '#fff6ec', '#d7f23c'],
  };

  function draw(kind, R, L) {
    const canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    const g = canvas.getContext('2d');
    const [bg, fg, accent] = THEME[kind];
    g.fillStyle = bg; g.fillRect(0, 0, W, H);

    // 装饰：右上角网球线
    g.strokeStyle = accent; g.globalAlpha = .18; g.lineWidth = 46;
    for (const r of [250, 380, 510]) { g.beginPath(); g.arc(W, 0, r, 0, Math.PI * 2); g.stroke(); }
    g.globalAlpha = 1;

    // 超宽文字自动缩小
    const text = (s, x, y, size, { color = fg, weight = 600, align = 'left', max = W - PAD * 2, alpha = 1 } = {}) => {
      do { g.font = `${weight} ${size}px ${FONT}`; } while (g.measureText(s).width > max && --size > 20);
      g.fillStyle = color; g.textAlign = align; g.globalAlpha = alpha;
      g.fillText(s, x, y); g.globalAlpha = 1;
    };
    const rule = y => { g.fillStyle = fg; g.fillRect(PAD, y, W - PAD * 2, 4); };
    const cells = (items, y) => items.forEach(([label, value], i) => {
      const x = PAD + (i % 2) * 460, top = y + Math.floor(i / 2) * 200;
      text(label, x, top, 36, { alpha: .7, max: 420 });
      text(value, x, top + 92, 80, { weight: 900, max: 420 });
    });

    const c = R.cur;
    const names = R.names.length > 2 ? `${R.names[0]} 等 ${R.names.length} 个账号` : R.names.join(' + ');
    text('签表幸存者 · 2026 年报', PAD, 170, 38, { color: accent, weight: 800 });
    text(names, PAD, 250, 52, { weight: 800 });

    if (kind === 'summary') {
      text('超过', PAD, 470, 72, { weight: 800 });
      text(`${c.percentile}%`, PAD, 720, 260, { color: accent, weight: 900 });
      text('的幸存者', PAD, 820, 72, { weight: 800 });
      rule(900);
      cells([['参赛', `${c.stations.length} 站`], ['存活', `${c.survived} 天`], ['命中率', `${c.hitRate}%`], ['夺冠', `${c.titles} 次`]], 980);
      rule(1400);
      text('最信任的球员', PAD, 1480, 36, { alpha: .7 });
      text(c.trusted[0].name, PAD, 1590, 90, { weight: 900 });
      if (c.style) text(`幸存者类型 · ${L.TYPE[c.style.type]}`, PAD, 1690, 46, { color: accent, weight: 800 });
    }

    if (kind === 'type') {
      text('我的幸存者类型', PAD, 520, 56, { alpha: .8 });
      text(L.TYPE[c.style.type], PAD, 760, 200, { color: accent, weight: 900 });
      const x = PAD, w = W - PAD * 2, y = 920;
      g.fillStyle = fg; g.globalAlpha = .25; g.fillRect(x, y, w, 24); g.globalAlpha = 1;
      g.fillStyle = accent; g.beginPath(); g.arc(x + w * c.style.meter / 100, y + 12, 34, 0, Math.PI * 2); g.fill();
      text('随波逐流', x, y + 100, 34, { alpha: .75 });
      text('特立独行', x + w, y + 100, 34, { align: 'right', alpha: .75 });
      text(`比 ${c.style.meter}% 的幸存者更特立独行`, PAD, 1200, 60, { weight: 800 });
      if (c.bold) {
        rule(1320);
        text('最大胆的一次', PAD, 1410, 36, { alpha: .7 });
        text(`${c.bold.station} · ${c.bold.player}`, PAD, 1520, 80, { weight: 900 });
        text(`只有 ${L.pct(c.bold.share)} 的人和我一样`, PAD, 1610, 46);
      }
    }

    if (kind === 'growth') {
      text('和去年的自己比', PAD, 470, 52, { alpha: .8 });
      text(L.VERDICT[R.vs.verdict], PAD, 680, 170, { color: accent, weight: 900 });
      rule(780);
      text('2025', 680, 860, 36, { align: 'right', alpha: .7 });
      text('2026', W - PAD, 860, 36, { align: 'right', alpha: .7 });
      R.vs.metrics.forEach((m, i) => {
        const y = 980 + i * 150;
        text(L.LABEL[m.key], PAD, y, 46, { max: 380 });
        text(`${m.prev}%`, 680, y, 52, { align: 'right', alpha: .7 });
        text(`${m.cur}%`, W - PAD, y, 76, { align: 'right', weight: 900 });
      });
    }

    if (kind === 'mate') {
      const m = R.mate;
      text('我的灵魂搭档', PAD, 520, 56, { alpha: .8 });
      text(m.name, PAD, 730, 150, { color: accent, weight: 900 });
      text(`${m.agreement}%`, PAD, 1040, 230, { weight: 900 });
      text(`${m.shared} 个共同比赛日里的选择重合`, PAD, 1130, 46);
      if (m.win) {
        rule(1250);
        text('最默契的一次', PAD, 1340, 36, { alpha: .7 });
        text(`${m.win.station} · ${m.win.player}`, PAD, 1450, 80, { weight: 900 });
        text(`全场只有 ${L.pct(m.win.share)} 的人这么选`, PAD, 1540, 46);
      }
    }

    text('每一场，都是生死之战', PAD, H - 130, 36, { alpha: .65 });
    // 图片传出去后别人能找到入口
    if (location.protocol.startsWith('http')) {
      text(location.host + location.pathname.replace(/index\.html$/, ''), PAD, H - 70, 30, { alpha: .5 });
    }
    return canvas;
  }

  return { draw };
})();
