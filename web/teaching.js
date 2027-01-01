/* 教学中心页：教学四库 / 成绩系统 / 错题单 / 千人千卷出卷（纯原生 JS） */
(function () {
  'use strict';

  var TABS = [
    { id: 'libraries', label: '教学四库' },
    { id: 'scores', label: '成绩系统' },
    { id: 'wrong', label: '错题单' },
    { id: 'papers', label: '千人千卷出卷' }
  ];

  var st = {
    overview: null,
    tab: 'libraries',
    lib: 'questions',
    libPath: '',
    libData: null,
    libLoading: false,
    scores: null,
    scoresLoading: false,
    papers: null,
    papersLoading: false,
    currentStudent: '',
    wrong: null,
    wrongLoading: false,
    paper: null,
    paperLoading: false,
    scoreQuery: ''
  };

  function $(sel, root) { return (root || document).querySelector(sel); }
  function esc(v) {
    return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function toast(msg) {
    var el = $('#toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.hidden = true; }, 2600);
  }
  function fmtSize(n) {
    if (n === null || n === undefined) return '—';
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }
  function fmtMtime(s) {
    if (!s) return '';
    return s.replace('T', ' ').slice(0, 16);
  }
  function apiGet(path, params) {
    var url = new URL(path, location.origin);
    Object.keys(params || {}).forEach(function (k) {
      var v = params[k];
      if (v !== null && v !== undefined && v !== '') url.searchParams.set(k, v);
    });
    return fetch(url.toString(), { credentials: 'same-origin' }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) {
          var err = new Error(data.error || ('请求失败（' + res.status + '）'));
          err.status = res.status;
          throw err;
        }
        return data;
      });
    });
  }
  function errorBox(err) {
    if (err && err.status === 401) {
      return '<div class="panel"><div class="empty-state"><strong>需要先登录</strong>' +
        '当前开启了访问口令，请先回到 <a href="/">学习系统首页</a> 登录，再刷新本页。</div></div>';
    }
    return '<div class="panel"><div class="empty-state"><strong>加载失败</strong>' + esc(err && err.message ? err.message : err) + '</div></div>';
  }

  // ------------------------------------------------------------------ //
  // 入口
  // ------------------------------------------------------------------ //
  function init() {
    document.addEventListener('click', onClick);
    document.addEventListener('change', onChange);
    document.addEventListener('input', onInput);
    window.addEventListener('afterprint', function () { $('#printRoot').innerHTML = ''; });
    var params = new URLSearchParams(location.search);
    var tab = params.get('tab');
    if (tab && TABS.some(function (t) { return t.id === tab; })) st.tab = tab;
    var sid = params.get('student');
    if (sid) st.currentStudent = sid;
    loadOverview();
  }

  function loadOverview() {
    apiGet('/api/teaching/overview').then(function (data) {
      st.overview = data;
      renderAll();
      if (data.configured) {
        if (st.tab === 'libraries') loadLibrary(st.lib, '');
        else loadTabData();
      }
    }).catch(function (err) {
      st.overview = { configured: false, libraries: [], error: err };
      renderAll();
    });
  }

  function loadTabData() {
    if (st.tab === 'scores' && !st.scores && !st.scoresLoading) loadScores();
    if (st.tab === 'wrong') ensureStudents().then(function () {
      if (!st.currentStudent && st.papers && st.papers.items.length) st.currentStudent = st.papers.items[0].student_id;
      if (st.currentStudent) loadWrong(st.currentStudent);
    });
    if (st.tab === 'papers' && !st.papers && !st.papersLoading) loadPapers();
  }

  function renderAll() {
    renderHero();
    renderTabs();
    renderView();
  }

  function renderHero() {
    var ov = st.overview || { libraries: [] };
    var el = $('#hero');
    if (!ov.configured) {
      el.innerHTML = '<h1>教学中心 · 教学四库与千人千卷</h1>' +
        '<p>把总题库、资料库、知识库、教学档案库接到本地学习系统上，往上长成绩系统、错题单和千人千卷出卷。</p>' +
        '<div class="hero-chips"><span class="hero-chip">当前：未接入本地教学四库</span></div>';
      return;
    }
    var libs = ov.libraries || [];
    var total = 0;
    libs.forEach(function (l) { if (l.available) total += 1; });
    var chips = ['四库已接入 ' + total + '/4'];
    var cls = ov.class_info || {};
    if (cls.name) chips.push(cls.name + (cls.students ? ' · ' + cls.students + ' 人' : ''));
    if (cls.exams) chips.push(cls.exams + ' 场考试');
    if (cls.engine_sessions) chips.push(cls.engine_sessions + ' 场入引擎');
    libs.forEach(function (l) {
      if (l.id === 'questions' && l.total) chips.push('总题库 ' + l.total + ' 题');
      if (l.id === 'knowledge' && l.rule_total) chips.push('知识库 ' + l.rule_total + ' 条规则');
    });
    el.innerHTML = '<span class="eyebrow" style="color:#c8efe9;letter-spacing:.12em;font-size:12px">TEACHING CENTER</span>' +
      '<h1>教学中心 · 教学四库与千人千卷</h1>' +
      '<p>总题库出题、知识库定标、教学档案库记录成绩与错题；公开仓库只带代码与脱敏样例，真实学生数据只在本机。</p>' +
      '<div class="hero-chips">' + chips.map(function (c) { return '<span class="hero-chip">' + esc(c) + '</span>'; }).join('') + '</div>';
  }

  function renderTabs() {
    var el = $('#tabs');
    el.innerHTML = TABS.map(function (t) {
      return '<button data-tab="' + t.id + '" class="' + (st.tab === t.id ? 'active' : '') + '">' + esc(t.label) + '</button>';
    }).join('');
  }

  function renderView() {
    var el = $('#view');
    if (st.overview && st.overview.error) {
      el.innerHTML = errorBox(st.overview.error);
      return;
    }
    if (st.tab === 'libraries') renderLibrariesView(el);
    else if (st.tab === 'scores') renderScoresView(el);
    else if (st.tab === 'wrong') renderWrongView(el);
    else renderPapersView(el);
  }

  function switchTab(tab) {
    if (st.tab === tab) return;
    st.tab = tab;
    renderTabs();
    renderView();
    loadTabData();
  }

  // ------------------------------------------------------------------ //
  // 教学四库
  // ------------------------------------------------------------------ //
  function renderLibrariesView(el) {
    var ov = st.overview || { libraries: [], configured: false };
    if (!ov.configured) {
      var cards = (ov.libraries || []).map(libCardHtml).join('');
      el.innerHTML = '<div class="section-head"><h2>教学四库</h2><p>四个库都在本机原目录里，不搬家、不改文件</p></div>' +
        '<div class="lib-grid">' + cards + '</div>' +
        '<div class="setup-box"><strong>还没有接入教学四库</strong>' +
        '<p>在项目 <code>data/teaching.json</code> 写明教学资料根目录（里面应有 <code>英语教学总题库</code>、<code>资料库</code>、<code>英语教学知识库</code>、<code>英语教学档案</code> 四个文件夹）：</p>' +
        '<pre>{ "root": "D:/我的教学资料" }</pre>' +
        '<p>也可以用环境变量 <code>LEARNING_SYSTEM_TEACHING_ROOT</code> 指定，重启服务后生效。真实学生姓名和成绩只在本机读取，不写进仓库。</p></div>';
      return;
    }
    el.innerHTML = '<div class="section-head"><h2>教学四库</h2><p>点卡片切换库；目录只读浏览，PDF / 表格点开原文件</p></div>' +
      '<div class="lib-grid">' + (ov.libraries || []).map(libCardHtml).join('') + '</div>' +
      '<div class="panel"><div class="section-head"><h2 style="font-size:16px">资料浏览</h2>' +
      '<p id="libPathHint">' + esc(st.libPath || '根目录') + '</p></div>' +
      '<div id="libBrowser" class="lib-browser">' + renderLibraryBrowser() + '</div></div>';
  }

  function libCardHtml(lib) {
    var metrics = (lib.metrics || []).map(function (m) {
      return '<div class="lib-metric"><strong>' + esc(m.value) + '</strong><span>' + esc(m.label + (m.unit ? '（' + m.unit + '）' : '')) + '</span></div>';
    }).join('');
    return '<button class="lib-card ' + (st.lib === lib.id ? 'active' : '') + '" data-lib="' + esc(lib.id) + '">' +
      '<span class="lib-badge ' + (lib.available ? 'ok' : 'off') + '">' + (lib.available ? '已接入' : '未接入') + '</span>' +
      '<div class="lib-kicker">' + esc(lib.role || '') + '</div>' +
      '<div class="lib-name">' + esc(lib.name || '') + '</div>' +
      '<div class="lib-role">' + esc(lib.role || '') + '</div>' +
      '<div class="lib-metrics">' + metrics + '</div>' +
      '<p class="lib-summary">' + esc(lib.summary || lib.desc || '') + '</p>' +
      '</button>';
  }

  function libById(id) {
    var list = (st.overview && st.overview.libraries) || [];
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i];
    return { id: id, name: id };
  }

  function renderLibraryBrowser() {
    if (st.libLoading) return '<div class="empty-state">正在读取目录…</div>';
    if (!st.libData) return '<div class="empty-state">正在准备…</div>';
    var d = st.libData;
    var curPath = d.path || '';
    var parts = curPath ? curPath.split('/') : [];
    var crumbs = '<div class="crumbs"><button data-lib-root="1">' + esc((d.library && d.library.name) || '根目录') + '</button>';
    var acc = [];
    parts.forEach(function (p) {
      acc.push(p);
      crumbs += '<span class="sep">/</span><button data-lib-crumb="' + esc(acc.join('/')) + '">' + esc(p) + '</button>';
    });
    if (curPath) crumbs += '<span class="sep">/</span><strong>当前目录</strong>';
    crumbs += '</div>';
    var rows = (d.entries || []).map(function (e) {
      var full = curPath ? curPath + '/' + e.name : e.name;
      var nameHtml;
      if (e.is_dir) {
        nameHtml = '<button data-lib-dir="' + esc(full) + '">📁 ' + esc(e.name) + '</button>';
      } else {
        var href = '/api/teaching/file?library=' + encodeURIComponent(st.lib) + '&path=' + encodeURIComponent(full);
        nameHtml = '<a href="' + href + '" target="_blank" rel="noopener">' + esc(e.name) + '</a>';
      }
      return '<tr><td class="name-cell">' + nameHtml + '</td>' +
        '<td class="meta">' + (e.is_dir ? '<span class="pill-dir">目录</span>' : esc((e.ext || '').toUpperCase() || '文件')) + '</td>' +
        '<td class="meta">' + (e.is_dir ? '—' : fmtSize(e.size)) + '</td>' +
        '<td class="meta">' + esc(fmtMtime(e.mtime)) + '</td></tr>';
    }).join('');
    if (!rows) {
      rows = '<tr><td colspan="4" class="empty-state">这个目录是空的</td></tr>';
    }
    var side = (st.overview.libraries || []).map(function (l) {
      return '<button data-lib="' + esc(l.id) + '" class="' + (st.lib === l.id ? 'active' : '') + '">' + esc(l.name) + '</button>';
    }).join('');
    return '<div class="lib-side">' + side + '</div>' +
      '<div class="lib-main">' + crumbs +
      '<div style="font-size:12px;color:var(--muted);margin-bottom:6px">共 ' + (d.total || 0) + ' 项' + (d.truncated ? '（仅显示前 400 项）' : '') + '</div>' +
      '<table class="file-table"><thead><tr><th>名称</th><th>类型</th><th>大小</th><th>修改时间</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  }

  function loadLibrary(libId, path) {
    st.lib = libId;
    st.libPath = path || '';
    st.libLoading = true;
    st.libData = null;
    if (st.tab === 'libraries') renderView();
    apiGet('/api/teaching/library', { library: libId, path: st.libPath }).then(function (data) {
      st.libData = data;
      st.libLoading = false;
      if (st.tab === 'libraries') renderView();
    }).catch(function (err) {
      st.libLoading = false;
      st.libData = null;
      toast(err.message || '读取目录失败');
      if (st.tab === 'libraries') renderView();
    });
  }

  // ------------------------------------------------------------------ //
  // 成绩系统
  // ------------------------------------------------------------------ //
  function loadScores() {
    st.scoresLoading = true;
    if (st.tab === 'scores') renderView();
    apiGet('/api/teaching/scores').then(function (data) {
      st.scores = data;
      st.scoresLoading = false;
      if (st.tab === 'scores') renderView();
    }).catch(function (err) {
      st.scoresLoading = false;
      st.scoresError = err;
      if (st.tab === 'scores') renderView();
    });
  }

  function renderScoresView(el) {
    if (st.scoresLoading) { el.innerHTML = '<div class="panel"><div class="empty-state">正在读取成绩数据…</div></div>'; return; }
    if (st.scoresError) { el.innerHTML = errorBox(st.scoresError); return; }
    if (!st.scores) { el.innerHTML = '<div class="panel"><div class="empty-state">正在准备成绩数据…</div></div>'; return; }
    var sc = st.scores;
    var cards = (sc.exam_cards || []).map(function (c) {
      return '<div class="stat-card"><span>' + esc(c.name) + '</span><strong>' + (c.count ? esc(c.avg) : '—') + '</strong>' +
        '<span>' + (c.count ? ('人数 ' + c.count + ' · 最高 ' + c.max + ' · 最低 ' + c.min) : '暂无数据') + '</span></div>';
    }).join('');
    var engine = (sc.engine_exam_stats || []).map(function (e) {
      return '<div class="stat-card"><span>入引擎 ' + esc(e.date) + '</span><strong>' + esc(e['正确率']) + '%</strong>' +
        '<span>' + esc(e['入引擎人数']) + ' 人 · ' + esc(e['题次']) + ' 题次</span></div>';
    }).join('');
    var q = st.scoreQuery.trim().toLowerCase();
    var rows = (sc.rows || []).filter(function (r) {
      if (!q) return true;
      return (r.name || '').toLowerCase().indexOf(q) >= 0 || (r.group || '').toLowerCase().indexOf(q) >= 0;
    }).map(function (r) {
      var nameCell = r.student_id
        ? '<button class="name-link" data-open-wrong="' + esc(r.student_id) + '">' + esc(r.name) + '</button>'
        : esc(r.name) + ' <span class="muted">（未入引擎）</span>';
      var change = r.rank_change === null || r.rank_change === undefined ? '—' : (r.rank_change > 0 ? '+' : '') + r.rank_change;
      var changeCls = r.rank_change > 0 ? 'pos' : (r.rank_change < 0 ? 'neg' : '');
      return '<tr><td>' + nameCell + '</td><td>' + esc(r.group || '') + '</td>' +
        '<td class="num">' + (r.monthly === null || r.monthly === undefined ? '—' : esc(r.monthly)) + '</td>' +
        '<td class="num">' + (r.monthly_rank === null || r.monthly_rank === undefined ? '—' : esc(r.monthly_rank)) + '</td>' +
        '<td class="num"><strong>' + (r.midterm === null || r.midterm === undefined ? '—' : esc(r.midterm)) + '</strong></td>' +
        '<td class="num">' + (r.midterm_rank === null || r.midterm_rank === undefined ? '—' : esc(r.midterm_rank)) + '</td>' +
        '<td class="num ' + changeCls + '">' + esc(change) + '</td>' +
        '<td class="num">' + (r.diagnostic === null || r.diagnostic === undefined ? '—' : esc(r.diagnostic)) + '</td>' +
        '<td class="num">' + (r.diag_1 === null || r.diag_1 === undefined ? '—' : esc(r.diag_1)) + '</td>' +
        '<td class="num">' + (r.diag_2 === null || r.diag_2 === undefined ? '—' : esc(r.diag_2)) + '</td>' +
        '<td class="num">' + (r.diag_3 === null || r.diag_3 === undefined ? '—' : esc(r.diag_3)) + '</td>' +
        '<td class="num">' + (r.engine_accuracy === null || r.engine_accuracy === undefined ? '—' : esc(r.engine_accuracy) + '%') + '</td>' +
        '<td class="num">' + (r.weak_count === null || r.weak_count === undefined ? '—' : esc(r.weak_count)) + '</td>' +
        '<td>' + esc(r.note || '') + '</td></tr>';
    }).join('');
    var kps = (sc.kp_rows || []).slice().sort(function (a, b) { return (a['正确率'] || 0) - (b['正确率'] || 0); }).slice(0, 12).map(function (k) {
      return '<tr><td>' + esc(k.kp_id || '') + '</td><td>' + esc(k['名称'] || '') + '</td><td class="num">' + esc(k['作答人次'] || 0) + '</td>' +
        '<td class="num">' + esc(k['正确率'] === null || k['正确率'] === undefined ? '—' : k['正确率'] + '%') + '</td>' +
        '<td class="num">' + esc(k['已掌握人数'] || 0) + ' / ' + esc(k['薄弱人数'] || 0) + '</td></tr>';
    }).join('');
    el.innerHTML = '<div class="section-head"><h2>成绩系统</h2><p>' + esc(sc.class_name || '') +
      ' · 成绩表 ' + (sc.rows || []).length + ' 人 · 入引擎 ' + (sc.student_count || 0) + ' 人 · 来源：' + esc(sc.source || '') + '</p></div>' +
      '<div class="stat-strip">' + cards + '</div>' +
      (engine ? '<div class="stat-strip">' + engine + '</div>' : '') +
      '<div class="panel"><div class="section-head"><h2 style="font-size:16px">三场考试逐人成绩</h2>' +
      '<p>' + esc(sc.notice || '') + '</p></div>' +
      '<div class="controls-row"><label for="scoreSearch">搜索学生：</label>' +
      '<input id="scoreSearch" type="search" placeholder="姓名或组别" value="' + esc(st.scoreQuery) + '">' +
      '<span style="color:var(--muted);font-size:12px">点学生姓名 → 打开他的错题单</span></div>' +
      '<div class="score-table-wrap"><table class="score-table"><thead><tr>' +
      '<th>姓名</th><th>组别</th><th>月考</th><th>月考班次</th><th>期中</th><th>期中班次</th><th>班次变化</th>' +
      '<th>诊断卷</th><th>★</th><th>★★</th><th>★★★</th><th>引擎正确率</th><th>薄弱考点</th><th>备注</th>' +
      '</tr></thead><tbody>' + (rows || '<tr><td colspan="14" class="empty-state">暂无成绩</td></tr>') + '</tbody></table></div></div>' +
      '<div class="panel"><h3>班级薄弱知识点 Top 12</h3><p class="panel-note">来自最近三次入引擎统计，按正确率从低到高排</p>' +
      '<table class="file-table"><thead><tr><th>kp</th><th>知识点</th><th>作答人次</th><th>正确率</th><th>已掌握 / 薄弱</th></tr></thead><tbody>' + kps + '</tbody></table></div>';
  }

  // ------------------------------------------------------------------ //
  // 错题单
  // ------------------------------------------------------------------ //
  function ensureStudents() {
    if (st.papers && st.papers.items) return Promise.resolve(st.papers);
    if (st.papersLoading) return st.papersPromise || Promise.resolve(null);
    return loadPapers();
  }

  function loadPapers() {
    st.papersLoading = true;
    st.papersError = null;
    var p = apiGet('/api/teaching/papers').then(function (data) {
      st.papers = data;
      st.papersLoading = false;
      if (!st.currentStudent && data.items && data.items.length) st.currentStudent = data.items[0].student_id;
      if (st.tab === 'papers' || st.tab === 'wrong') renderView();
      return data;
    }).catch(function (err) {
      st.papersLoading = false;
      st.papersError = err;
      if (st.tab === 'papers') renderView();
      throw err;
    });
    st.papersPromise = p;
    return p;
  }

  function loadWrong(studentId) {
    st.currentStudent = studentId;
    st.wrongLoading = true;
    st.wrong = null;
    st.wrongError = null;
    if (st.tab === 'wrong') renderView();
    apiGet('/api/teaching/wrong-sheet', { student_id: studentId }).then(function (data) {
      st.wrong = data;
      st.wrongLoading = false;
      if (st.tab === 'wrong') renderView();
    }).catch(function (err) {
      st.wrongLoading = false;
      st.wrongError = err;
      if (st.tab === 'wrong') renderView();
    });
  }

  function renderWrongView(el) {
    if (st.papersError) { el.innerHTML = errorBox(st.papersError); return; }
    if (!st.papers) {
      el.innerHTML = '<div class="panel"><div class="empty-state">正在准备学生名单…</div></div>';
      return;
    }
    var items = (st.papers && st.papers.items) || [];
    if (!items.length) {
      el.innerHTML = '<div class="panel"><div class="empty-state"><strong>还没有学生数据</strong>先在教学档案库接入班级成绩与入引擎统计。</div></div>';
      return;
    }
    var options = items.map(function (s) {
      return '<option value="' + esc(s.student_id) + '"' + (s.student_id === st.currentStudent ? ' selected' : '') + '>' +
        esc(s.name + (s.group ? ' · ' + s.group : '')) + '</option>';
    }).join('');
    var body;
    if (st.wrongLoading) body = '<div class="panel"><div class="empty-state">正在生成错题单…</div></div>';
    else if (st.wrongError) body = errorBox(st.wrongError);
    else if (!st.wrong) body = '<div class="panel"><div class="empty-state">请选择学生</div></div>';
    else body = '<div class="controls-row"><button class="btn-print" data-print="wrongSheet">打印 / 另存为 PDF</button>' +
      '<span style="color:var(--muted);font-size:12px">打印只含错题单，不含网页导航</span></div>' +
      '<div id="wrongSheet" class="sheet-preview">' + wrongSheetHtml(st.wrong) + '</div>';
    el.innerHTML = '<div class="section-head"><h2>错题单</h2><p>按薄弱考点抽题，生成可打印的回炉单；配套诊断单原件在档案库里</p></div>' +
      '<div class="panel"><div class="controls-row"><label for="studentSelect">学生：</label>' +
      '<select id="studentSelect">' + options + '</select></div>' + body + '</div>';
  }

  function wrongSheetHtml(data) {
    var s = data.student || {};
    var weak = s.weak_list || [];
    var weakRows = weak.map(function (w, i) {
      return '<tr><td>' + (i + 1) + '</td><td>' + esc(w.kp_id || '') + '</td><td>' + esc(w['名称'] || '') + '</td>' +
        '<td>' + esc(w.attempts === undefined ? '—' : w.attempts) + '</td><td>' + esc(w.accuracy === undefined ? '—' : w.accuracy + '%') + '</td></tr>';
    }).join('');
    var qs = (data.questions || []).map(function (q, i) {
      var opts = (q.opts || []).map(function (o) { return '<li>' + esc(o) + '</li>'; }).join('');
      return '<div class="q-item"><div class="q-stem">' + (i + 1) + '. ' + esc(q.stem) +
        ' <span style="font-weight:400;color:#6a6155;font-size:12px">[' + esc(q.kp) + ']</span></div>' +
        (opts ? '<ul class="q-opts">' + opts + '</ul>' : '') +
        '<div><span class="answer-line"></span></div></div>';
    }).join('');
    var files = (data.diagnosis_files || []).map(function (f) {
      var href = '/api/teaching/file?library=archive&path=' + encodeURIComponent(f.path);
      return '<a href="' + href + '" target="_blank" rel="noopener">' + esc(f.name) + '</a>';
    }).join(' · ');
    return '<div class="paper-sheet">' +
      '<h2>' + esc(data.title || '英语错题回炉单') + '</h2>' +
      '<div class="sheet-sub">' + esc(s.class_name || '') + ' · ' + esc(data.generated_at || '').slice(0, 10) + ' · ' + esc(data.notice || '') + '</div>' +
      '<div class="sheet-info"><span>姓名：<strong>' + esc(s.name || '') + '</strong></span>' +
      '<span>学号：' + esc(s.seat_no || '—') + '</span><span>组别：' + esc(s.group || '—') + '</span>' +
      '<span>入引擎：' + esc(s.attempts === undefined ? '—' : s.attempts) + ' 题次 · 正确率 ' + esc(s.accuracy === undefined ? '—' : s.accuracy + '%') + '</span></div>' +
      '<h3>一、我的薄弱考点</h3>' +
      '<table><thead><tr><th>#</th><th>kp</th><th>知识点</th><th>作答</th><th>正确率</th></tr></thead><tbody>' +
      (weakRows || '<tr><td colspan="5">暂无薄弱考点</td></tr>') + '</tbody></table>' +
      '<h3>二、回炉练习（' + (data.questions || []).length + ' 题）</h3>' +
      (qs || '<p>题池里暂时没有匹配的题目。</p>') +
      '<p style="font-size:12px;color:#6a6155">配套档案：' + (files || '暂无') + '</p>' +
      '</div>';
  }

  // ------------------------------------------------------------------ //
  // 千人千卷出卷
  // ------------------------------------------------------------------ //
  function renderPapersView(el) {
    if (st.papersLoading) { el.innerHTML = '<div class="panel"><div class="empty-state">正在准备题池与班级名单…</div></div>'; return; }
    if (st.papersError) { el.innerHTML = errorBox(st.papersError); return; }
    if (!st.papers) { el.innerHTML = '<div class="panel"><div class="empty-state">正在准备题池与班级名单…</div></div>'; return; }
    var p = st.papers;
    var items = p.items || [];
    var options = items.map(function (s) {
      return '<option value="' + esc(s.student_id) + '"' + (s.student_id === st.currentStudent ? ' selected' : '') + '>' +
        esc(s.name + (s.group ? ' · ' + s.group : '')) + '</option>';
    }).join('');
    var rows = items.map(function (s) {
      var kps = (s.top_kps || []).map(function (k) { return k.kp; }).join('、');
      return '<tr><td>' + esc(s.name) + '</td><td>' + esc(s.group || '') + '</td>' +
        '<td class="num">' + esc(s.total) + '</td><td class="num">' + esc(s.unique_qids) + '</td>' +
        '<td>' + esc(kps || '—') + '</td>' +
        '<td><button class="btn-ghost" style="font-family:inherit;cursor:pointer;border-radius:8px;padding:4px 10px;font-size:12px" data-view-paper="' + esc(s.student_id) + '">查看该生卷</button></td></tr>';
    }).join('');
    var artifacts = (p.formal_artifacts || []).map(function (a) {
      var href = '/api/teaching/file?library=archive&path=' + encodeURIComponent(a.path);
      return '<div class="artifact"><a href="' + href + '" target="_blank" rel="noopener" title="' + esc(a.name) + '">' + esc(a.name) + '</a>' +
        '<small>' + fmtSize(a.size) + '</small></div>';
    }).join('');
    el.innerHTML = '<div class="section-head"><h2>千人千卷出卷</h2><p>' + esc(p.class_name || '') +
      ' · ' + esc(p.student_count) + ' 人 · 每人 ' + (items[0] ? items[0].total : '—') + ' 题 · 题池 ' + esc(p.pool_total) + ' 题</p></div>' +
      '<div class="panel"><h3>已审核归档卷</h3><p class="panel-note">2026-12-17 期末综合卷：教师专属卷、47 人学生卷、逐人答案键、印前审核记录</p>' +
      '<div class="artifact-list">' + (artifacts || '<div class="empty-state">档案库里暂无已审核的期末卷文件</div>') + '</div></div>' +
      '<div class="panel"><div class="section-head"><h2 style="font-size:16px">自动组卷预览 · 一人一卷</h2><p>' + esc(p.notice || '') + '</p></div>' +
      '<div class="controls-row"><label for="paperStudent">选择学生：</label><select id="paperStudent">' + options + '</select>' +
      '<button class="btn-primary" data-generate-paper="1">生成该生个性卷</button>' +
      '<span style="color:var(--muted);font-size:12px">同一学生同一份卷可复现，选项顺序逐人重排</span></div>' +
      (st.paperLoading ? '<div class="empty-state">正在组卷…</div>' : '') +
      (st.paper ? '<div class="controls-row"><button class="btn-print" data-print="paperStudent">打印学生卷</button>' +
        '<button class="btn-print btn-ghost" data-print="paperKey">打印答案键</button>' +
        '<span style="color:var(--muted);font-size:12px">' + esc(st.paper.student.name) + ' · ' + esc(st.paper.total) + ' 题</span></div>' +
        '<div id="paperStudent" class="sheet-preview">' + paperStudentHtml(st.paper) + '</div>' +
        '<div id="paperKey" class="sheet-preview">' + paperKeyHtml(st.paper) + '</div>' : '') +
      '<div style="margin-top:16px"><h3 style="font-size:15px">全班组卷清单</h3>' +
      '<div class="score-table-wrap" style="max-height:360px"><table class="score-table"><thead><tr><th>姓名</th><th>组别</th><th>题数</th><th>去重题数</th><th>最弱考点</th><th>操作</th></tr></thead><tbody>' +
      (rows || '<tr><td colspan="6" class="empty-state">暂无学生</td></tr>') + '</tbody></table></div></div></div>';
  }

  function paperStudentHtml(p) {
    var s = p.student || {};
    var qs = (p.questions || []).map(function (q, i) {
      var opts = (q.opts || []).map(function (o) { return '<li>' + esc(o) + '</li>'; }).join('');
      return '<div class="q-item"><div class="q-stem">' + (i + 1) + '. ' + esc(q.stem) + '</div>' +
        (opts ? '<ul class="q-opts">' + opts + '</ul>' : '') +
        '<div><span class="answer-line"></span></div></div>';
    }).join('');
    return '<div class="paper-sheet">' +
      '<h2>' + esc(p.title || '英语个性化练习卷') + '</h2>' +
      '<div class="sheet-sub">' + esc(s.class_name || '') + ' · ' + esc(p.generated_at || '').slice(0, 10) + ' · 共 ' + esc(p.total) + ' 题</div>' +
      '<div class="sheet-info"><span>姓名：<strong>' + esc(s.name || '') + '</strong></span>' +
      '<span>学号：' + esc(s.seat_no || '—') + '</span><span>组别：' + esc(s.group || '—') + '</span>' +
      '<span>得分：________</span></div>' +
      qs +
      '<div class="answer-key-note">' + esc(p.notice || '') + '</div></div>';
  }

  function paperKeyHtml(p) {
    var key = (p.answer_key || []).map(function (k) {
      return '<div class="key-item">' + k.no + '. <strong>' + esc(k.answer || '—') + '</strong> · ' + esc(k.kp) + '</div>';
    }).join('');
    var kps = (p.weak_kps || []).map(function (w) {
      return '<tr><td>' + esc(w.kp) + '</td><td>' + esc(w.name || '') + '</td><td>' + esc(w.accuracy === undefined ? '—' : w.accuracy + '%') + '</td></tr>';
    }).join('');
    return '<div class="paper-sheet">' +
      '<h2>教师答案键</h2>' +
      '<div class="sheet-sub">' + esc(p.student && p.student.name) + ' · ' + esc(p.title || '') + ' · ' + esc(p.generated_at || '').slice(0, 10) + '</div>' +
      '<div class="key-grid">' + key + '</div>' +
      '<h3>该生薄弱考点依据</h3>' +
      '<table><thead><tr><th>kp</th><th>知识点</th><th>入引擎正确率</th></tr></thead><tbody>' + (kps || '<tr><td colspan="3">—</td></tr>') + '</tbody></table>' +
      '</div>';
  }

  function loadPaper(studentId) {
    st.paperLoading = true;
    st.paper = null;
    if (st.tab === 'papers') renderView();
    apiGet('/api/teaching/paper', { student_id: studentId }).then(function (data) {
      st.paper = data;
      st.paperLoading = false;
      if (st.tab === 'papers') {
        renderView();
        var el = $('#paperStudent');
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }).catch(function (err) {
      st.paperLoading = false;
      toast(err.message || '组卷失败');
      if (st.tab === 'papers') renderView();
    });
  }

  // ------------------------------------------------------------------ //
  // 事件
  // ------------------------------------------------------------------ //
  function onClick(e) {
    var t = e.target;
    var tab = t.closest('[data-tab]');
    if (tab) { switchTab(tab.dataset.tab); return; }
    var lib = t.closest('[data-lib]');
    if (lib) { loadLibrary(lib.dataset.lib, ''); return; }
    var dir = t.closest('[data-lib-dir]');
    if (dir) { loadLibrary(st.lib, dir.dataset.libDir); return; }
    var crumb = t.closest('[data-lib-crumb]');
    if (crumb) { loadLibrary(st.lib, crumb.dataset.libCrumb); return; }
    if (t.closest('[data-lib-root]')) { loadLibrary(st.lib, ''); return; }
    var wrongBtn = t.closest('[data-open-wrong]');
    if (wrongBtn) {
      var sid = wrongBtn.dataset.openWrong;
      st.tab = 'wrong';
      st.currentStudent = sid;
      renderTabs();
      renderView();
      loadWrong(sid);
      return;
    }
    var printBtn = t.closest('[data-print]');
    if (printBtn) {
      var id = printBtn.dataset.print;
      var node = document.getElementById(id);
      if (!node) return;
      var inner = node.querySelector('.paper-sheet') || node;
      var clone = inner.cloneNode(true);
      clone.removeAttribute('id');
      var root = $('#printRoot');
      root.innerHTML = '';
      root.appendChild(clone);
      window.print();
      return;
    }
    var gen = t.closest('[data-generate-paper]');
    if (gen) {
      var sel = $('#paperStudent');
      if (sel && sel.value) { st.currentStudent = sel.value; loadPaper(sel.value); }
      return;
    }
    var viewPaper = t.closest('[data-view-paper]');
    if (viewPaper) {
      st.currentStudent = viewPaper.dataset.viewPaper;
      loadPaper(viewPaper.dataset.viewPaper);
      return;
    }
  }

  function onChange(e) {
    if (e.target.id === 'studentSelect') {
      loadWrong(e.target.value);
    } else if (e.target.id === 'paperStudent') {
      st.currentStudent = e.target.value;
    }
  }

  function onInput(e) {
    if (e.target.id === 'scoreSearch') {
      st.scoreQuery = e.target.value;
      var pos = e.target.selectionStart;
      if (st.tab === 'scores') {
        renderView();
        var input = $('#scoreSearch');
        if (input) { input.focus(); try { input.setSelectionRange(pos, pos); } catch (err) {} }
      }
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
