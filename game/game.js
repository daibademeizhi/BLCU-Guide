/* ===== 小游戏：国旗猜猜看 =====
 * 数据由 build_preview.py 注入：window.FG_DATA = { flags, countries }
 * countries: [{ code, name, region, tier, p(调色板) }]
 */
(function () {
  'use strict';

  var DATA = window.FG_DATA;
  var root = document.getElementById('game');
  if (!root || !DATA || !DATA.countries || !DATA.countries.length) return;

  var COUNTRIES = DATA.countries;
  var FLAGS = DATA.flags || {};
  var QUIZ_TIERS = [1, 1, 1, 2, 2, 3, 3, 4]; /* 8 题：1-3 简单，4-5 中等，6-7 困难，第 8 最难 */
  var TIER_LABEL = { 1: '简单', 2: '中等', 3: '困难', 4: '最难' };
  var MODE_LABEL = { timed: '限时模式', quiz: '八题挑战' };
  var BEST_KEY = {
    timed: 'blcu-flag-quiz-best-timed-v1',
    quiz: 'blcu-flag-quiz-best-quiz-v1'
  };

  function $(id) { return document.getElementById(id); }

  var els = {
    start: $('fg-start'), play: $('fg-play'), result: $('fg-result'),
    bests: $('fg-bests'),
    modeLabel: $('fg-mode-label'), score: $('fg-score'), diff: $('fg-diff'),
    timerWrap: $('fg-timer-wrap'), time: $('fg-time'), timebar: $('fg-timebar'),
    progressWrap: $('fg-progress-wrap'), qnum: $('fg-qnum'), dots: $('fg-dots'),
    flag: $('fg-flag'), options: $('fg-options'), feedback: $('fg-feedback'),
    quit: $('fg-quit'),
    resultKicker: $('fg-result-kicker'), resultScore: $('fg-result-score'),
    resultUnit: $('fg-result-unit'), resultSub: $('fg-result-sub'),
    resultBest: $('fg-result-best'), review: $('fg-review'),
    again: $('fg-again'), back: $('fg-back')
  };

  var state = {
    mode: null,        /* 'timed' | 'quiz' */
    running: false,
    locked: false,
    score: 0,
    qIndex: 0,
    answers: [],       /* [{ target, chosen, correct, tier }] */
    used: {},          /* 本局已经出过的国家 code */
    current: null,     /* { target, options, tier } */
    timerId: null,
    feedbackTimer: null,
    endAt: 0,
    remaining: 60
  };

  /* ---------- 计时与难度 ---------- */
  function timeLeft() {
    return Math.max(0, (state.endAt - performance.now()) / 1000);
  }

  /* 限时模式按「已用时间」分档（倒计时 60 秒 → 0）：
   * 前 20s 简单 / 20–40s 中等 / 40–50s 困难 / 最后 10s 最难。
   * 即由易到难：开局最轻松，越到后面越冷门。 */
  function timedTier(rem) {
    var elapsed = 60 - rem;
    if (elapsed < 20) return 1;
    if (elapsed < 40) return 2;
    if (elapsed < 50) return 3;
    return 4;
  }

  function clearTimers() {
    if (state.timerId) { clearInterval(state.timerId); state.timerId = null; }
    if (state.feedbackTimer) { clearTimeout(state.feedbackTimer); state.feedbackTimer = null; }
  }

  function tick() {
    if (!state.running || state.mode !== 'timed') return;
    var rem = timeLeft();
    state.remaining = rem;
    els.time.textContent = rem.toFixed(1) + 's';
    els.timebar.style.width = Math.max(0, Math.min(100, rem / 60 * 100)) + '%';
    els.timerWrap.classList.toggle('low', rem <= 10);
    if (rem <= 0) endGame('time');
  }

  /* ---------- 出题 ---------- */
  function pickTarget(tier, used) {
    var pool = [];
    var i;
    for (i = 0; i < COUNTRIES.length; i++) {
      if (COUNTRIES[i].tier === tier && !used[COUNTRIES[i].code]) pool.push(COUNTRIES[i]);
    }
    if (!pool.length) {
      /* 这一档全部出过了：只重置这一档，继续游戏 */
      for (i = 0; i < COUNTRIES.length; i++) {
        if (COUNTRIES[i].tier === tier) delete used[COUNTRIES[i].code];
      }
      for (i = 0; i < COUNTRIES.length; i++) {
        if (COUNTRIES[i].tier === tier) pool.push(COUNTRIES[i]);
      }
    }
    if (!pool.length) pool = COUNTRIES;
    return pool[Math.floor(Math.random() * pool.length)];
  }

  function colorSim(a, b) {
    var pa = a.p || [], pb = b.p || [];
    if (!pa.length || !pb.length) return 0;
    var seen = {}, i, inter = 0;
    for (i = 0; i < pb.length; i++) seen[pb[i]] = true;
    for (i = 0; i < pa.length; i++) if (seen[pa[i]]) inter++;
    var union = pa.length + pb.length - inter;
    return union ? inter / union : 0;
  }

  function shuffle(arr) {
    for (var i = arr.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var t = arr[i]; arr[i] = arr[j]; arr[j] = t;
    }
    return arr;
  }

  /* 干扰项尽量接近，按优先级分层挑选：
   * ① 同难度档 + 同地区（国旗颜色越近越靠前，从前几名里随机）；
   * ② 同难度档的其他地区；③ 同地区且难度相邻；④ 其余（难度差距小、颜色近的优先）。
   * 这样不会出现「澳大利亚 vs 图瓦卢」这种跨档选项。 */
  function makeOptions(target) {
    var sameBoth = [], sameTier = [], sameRegionNear = [], others = [], i;
    for (i = 0; i < COUNTRIES.length; i++) {
      var c = COUNTRIES[i];
      if (c.code === target.code) continue;
      var dt = Math.abs(c.tier - target.tier);
      var cs = colorSim(c, target);
      var rnd = Math.random();
      if (dt === 0 && c.region === target.region) {
        sameBoth.push({ c: c, s: cs * 2 + rnd });
      } else if (dt === 0) {
        sameTier.push({ c: c, s: cs * 2 + rnd * 0.5 });
      } else if (c.region === target.region && dt === 1) {
        sameRegionNear.push({ c: c, s: cs * 2 + rnd });
      } else {
        others.push({
          c: c,
          s: -dt * 2 + cs * 0.5 + (c.region === target.region ? 1 : 0) + rnd * 0.5
        });
      }
    }
    var picked = [];
    function takeFrom(list, n) {
      if (n <= 0 || !list.length) return;
      list.sort(function (a, b) { return b.s - a.s; });
      var top = list.slice(0, Math.min(6, list.length));
      while (n > 0 && top.length) {
        picked.push(top.splice(Math.floor(Math.random() * top.length), 1)[0].c);
        n--;
      }
    }
    takeFrom(sameBoth, 3);
    takeFrom(sameTier, 3 - picked.length);
    takeFrom(sameRegionNear, 3 - picked.length);
    takeFrom(others, 3 - picked.length);
    return shuffle([target].concat(picked));
  }

  /* ---------- 渲染 ---------- */
  function showScreen(name) {
    els.start.hidden = name !== 'start';
    els.play.hidden = name !== 'play';
    els.result.hidden = name !== 'result';
    if (name === 'start') renderBest();
  }

  function renderOptions(options) {
    els.options.innerHTML = '';
    options.forEach(function (c, i) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'fg-opt';
      btn.setAttribute('data-code', c.code);
      var key = document.createElement('span');
      key.className = 'fg-key';
      key.textContent = 'ABCD'.charAt(i);
      var name = document.createElement('span');
      name.className = 'fg-name';
      name.textContent = c.name;
      btn.appendChild(key);
      btn.appendChild(name);
      btn.addEventListener('click', function () { answer(c); });
      els.options.appendChild(btn);
    });
  }

  function updateDots() {
    while (els.dots.children.length < QUIZ_TIERS.length) {
      var d = document.createElement('span');
      d.className = 'fg-dot';
      els.dots.appendChild(d);
    }
    Array.prototype.forEach.call(els.dots.children, function (d, i) {
      var cls = 'fg-dot';
      if (state.answers[i]) cls += state.answers[i].correct ? ' is-ok' : ' is-bad';
      else if (i === state.qIndex && state.running) cls += ' is-current';
      d.className = cls;
    });
  }

  function nextQuestion() {
    if (!state.running) return;
    var tier;
    if (state.mode === 'quiz') {
      tier = QUIZ_TIERS[state.qIndex];
    } else {
      var rem = timeLeft();
      state.remaining = rem;
      if (rem <= 0) { endGame('time'); return; }
      tier = timedTier(rem);
    }
    var target = pickTarget(tier, state.used);
    state.used[target.code] = true;
    var options = makeOptions(target);
    state.current = { target: target, options: options, tier: tier };
    state.locked = false;
    els.feedback.textContent = '';
    els.feedback.className = 'fg-feedback';
    els.score.textContent = String(state.score);
    els.diff.className = 'fg-hud-diff fg-t' + tier;
    els.diff.textContent = '难度 · ' + TIER_LABEL[tier];
    if (state.mode === 'quiz') {
      els.qnum.textContent = String(state.qIndex + 1);
      updateDots();
    }
    els.flag.src = FLAGS[target.code] || '';
    renderOptions(options);
  }

  /* ---------- 答题 ---------- */
  function answer(chosen) {
    if (!state.running || state.locked || !state.current) return;
    state.locked = true;
    var target = state.current.target;
    var correct = chosen.code === target.code;
    if (correct) state.score++;
    state.answers.push({
      target: target, chosen: chosen, correct: correct, tier: state.current.tier
    });
    els.score.textContent = String(state.score);
    els.feedback.className = 'fg-feedback ' + (correct ? 'ok' : 'bad');
    if (correct) {
      els.feedback.textContent = '答对了！';
    } else {
      els.feedback.textContent = '答错了，正确答案是：';
      var strong = document.createElement('strong');
      strong.textContent = target.name;
      els.feedback.appendChild(strong);
    }
    Array.prototype.forEach.call(els.options.querySelectorAll('.fg-opt'), function (btn) {
      btn.disabled = true;
      var code = btn.getAttribute('data-code');
      if (code === target.code) btn.classList.add('is-correct');
      else if (code === chosen.code) btn.classList.add('is-wrong');
    });
    if (state.mode === 'quiz') updateDots();

    state.feedbackTimer = setTimeout(function () {
      state.feedbackTimer = null;
      if (!state.running) return;
      state.qIndex++;
      if (state.mode === 'quiz') {
        if (state.qIndex >= QUIZ_TIERS.length) endGame('done');
        else nextQuestion();
      } else {
        if (timeLeft() <= 0) endGame('time');
        else nextQuestion();
      }
    }, correct ? 900 : 1500);
  }

  /* ---------- 最佳纪录 ---------- */
  function getBest(mode) {
    try {
      var v = parseInt(window.localStorage.getItem(BEST_KEY[mode]), 10);
      return isNaN(v) ? null : v;
    } catch (e) {
      return null;
    }
  }

  function saveBest(mode, score, eligible) {
    var best = getBest(mode);
    var isNew = false;
    if (eligible && (best === null || score > best)) {
      isNew = score > 0 && (best === null || score > best);
      best = score;
      try { window.localStorage.setItem(BEST_KEY[mode], String(score)); } catch (e) { /* file:// 下可能不可用 */ }
    }
    return { best: best, isNew: isNew };
  }

  function renderBest() {
    var t = getBest('timed'), q = getBest('quiz');
    if (t === null && q === null) {
      els.bests.textContent = '还没有纪录，选一个模式开始吧。';
      return;
    }
    els.bests.textContent = '最佳纪录：限时模式 ' + (t === null ? '—' : t + ' 题') +
      ' · 八题挑战 ' + (q === null ? '—' : q + ' / 8');
  }

  /* ---------- 结算 ---------- */
  function renderReview() {
    els.review.innerHTML = '';
    var title = document.createElement('div');
    title.className = 'fg-review-title';
    var wrong = state.answers.filter(function (a) { return !a.correct; });
    if (!state.answers.length) {
      title.textContent = '这一局没有答题。';
      els.review.appendChild(title);
      return;
    }
    if (!wrong.length) {
      title.textContent = '全部答对，没有错题。';
      els.review.appendChild(title);
      return;
    }
    title.textContent = '错题回顾（' + wrong.length + ' 题）';
    els.review.appendChild(title);
    wrong.slice(0, 12).forEach(function (a) {
      var row = document.createElement('div');
      row.className = 'fg-review-row';
      var img = document.createElement('img');
      img.src = FLAGS[a.target.code] || '';
      img.alt = '国旗';
      var txt = document.createElement('div');
      var name = document.createElement('strong');
      name.textContent = a.target.name;
      var picked = document.createElement('span');
      picked.textContent = '你选了：' + a.chosen.name;
      txt.appendChild(name);
      txt.appendChild(picked);
      row.appendChild(img);
      row.appendChild(txt);
      els.review.appendChild(row);
    });
    if (wrong.length > 12) {
      var more = document.createElement('div');
      more.className = 'fg-review-more';
      more.textContent = '还有 ' + (wrong.length - 12) + ' 题没列出';
      els.review.appendChild(more);
    }
  }

  function endGame(reason) {
    if (!state.running) return;
    state.running = false;
    state.locked = true;
    clearTimers();
    var total = state.answers.length;
    var acc = total ? Math.round(state.score / total * 100) : 0;
    var isTimed = state.mode === 'timed';
    var kicker, unit, sub;
    if (isTimed) {
      kicker = reason === 'time' ? '时间到！' : '本局结束';
      unit = '题答对';
      sub = total ? ('共答 ' + total + ' 题 · 正确率 ' + acc + '%') : '这一局还没答题。';
    } else {
      kicker = reason === 'done' ? '八题完成！' : '本局结束';
      unit = '/ 8 题';
      sub = '正确率 ' + acc + '%' + (state.score === 8 ? ' · 全对！' : '');
    }
    els.resultKicker.textContent = kicker;
    els.resultScore.textContent = String(state.score);
    els.resultUnit.textContent = unit;
    els.resultSub.textContent = sub;
    /* 只有完整打完（60 秒时间到 / 8 题全部答完）才计入最佳纪录，中途「结束本局」不算 */
    var res = saveBest(state.mode, state.score, isTimed ? reason === 'time' : reason === 'done');
    var bestText = isTimed
      ? '限时模式最佳：' + (res.best === null ? '—' : res.best + ' 题')
      : '八题挑战最佳：' + (res.best === null ? '—' : res.best + ' / 8');
    els.resultBest.textContent = (res.isNew ? '🎉 新纪录！ ' : '') + bestText;
    els.resultBest.className = 'fg-result-best' + (res.isNew ? ' is-new' : '');
    renderReview();
    showScreen('result');
  }

  /* ---------- 流程 ---------- */
  function startGame(mode) {
    clearTimers();
    state.mode = mode;
    state.running = true;
    state.locked = false;
    state.score = 0;
    state.qIndex = 0;
    state.answers = [];
    state.used = {};
    state.current = null;
    state.endAt = 0;
    state.remaining = 60;
    els.score.textContent = '0';
    els.feedback.textContent = '';
    els.feedback.className = 'fg-feedback';
    els.modeLabel.textContent = MODE_LABEL[mode];
    var isTimed = mode === 'timed';
    els.timerWrap.hidden = !isTimed;
    els.progressWrap.hidden = isTimed;
    if (isTimed) {
      state.endAt = performance.now() + 60000;
      els.time.textContent = '60.0s';
      els.timebar.style.width = '100%';
      els.timerWrap.classList.remove('low');
      state.timerId = setInterval(tick, 100);
    }
    showScreen('play');
    if (isTimed) tick();
    if (state.running) nextQuestion();
  }

  Array.prototype.forEach.call(root.querySelectorAll('.fg-mode'), function (btn) {
    btn.addEventListener('click', function () { startGame(btn.getAttribute('data-mode')); });
  });
  els.quit.addEventListener('click', function () { if (state.running) endGame('quit'); });
  els.again.addEventListener('click', function () { if (state.mode) startGame(state.mode); });
  els.back.addEventListener('click', function () {
    clearTimers();
    state.running = false;
    state.locked = false;
    state.mode = null;
    state.current = null;
    showScreen('start');
  });

  /* 键盘：1-4 或 A-D 作答 */
  document.addEventListener('keydown', function (e) {
    if (!state.running || state.locked) return;
    var tag = (e.target && e.target.tagName) || '';
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    var k = e.key.toLowerCase();
    var idx = -1;
    if (k === '1' || k === 'a') idx = 0;
    else if (k === '2' || k === 'b') idx = 1;
    else if (k === '3' || k === 'c') idx = 2;
    else if (k === '4' || k === 'd') idx = 3;
    if (idx >= 0 && state.current && state.current.options[idx]) {
      e.preventDefault();
      answer(state.current.options[idx]);
    }
  });

  renderBest();
})();
