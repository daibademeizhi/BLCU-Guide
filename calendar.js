(function () {
  var DATA = window.CAL_DATA || { semesters: [] };
  var root = document.getElementById('cal');
  if (!root) return;
  var sems = (DATA.semesters || []).slice().sort(function (a, b) { return a.start < b.start ? -1 : 1; });
  if (!sems.length) { root.classList.add('cal-empty'); return; }

  var sel = document.getElementById('calSem');
  var nowBox = document.getElementById('calNow');
  var grid = document.getElementById('calGrid');
  var titleEl = document.getElementById('calTitle');
  var sideEl = document.getElementById('calSide');
  var foot = document.getElementById('calFoot');
  var prevBtn = document.getElementById('calPrev');
  var nextBtn = document.getElementById('calNextM');
  var todayBtn = document.getElementById('calToday');
  var WD = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  var HIDDEN_KEY = 'blcuCalHiddenKinds';
  var hidden = {};
  try {
    var savedHidden = window.localStorage && window.localStorage.getItem(HIDDEN_KEY);
    if (savedHidden) {
      var arr = JSON.parse(savedHidden);
      if (Array.isArray(arr)) arr.forEach(function (k) { if (typeof k === 'string') hidden[k] = true; });
    }
  } catch (e) {}
  function saveHidden() {
    try {
      var ks = [];
      for (var k in hidden) if (hidden[k]) ks.push(k);
      window.localStorage.setItem(HIDDEN_KEY, JSON.stringify(ks));
    } catch (e) {}
  }
  function visible(e) { return !hidden[e.kind]; }

  function pad(n) { return n < 10 ? '0' + n : '' + n; }
  function isoOf(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function parse(s) { var p = String(s).split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function fmt(d) { return (d.getMonth() + 1) + '月' + d.getDate() + '日'; }
  function fmtRange(a, b) {
    if (a === b) return fmt(parse(a));
    var da = parse(a), db = parse(b);
    if (da.getFullYear() === db.getFullYear() && da.getMonth() === db.getMonth())
      return (da.getMonth() + 1) + '月' + da.getDate() + '日—' + db.getDate() + '日';
    return (da.getMonth() + 1) + '月' + da.getDate() + '日—' + (db.getMonth() + 1) + '月' + db.getDate() + '日';
  }
  function today0() { var d = new Date(); d.setHours(0, 0, 0, 0); return d; }
  var TODAY = today0();
  var TODAY_ISO = isoOf(TODAY);
  function daysFrom(s) { return Math.round((parse(s) - TODAY) / 86400000); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function inRange(s, a, b) { return parse(a) <= s && s <= parse(b); }

  function findCurrent() {
    for (var i = 0; i < sems.length; i++) {
      if (inRange(TODAY, sems[i].start, sems[i].end)) return sems[i];
    }
    var up = sems.filter(function (s) { return parse(s.start) > TODAY; });
    if (up.length) return up[0];
    return sems[sems.length - 1];
  }
  var curId = findCurrent().id;

  sems.forEach(function (s) {
    var o = el('option', null, s.name + (s.id === curId ? '（当前）' : ''));
    o.value = s.id;
    sel.appendChild(o);
  });
  sel.value = curId;

  function byId(id) { for (var i = 0; i < sems.length; i++) if (sems[i].id === id) return sems[i]; return sems[0]; }
  function monthIdx(d) { return d.getFullYear() * 12 + d.getMonth(); }
  function semMonths(s) {
    var st = parse(s.start), en = parse(s.end);
    var a = monthIdx(st);
    var dim = new Date(st.getFullYear(), st.getMonth() + 1, 0).getDate();
    if (dim - st.getDate() < 4) a += 1;
    return [a, monthIdx(en)];
  }
  function clampMonth(s, idx) {
    var mm = semMonths(s);
    if (idx < mm[0]) return mm[0];
    if (idx > mm[1]) return mm[1];
    return idx;
  }
  function shortTitle(t) {
    return String(t).replace(/^全校学生/, '').replace('放寒假', '寒假').replace('放暑假', '暑假')
      .replace('读书实践周', '实践周').replace('中国本科生领取教材', '领教材');
  }

  var viewY = 0, viewM = 0;
  function setViewFromIdx(idx) { viewY = Math.floor(idx / 12); viewM = idx % 12; }

  function renderWeekHead() {
    ['', '一', '二', '三', '四', '五', '六', '日'].forEach(function (t) {
      grid.appendChild(el('div', 'cal-wd', t));
    });
  }

  function renderMonth(s) {
    var first = new Date(viewY, viewM, 1);
    var lead = (first.getDay() + 6) % 7;
    var dim = new Date(viewY, viewM + 1, 0).getDate();
    var rows = Math.ceil((lead + dim) / 7);
    var monthStartIso = isoOf(new Date(viewY, viewM, 1));
    var monthEndIso = isoOf(new Date(viewY, viewM, dim));
    var cur = new Date(viewY, viewM, 1 - lead);

    grid.textContent = '';
    renderWeekHead();
    titleEl.textContent = viewY + '年 ' + (viewM + 1) + '月';

    for (var r = 0; r < rows; r++) {
      var wStart = new Date(cur.getFullYear(), cur.getMonth(), cur.getDate() + r * 7);
      var wEnd = new Date(wStart.getFullYear(), wStart.getMonth(), wStart.getDate() + 6);
      var wKey = isoOf(wStart);
      var semWeek = null;
      for (var wi = 0; wi < s.weeks.length; wi++) if (s.weeks[wi].start === wKey) { semWeek = s.weeks[wi]; break; }
      var isCurWeek = TODAY >= wStart && TODAY <= wEnd;
      var wc = el('div', 'cal-wkcell' + (isCurWeek ? ' cur' : ''));
      if (semWeek) wc.textContent = semWeek.num ? '第' + semWeek.num + '周' : semWeek.label;
      grid.appendChild(wc);

      for (var d = 0; d < 7; d++) {
        var date = new Date(wStart.getFullYear(), wStart.getMonth(), wStart.getDate() + d);
        var iso = isoOf(date);
        var inThisMonth = date.getMonth() === viewM;
        var inSem = iso >= s.start && iso <= s.end;
        var evs = (s.events || []).filter(function (e) { return visible(e) && e.date <= iso && e.end >= iso; });
        var hasHol = evs.some(function (e) { return e.kind === 'holiday'; });
        var cls = 'cal-day';
        if (!inThisMonth) cls += ' out';
        if (!inSem) cls += ' dim';
        if (hasHol) cls += ' hol';
        if (iso === TODAY_ISO) cls += ' today';
        var cell = el('div', cls);
        cell.appendChild(el('div', 'cal-dnum', String(date.getDate())));
        evs.forEach(function (e) {
          var chip = el(e.url ? 'a' : 'span', 'cal-dev k-' + e.kind, shortTitle(e.title));
          if (e.url) { chip.href = e.url; chip.target = '_blank'; chip.rel = 'noopener noreferrer'; }
          chip.title = fmtRange(e.date, e.end) + ' ' + e.title;
          cell.appendChild(chip);
        });
        grid.appendChild(cell);
      }
    }

    // 右侧：本月安排
    sideEl.textContent = '';
    var card = el('div', 'cal-card');
    card.appendChild(el('h4', null, '这个月的安排'));
    var list = (s.events || []).filter(function (e) { return visible(e) && e.date <= monthEndIso && e.end >= monthStartIso; });
    if (!list.length) card.appendChild(el('p', 'cal-empty-side', '这个月没有特殊安排，照常过日子。'));
    list.forEach(function (e) {
      var li = el('div', 'cal-li');
      li.appendChild(el('i', null, fmtRange(e.date, e.end)));
      var b = el('b', null);
      b.appendChild(el('span', 'kdot k-' + e.kind));
      if (e.url) {
        var a = el('a', null, e.title);
        a.href = e.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
        b.appendChild(a);
      } else {
        b.appendChild(document.createTextNode(e.title));
      }
      li.appendChild(b);
      card.appendChild(li);
    });
    sideEl.appendChild(card);
    var card2 = el('div', 'cal-card');
    card2.appendChild(el('h4', null, '怎么看这张表'));
    card2.appendChild(el('p', 'cal-empty-side', '一格里是一天；左边一列是第几周。今天有黑框，当前周是橙色。带颜色的条是当天的事，鼠标停在上面能看到完整日期。点上方的「显示内容」色块可以隐藏或显示某一类，只记在这台设备的浏览器里。'));
    sideEl.appendChild(card2);
  }

  function render() {
    var s = byId(sel.value);
    var t = TODAY;
    nowBox.textContent = '';

    var inThis = inRange(t, s.start, s.end);
    var week = null;
    if (inThis) {
      for (var i = 0; i < s.weeks.length; i++) {
        if (inRange(t, s.weeks[i].start, s.weeks[i].end)) { week = s.weeks[i]; break; }
      }
    }
    if (inThis && week) {
      var label = week.num ? '第 ' + week.num + ' 周' : week.label;
      nowBox.appendChild(el('span', 'cal-big', label));
      nowBox.appendChild(el('span', 'cal-now-sub', fmt(t) + ' ' + WD[t.getDay()] + ' · ' + s.name + ' · 本周 ' + fmtRange(week.start, week.end)));
    } else if (inThis) {
      nowBox.appendChild(el('span', 'cal-big', '假期中'));
      nowBox.appendChild(el('span', 'cal-now-sub', fmt(t) + ' ' + WD[t.getDay()] + ' · ' + s.name + ' · 校历周次已结束'));
    } else if (parse(s.start) > t) {
      nowBox.appendChild(el('span', 'cal-big', '距开学还有 ' + daysFrom(s.start) + ' 天'));
      nowBox.appendChild(el('span', 'cal-now-sub', s.name + ' · ' + fmtRange(s.start, s.end)));
    } else {
      nowBox.appendChild(el('span', 'cal-big', '这个学期已经结束'));
      nowBox.appendChild(el('span', 'cal-now-sub', s.name + ' · ' + fmtRange(s.start, s.end)));
    }
    if (inThis) {
      var act = (s.events || []).filter(function (e) { return visible(e) && e.kind === 'holiday' && inRange(t, e.date, e.end); })[0];
      if (act) nowBox.appendChild(el('span', 'cal-pill hol', '正在放假：' + act.title));
      var upcoming = (s.events || []).filter(function (e) { return visible(e) && parse(e.end) >= t; });
      if (upcoming.length) {
        var e0 = upcoming[0];
        var txt;
        if (inRange(t, e0.date, e0.end)) txt = '进行中';
        else { var n = daysFrom(e0.date); txt = n <= 0 ? '今天' : '还有 ' + n + ' 天'; }
        var line = el('span', 'cal-nextline');
        line.appendChild(el('b', null, '接下来'));
        line.appendChild(el('span', 'n', fmtRange(e0.date, e0.end) + ' ' + e0.title + '（' + txt + '）'));
        nowBox.appendChild(line);
      }
    }

    var mm = semMonths(s);
    var btnP = prevBtn, btnN = nextBtn;
    titleEl.textContent = '';
    renderMonth(s);
    btnP.disabled = (monthIdx(new Date(viewY, viewM, 1)) <= mm[0]);
    btnN.disabled = (monthIdx(new Date(viewY, viewM, 1)) >= mm[1]);

    foot.textContent = '';
    foot.appendChild(document.createTextNode('数据来自 '));
    var a = el('a', null, '北语官网「北语校历」');
    a.href = DATA.source || 'https://www.blcu.edu.cn/byxl.htm';
    a.target = '_blank'; a.rel = 'noopener';
    foot.appendChild(a);
    foot.appendChild(document.createTextNode(' · 考试与校园通知的日期综合自首页「校园信息板」和「语言考试速查」，点带下划线的条目看官方原文 · 更新于 ' + (DATA.updated || '未知') + ' · 按打开页面的日期自动定位当前学期；学校临时调整的，以学校通知为准。'));
  }

  sel.addEventListener('change', function () {
    var s = byId(sel.value);
    setViewFromIdx(clampMonth(s, monthIdx(TODAY)));
    render();
  });
  prevBtn.addEventListener('click', function () {
    var s = byId(sel.value);
    setViewFromIdx(clampMonth(s, monthIdx(new Date(viewY, viewM, 1)) - 1));
    render();
  });
  nextBtn.addEventListener('click', function () {
    var s = byId(sel.value);
    setViewFromIdx(clampMonth(s, monthIdx(new Date(viewY, viewM, 1)) + 1));
    render();
  });
  if (todayBtn) todayBtn.addEventListener('click', function () {
    sel.value = curId;
    var s = byId(sel.value);
    setViewFromIdx(clampMonth(s, monthIdx(TODAY)));
    render();
  });

  var legendEl = document.getElementById('calLegend');
  var legendBtns = legendEl ? legendEl.querySelectorAll('button[data-kind]') : [];
  var resetBtn = document.getElementById('calReset');
  function syncLegend() {
    var anyOff = false;
    for (var i = 0; i < legendBtns.length; i++) {
      var k = legendBtns[i].getAttribute('data-kind');
      var off = !!hidden[k];
      if (off) anyOff = true;
      legendBtns[i].classList.toggle('off', off);
      legendBtns[i].setAttribute('aria-pressed', off ? 'false' : 'true');
    }
    if (resetBtn) resetBtn.hidden = !anyOff;
  }
  for (var li = 0; li < legendBtns.length; li++) {
    legendBtns[li].addEventListener('click', function () {
      var k = this.getAttribute('data-kind');
      if (hidden[k]) delete hidden[k]; else hidden[k] = true;
      saveHidden();
      syncLegend();
      render();
    });
  }
  if (resetBtn) resetBtn.addEventListener('click', function () {
    hidden = {};
    saveHidden();
    syncLegend();
    render();
  });
  syncLegend();

  setViewFromIdx(clampMonth(byId(sel.value), monthIdx(TODAY)));
  render();
})();
