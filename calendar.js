(function () {
  var DATA = window.CAL_DATA || { semesters: [] };
  var root = document.getElementById('cal');
  if (!root) return;
  var sems = (DATA.semesters || []).slice().sort(function (a, b) { return a.start < b.start ? -1 : 1; });
  if (!sems.length) { root.classList.add('cal-empty'); return; }

  var sel = document.getElementById('calSem');
  var nowBox = document.getElementById('calNow');
  var nextBox = document.getElementById('calNext');
  var weeksBox = document.getElementById('calWeeks');
  var foot = document.getElementById('calFoot');
  var WD = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];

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

  function render() {
    var s = byId(sel.value);
    var t = TODAY;
    nowBox.textContent = '';
    nextBox.textContent = '';
    weeksBox.textContent = '';

    var inThis = inRange(t, s.start, s.end);
    var week = null;
    if (inThis) {
      for (var i = 0; i < s.weeks.length; i++) {
        if (inRange(t, s.weeks[i].start, s.weeks[i].end)) { week = s.weeks[i]; break; }
      }
    }

    // 当前状态行
    if (inThis && week) {
      var label = week.num ? '第 ' + week.num + ' 周' : week.label;
      nowBox.appendChild(el('span', 'cal-big', label));
      var sub = el('span', 'cal-now-sub', fmt(t) + ' ' + WD[t.getDay()] + ' · ' + s.name + ' · 本周 ' + fmtRange(week.start, week.end));
      nowBox.appendChild(sub);
    } else if (inThis) {
      nowBox.appendChild(el('span', 'cal-big', '假期中'));
      nowBox.appendChild(el('span', 'cal-now-sub', fmt(t) + ' ' + WD[t.getDay()] + ' · ' + s.name + ' · 校历周次已结束'));
    } else if (parse(s.start) > t) {
      var left = daysFrom(s.start);
      nowBox.appendChild(el('span', 'cal-big', '距开学还有 ' + left + ' 天'));
      nowBox.appendChild(el('span', 'cal-now-sub', s.name + ' · ' + fmtRange(s.start, s.end)));
    } else {
      nowBox.appendChild(el('span', 'cal-big', '这个学期已经结束'));
      nowBox.appendChild(el('span', 'cal-now-sub', s.name + ' · ' + fmtRange(s.start, s.end)));
    }
    // 正在放假？
    if (inThis) {
      var act = (s.events || []).filter(function (e) {
        return e.kind === 'holiday' && inRange(t, e.date, e.end);
      })[0];
      if (act) nowBox.appendChild(el('span', 'cal-pill hol', '正在放假：' + act.title));
    }

    // 接下来
    var upcoming = (s.events || []).filter(function (e) { return parse(e.end) >= t; }).slice(0, 5);
    if (inThis && upcoming.length) {
      nextBox.appendChild(el('b', null, '接下来'));
      upcoming.forEach(function (e) {
        var txt;
        if (inRange(t, e.date, e.end)) txt = '进行中';
        else { var n = daysFrom(e.date); txt = n <= 0 ? '今天' : '还有 ' + n + ' 天'; }
        var chip = el('span', 'n' + (txt === '进行中' ? ' soon' : ''), fmtRange(e.date, e.end) + ' ' + e.title + '（' + txt + '）');
        nextBox.appendChild(chip);
      });
    }

    // 周列表
    s.weeks.forEach(function (w) {
      var cls = 'cal-wk';
      if (inThis) {
        if (inRange(t, w.start, w.end)) cls += ' cur';
        else if (parse(w.end) < t) cls += ' past';
      } else if (parse(w.end) < t) cls += ' past';
      var rowDiv = el('div', cls);
      var side = el('div', 'cal-wk-side');
      side.appendChild(el('b', null, w.num ? '第 ' + w.num + ' 周' : w.label));
      side.appendChild(el('span', null, (parse(w.start).getMonth() + 1) + '/' + parse(w.start).getDate() + '–' + (parse(w.end).getMonth() + 1) + '/' + parse(w.end).getDate()));
      rowDiv.appendChild(side);
      var evs = el('div', 'cal-wk-evs');
      var hit = (s.events || []).filter(function (e) { return e.date <= w.end && e.end >= w.start; });
      hit.forEach(function (e) {
        var c = el('span', 'cal-ev k-' + e.kind);
        c.appendChild(el('i', null, fmtRange(e.date, e.end)));
        c.appendChild(document.createTextNode(e.title));
        evs.appendChild(c);
      });
      (w.notes || []).forEach(function (n) {
        if (!/\d/.test(n)) {
          var p = el('span', 'cal-note', '备注：' + n);
          evs.appendChild(p);
        }
      });
      if (!evs.childNodes.length) evs.appendChild(el('span', 'cal-wk-empty', '—'));
      rowDiv.appendChild(evs);
      weeksBox.appendChild(rowDiv);
    });

    foot.textContent = '';
    foot.appendChild(document.createTextNode('数据来自 '));
    var a = el('a', null, '北语官网「北语校历」');
    a.href = DATA.source || 'https://www.blcu.edu.cn/byxl.htm';
    a.target = '_blank'; a.rel = 'noopener';
    foot.appendChild(a);
    foot.appendChild(document.createTextNode(' · 更新于 ' + (DATA.updated || '未知') + ' · 按打开页面的日期自动定位当前学期；学校临时调整的，以学校通知为准。'));
  }

  sel.addEventListener('change', render);
  var tbtn = document.getElementById('calToday');
  if (tbtn) tbtn.addEventListener('click', function () { sel.value = curId; render(); });
  render();
})();
