/* 学习系统 Learning System —— 纯原生 JS，无构建步骤（v0.2） */
(function () {
  'use strict';

  var LETTERS = 'ABCDEFGH';
  var VIEW_LABEL = { learner: '学习者视角', teacher: '教学者视角' };
  var TYPE_LABEL = { single: '单选', multi: '多选', judge: '判断' };
  var STATUS_LABEL = { mastered: '已掌握', consolidating: '待巩固', weak: '待攻克', new: '未开始', due: '待复习' };

  var SPROUT_SVG =
    '<svg viewBox="0 0 64 64" aria-hidden="true">' +
    '<circle cx="24" cy="25" r="12" fill="#e8453b"/>' +
    '<rect x="29" y="26" width="21" height="21" rx="6" fill="#009e8e" transform="rotate(14 39.5 36.5)"/>' +
    '<circle cx="20" cy="43" r="6.5" fill="none" stroke="#ffffff" stroke-width="3.5"/>' +
    '<path d="M14 51h36" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round"/></svg>';

  var HERO_DECOR =
    '<div class="hero-decor" aria-hidden="true">' +
    '<span class="hd-ring"></span><span class="hd-sq"></span><span class="hd-half"></span>' +
    '<span class="hd-dot"></span><span class="hd-bar"></span></div>';

  var state = {
    meta: null,
    view: 'learner',
    packId: null,
    classId: null,
    learnerTab: 'kps',
    overview: null,
    wrongbook: null,
    favorites: null,
    teacher: null,
    papers: [],
    practice: null,
    recite: null,
    selectedKps: {},
    perKp: 2,
    groupSize: 10,
    authEnabled: false,
  };

  var toastTimer = null;

  // ------------------------------------------------------------------ //
  // 小工具
  // ------------------------------------------------------------------ //
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  function esc(v) {
    return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function pctText(v) {
    if (v === null || v === undefined) return '—';
    return Math.round(v * 100) + '%';
  }

  function barClass(status) {
    return { mastered: '', consolidating: 'amber', weak: 'red', due: 'blue', new: 'gray' }[status] || '';
  }

  function typeLabel(t) { return TYPE_LABEL[t] || '单选'; }

  function answerLetter(ans) {
    if (ans === null || ans === undefined) return '—';
    if (Array.isArray(ans)) return ans.length ? ans.map(function (i) { return LETTERS[i]; }).join('、') : '未作答';
    return LETTERS[ans];
  }

  function answerFull(q, ans) {
    if (ans === null || ans === undefined) return '—';
    var list = Array.isArray(ans) ? ans : [ans];
    if (!list.length) return '未作答';
    return list.map(function (i) {
      var txt = (q && q.options && q.options[i] !== undefined) ? q.options[i] : '';
      return LETTERS[i] + (txt ? '. ' + txt : '');
    }).join('；');
  }

  function fmtTime(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    var now = new Date();
    var hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
    if (d.toDateString() === now.toDateString()) return '今天 ' + hm;
    return (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + hm;
  }

  function toast(msg) {
    var el = $('#toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 2600);
  }

  function errorBox(msg) {
    return '<div class="empty-state"><strong>出了点问题</strong>' + esc(msg) + '</div>';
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
          if (res.status === 401 && data.auth_required) { renderLogin(); }
          throw err;
        }
        return data;
      });
    });
  }

  function cookieValue(name) {
    var parts = document.cookie ? document.cookie.split('; ') : [];
    for (var i = 0; i < parts.length; i++) {
      var idx = parts[i].indexOf('=');
      if (idx > 0 && decodeURIComponent(parts[i].slice(0, idx)) === name) {
        return decodeURIComponent(parts[i].slice(idx + 1));
      }
    }
    return '';
  }

  function apiPost(path, body) {
    var headers = { 'Content-Type': 'application/json' };
    var csrf = cookieValue('ge_csrf');
    if (csrf) headers['X-CSRF-Token'] = csrf;
    return fetch(path, {
      method: 'POST',
      credentials: 'same-origin',
      headers: headers,
      body: JSON.stringify(body || {}),
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) {
          var err = new Error(data.error || ('请求失败（' + res.status + '）'));
          err.status = res.status;
          if (res.status === 401 && data.auth_required) { renderLogin(); }
          throw err;
        }
        return data;
      });
    });
  }

  function starBtn(qid, on, extraClass) {
    return '<button class="star-btn ' + (on ? 'on' : '') + ' ' + (extraClass || '') + '" data-action="toggle-fav" data-q="' + esc(qid) + '" data-on="' + (on ? '1' : '0') + '" title="' + (on ? '取消收藏' : '收藏这道题') + '">' + (on ? '★' : '☆') + '</button>';
  }

  // ------------------------------------------------------------------ //
  // 顶栏
  // ------------------------------------------------------------------ //
  function renderHeader() {
    var el = $('#topbar');
    var packs = (state.meta && state.meta.packs) || [];
    var classes = (state.meta && state.meta.classes) || [];
    var ctx = '';

    if (state.view === 'learner') {
      if (packs.length) {
        ctx = '<div class="context-picker"><label for="ctx">学科包</label><select id="ctx">' +
          packs.map(function (p) {
            return '<option value="' + esc(p.id) + '"' + (p.id === state.packId ? ' selected' : '') + '>' + esc(p.name) + '</option>';
          }).join('') + '</select></div>';
      }
    } else if (classes.length) {
      ctx = '<div class="context-picker"><label for="ctx">班级</label><select id="ctx">' +
        classes.map(function (c) {
          return '<option value="' + esc(c.id) + '"' + (String(c.id) === String(state.classId) ? ' selected' : '') + '>' +
            esc(c.name) + '（' + c.student_count + ' 人）</option>';
        }).join('') + '</select></div>';
    }

    el.innerHTML = '<div class="topbar-inner">' +
      '<div class="brand"><div class="brand-mark">' + SPROUT_SVG + '</div>' +
      '<div><div class="brand-name">学习系统</div><div class="brand-sub">Learning System</div></div></div>' +
      '<div class="view-switch" role="tablist" aria-label="视角切换">' +
      '<button data-view="learner" class="' + (state.view === 'learner' ? 'active' : '') + '">学习</button>' +
      '<button data-view="teacher" class="' + (state.view === 'teacher' ? 'active' : '') + '">教学</button>' +
      '<a href="/teaching.html" class="view-switch-link" title="教学四库 · 成绩系统 · 错题单 · 千人千卷">教学中心</a>' +
      '<a href="/rpg.html" class="view-switch-link" title="成长 RPG · 班级角色图鉴">成长RPG</a>' +
      '</div>' + ctx +
      (state.authEnabled ? '<button class="btn btn-ghost btn-sm logout-btn" data-action="logout" title="退出登录">退出</button>' : '') +
      '</div>';

    var logout = $('[data-action="logout"]', el);
    if (logout) {
      logout.addEventListener('click', function () {
        apiPost('/api/auth/logout', {}).then(function () { location.reload(); })
          .catch(function () { location.reload(); });
      });
    }
    $all('[data-view]', el).forEach(function (b) {
      b.addEventListener('click', function () {
        if (state.view !== b.dataset.view) switchView(b.dataset.view);
      });
    });
    var sel = $('#ctx', el);
    if (sel) {
      sel.addEventListener('change', function () {
        if (state.view === 'learner') {
          state.packId = sel.value;
          loadLearner();
        } else {
          state.classId = sel.value;
          loadTeacher();
        }
      });
    }
  }

  function switchView(view) {
    state.view = view;
    closeDrawer();
    closeModal();
    renderHeader();
    if (view === 'learner') loadLearner();
    else loadTeacher();
  }

  // ------------------------------------------------------------------ //
  // 学习者视角
  // ------------------------------------------------------------------ //
  function loadLearner() {
    var main = $('#main');
    state.practice = null;
    state.recite = null;
    var packs = (state.meta && state.meta.packs) || [];
    if (!packs.length) {
      main.innerHTML = '<div class="empty-state"><strong>还没有学科包</strong>' +
        '把按格式整理好的学科包放进 <b>packs/</b> 目录，再刷新页面就能开始。</div>';
      return;
    }
    if (!state.packId) state.packId = packs[0].id;
    main.innerHTML = '<div class="loading">正在加载…</div>';
    Promise.all([
      apiGet('/api/learner/overview', { pack_id: state.packId }),
      apiGet('/api/learner/wrongbook', { pack_id: state.packId }),
      apiGet('/api/learner/favorites', { pack_id: state.packId }),
    ]).then(function (res) {
      state.overview = res[0];
      state.wrongbook = res[1];
      state.favorites = res[2];
      renderLearner();
    }).catch(function (e) {
      main.innerHTML = errorBox(e.message);
    });
  }

  function refreshLearnerData(keepTab) {
    var tab = keepTab ? state.learnerTab : state.learnerTab;
    return Promise.all([
      apiGet('/api/learner/overview', { pack_id: state.packId }),
      apiGet('/api/learner/wrongbook', { pack_id: state.packId }),
      apiGet('/api/learner/favorites', { pack_id: state.packId }),
    ]).then(function (res) {
      state.overview = res[0];
      state.wrongbook = res[1];
      state.favorites = res[2];
      state.learnerTab = tab;
      renderLearner();
    });
  }

  function renderLevelBanner(ov) {
    var lv = ov.level;
    var pct = Math.round((lv.progress || 0) * 100);
    return '<button class="level-banner" data-action="open-levels" title="查看等级阶梯">' +
      '<span class="lv-badge"><span class="lv-tag">Lv.' + lv.level + '</span><span class="lv-title">' + esc(lv.title) + '</span></span>' +
      '<span class="lv-info"><span class="lv-line">经验 <b>' + lv.xp + '</b> XP <em>· 答对 +10，答错 +1，只涨不退</em></span>' +
      '<span class="lv-bar"><i style="width:' + pct + '%"></i></span></span>' +
      '<span class="lv-next">' + (lv.is_max ? '已到最高等级 ✦' : '距 Lv.' + (lv.level + 1) + ' 还差 ' + lv.to_next + ' 经验 →') + '</span>' +
      '</button>';
  }

  function renderWrongbook() {
    var wb = state.wrongbook;
    if (!wb || !wb.items.length) {
      return '<div class="empty-state"><strong>错题本是空的</strong>做错的题会自动收进来，重练答对后会移出去。</div>';
    }
    var items = wb.items.map(function (it) {
      var correct = it.correct_answer || [];
      var given = Array.isArray(it.given) ? it.given : (it.given === null || it.given === undefined ? [] : [it.given]);
      var opts = it.options.map(function (o, i) {
        var isAns = correct.indexOf(i) >= 0;
        var isGiven = given.indexOf(i) >= 0;
        var cls = isAns ? 'correct' : (isGiven ? 'given-wrong' : '');
        var tag = isAns && isGiven ? '（正确答案 · 你选的）' : (isAns ? '（正确答案）' : (isGiven ? '（你选的）' : ''));
        return '<div class="wrong-opt ' + cls + '">' + LETTERS[i] + '. ' + esc(o) + ' ' + tag + '</div>';
      }).join('');
      return '<div class="wrong-card">' +
        '<div class="wrong-head"><span class="chip soft">' + esc(it.kp_title) + '</span>' +
        '<span class="chip soft">' + typeLabel(it.type) + '</span>' +
        '<span>错 ' + it.wrong_times + ' 次 · 最近 ' + fmtTime(it.last_at) + '</span>' +
        starBtn(it.id, it.favorite, 'push-right') + '</div>' +
        '<div class="wrong-stem">' + esc(it.stem) + '</div>' +
        '<div class="wrong-opts">' + opts + '</div>' +
        (it.explanation ? '<div class="explanation"><b>解析：</b>' + esc(it.explanation) + '</div>' : '') +
        '</div>';
    }).join('');
    return '<div class="list-toolbar"><span class="list-hint">最近一次作答还错的题，共 ' + wb.items.length + ' 道</span>' +
      '<button class="btn btn-primary btn-sm" data-action="practice-wrong">重练错题</button></div>' + items;
  }

  function renderFavorites() {
    var fav = state.favorites;
    if (!fav || !fav.items.length) {
      return '<div class="empty-state"><strong>还没有收藏题目</strong>做练习或看错题时，点题卡右上角的 ☆ 就能把它收进这里，方便反复看。</div>';
    }
    var items = fav.items.map(function (it) {
      var opts = it.options.map(function (o, i) {
        var isAns = (it.correct_answer || []).indexOf(i) >= 0;
        return '<div class="wrong-opt ' + (isAns ? 'correct' : '') + '">' + LETTERS[i] + '. ' + esc(o) + (isAns ? ' （正确答案）' : '') + '</div>';
      }).join('');
      return '<div class="wrong-card fav">' +
        '<div class="wrong-head"><span class="chip soft">' + esc(it.kp_title) + '</span>' +
        '<span class="chip soft">' + typeLabel(it.type) + '</span>' +
        '<span>收藏于 ' + fmtTime(it.created_at) + '</span>' +
        starBtn(it.id, true, 'push-right') + '</div>' +
        '<div class="wrong-stem">' + esc(it.stem) + '</div>' +
        '<div class="wrong-opts">' + opts + '</div>' +
        (it.explanation ? '<div class="explanation"><b>解析：</b>' + esc(it.explanation) + '</div>' : '') +
        '</div>';
    }).join('');
    return '<div class="list-toolbar"><span class="list-hint">共收藏 ' + fav.items.length + ' 道题</span></div>' + items;
  }

  function renderStarMap() {
    var kps = state.overview.kps;
    var byId = {};
    kps.forEach(function (k) { byId[k.id] = k; });

    var depthCache = {};
    function depthOf(id, stack) {
      if (depthCache[id] !== undefined) return depthCache[id];
      stack = stack || {};
      if (stack[id]) return 0;
      stack[id] = true;
      var kp = byId[id];
      var prereqs = (kp && kp.prerequisites || []).filter(function (p) { return !!byId[p]; });
      var d = 0;
      if (prereqs.length) {
        d = 1 + Math.max.apply(null, prereqs.map(function (p) { return depthOf(p, stack); }));
      }
      depthCache[id] = d;
      return d;
    }

    var maxDepth = 0;
    kps.forEach(function (k) { maxDepth = Math.max(maxDepth, depthOf(k.id)); });
    var cols = [];
    for (var i = 0; i <= maxDepth; i++) cols.push([]);
    kps.forEach(function (k) {
      var d = depthOf(k.id);
      k.depth = d;
      cols[d].push(k);
    });
    var maxRows = Math.max.apply(null, cols.map(function (c) { return c.length; }).concat([1]));

    var nodeW = 158, nodeH = 56, gapY = 20, gapX = 64, padX = 26, padY = 26;
    var W = padX * 2 + (maxDepth + 1) * nodeW + maxDepth * gapX;
    var H = padY * 2 + maxRows * nodeH + (maxRows - 1) * gapY;
    var pos = {};
    cols.forEach(function (col, d) {
      var colH = col.length * nodeH + Math.max(0, col.length - 1) * gapY;
      var startY = padY + (H - padY * 2 - colH) / 2;
      col.forEach(function (k, r) {
        pos[k.id] = {
          x: padX + d * (nodeW + gapX),
          y: startY + r * (nodeH + gapY),
        };
      });
    });

    var edges = '';
    kps.forEach(function (k) {
      (k.prerequisites || []).forEach(function (pid) {
        if (!pos[pid] || !pos[k.id]) return;
        var a = pos[pid], b = pos[k.id];
        var x1 = a.x + nodeW, y1 = a.y + nodeH / 2;
        var x2 = b.x, y2 = b.y + nodeH / 2;
        var mid = (x1 + x2) / 2;
        edges += '<path class="star-edge" d="M' + x1 + ' ' + y1 + ' C' + (x1 + 46) + ' ' + y1 + ', ' + (x2 - 46) + ' ' + y2 + ', ' + x2 + ' ' + y2 + '" marker-end="url(#ge-arrow)"/>';
      });
    });

    var nodes = '';
    kps.forEach(function (k) {
      var p = pos[k.id];
      var title = k.title.length > 8 ? k.title.slice(0, 8) + '…' : k.title;
      var sub = (STATUS_LABEL[k.status] || k.status_label || '') + (k.score === null ? '' : ' · ' + Math.round(k.score * 100) + '%');
      nodes += '<g class="star-node status-' + k.status + '" data-action="open-kp" data-kp="' + esc(k.id) + '" tabindex="0">' +
        '<title>' + esc(k.title) + '（' + esc(STATUS_LABEL[k.status] || '') + '）' + (k.score === null ? '' : ' ' + Math.round(k.score * 100) + '%') + '</title>' +
        '<rect x="' + p.x + '" y="' + p.y + '" width="' + nodeW + '" height="' + nodeH + '" rx="14"/>' +
        '<text class="node-title" x="' + (p.x + nodeW / 2) + '" y="' + (p.y + 23) + '" text-anchor="middle">' + esc(title) + '</text>' +
        '<text class="node-sub" x="' + (p.x + nodeW / 2) + '" y="' + (p.y + 42) + '" text-anchor="middle">' + esc(sub) + '</text>' +
        '</g>';
    });

    var html = '<div class="starmap-wrap"><div class="starmap-head">' +
      '<div><h2>考点星图</h2><p class="starmap-hint">箭头表示「先学前置、再学后续」；颜色越红越薄弱，点任意节点看详情或开始练习。</p></div>' +
      '<div class="star-legend">' +
      '<span><i class="lg weak"></i>待攻克</span><span><i class="lg consolidating"></i>待巩固</span>' +
      '<span><i class="lg new"></i>未开始</span><span><i class="lg due"></i>待复习</span><span><i class="lg mastered"></i>已掌握</span>' +
      '</div></div>' +
      '<div class="starmap-scroll"><svg class="starmap" viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '" role="img" aria-label="考点星图">' +
      '<defs><marker id="ge-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
      '<path d="M0 0 L10 5 L0 10 z" fill="#b2a692"/></marker></defs>' +
      edges + nodes + '</svg></div></div>';

    setTimeout(function () {
      $all('.star-node', $('#main')).forEach(function (g) {
        g.addEventListener('click', function () { openLearnerKp(g.dataset.kp); });
        g.addEventListener('keydown', function (ev) {
          if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); openLearnerKp(g.dataset.kp); }
        });
      });
    }, 0);
    return html;
  }

  function renderStats() {
    var ov = state.overview;
    var s = ov.stats;
    var trend = ov.trend || [];
    var max = 1;
    trend.forEach(function (d) { if (d.total > max) max = d.total; });
    var activeDays = trend.filter(function (d) { return d.total > 0; }).length;
    var bars = trend.map(function (d) {
      var totalH = Math.round((d.total / max) * 100);
      var correctH = d.total ? Math.round(totalH * (d.correct / d.total)) : 0;
      return '<div class="trend-col" title="' + esc(d.label) + '：答 ' + d.total + ' 题，对 ' + d.correct + ' 错 ' + d.wrong + '">' +
        '<span class="trend-count">' + (d.total || '') + '</span>' +
        '<div class="trend-bar">' +
        (d.total ? '<i class="trend-correct" style="height:' + correctH + 'px"></i><i class="trend-wrong" style="height:' + (totalH - correctH) + 'px"></i>' : '') +
        '</div><span class="trend-label">' + esc(d.label) + '</span></div>';
    }).join('');

    var dist = [
      ['mastered', s.mastered], ['consolidating', s.consolidating], ['weak', s.weak], ['due', s.due], ['new', s.new],
    ];
    var total = s.kp_total || 1;
    var distSegs = dist.filter(function (x) { return x[1] > 0; }).map(function (x) {
      return '<span class="dist-' + x[0] + '" style="width:' + (x[1] / total * 100).toFixed(1) + '%"></span>';
    }).join('');
    var distLegend = dist.map(function (x) {
      return '<span class="legend-item"><i class="lg ' + x[0] + '"></i>' + STATUS_LABEL[x[0]] + ' <b>' + x[1] + '</b></span>';
    }).join('');

    var recent = (state.wrongbook && state.wrongbook.items || []).slice(0, 4);
    var recentHtml = recent.length ? recent.map(function (it) {
      return '<div class="recent-item no"><span class="mark">✗</span><div>' + esc(it.stem) +
        '<span class="sub">' + esc(it.kp_title) + ' · ' + fmtTime(it.last_at) + '</span></div></div>';
    }).join('') : '<div class="empty-state" style="padding:24px">还没有错题，状态不错。</div>';

    return '<div class="stat-grid">' +
      '<div class="stat-card"><span class="stat-label">累计作答</span><strong>' + ov.attempt_total + '<small>次</small></strong><span class="stat-foot">答对 ' + ov.correct_total + ' 次</span></div>' +
      '<div class="stat-card"><span class="stat-label">总正确率</span><strong>' + pctText(ov.accuracy) + '</strong><span class="stat-foot">全部作答记录</span></div>' +
      '<div class="stat-card"><span class="stat-label">近 14 天活跃</span><strong>' + activeDays + '<small>天</small></strong><span class="stat-foot">有作答记录的天数</span></div>' +
      '<div class="stat-card"><span class="stat-label">当前等级</span><strong>Lv.' + ov.level.level + '</strong><span class="stat-foot">' + esc(ov.level.title) + ' · ' + ov.level.xp + ' XP</span></div>' +
      '</div>' +
      '<div class="panel stats-panel"><div class="panel-head"><h2>近 14 天答题</h2><span class="hint">绿色答对 · 红色答错，悬停看当天详情</span></div>' +
      '<div class="trend-chart">' + bars + '</div></div>' +
      '<div class="panel stats-panel"><div class="panel-head"><h2>掌握度分布</h2><span class="hint">共 ' + s.kp_total + ' 个知识点</span></div>' +
      '<div class="dist-bar big">' + distSegs + '</div><div class="dist-legend">' + distLegend + '</div></div>' +
      '<div class="panel stats-panel"><div class="panel-head"><h2>最近错题</h2><span class="hint">最新收进错题本的题</span></div>' + recentHtml + '</div>';
  }

  function renderLearner() {
    var main = $('#main');
    var ov = state.overview;
    var s = ov.stats;
    var rec = ov.recommend;
    var wrongCount = state.wrongbook ? state.wrongbook.items.length : 0;
    var favCount = state.favorites ? state.favorites.items.length : 0;

    var statsHtml = '<div class="stat-grid">' +
      '<div class="stat-card"><span class="stat-label">已掌握知识点</span><strong>' + s.mastered + '<small>/ ' + s.kp_total + '</small></strong>' +
      '<span class="stat-foot">正确率 ≥ 85% 且至少练 2 次</span></div>' +
      '<div class="stat-card"><span class="stat-label">平均掌握度</span><strong>' + pctText(s.avg_score) + '</strong>' +
      '<span class="stat-foot">按最近 5 次作答加权</span></div>' +
      '<div class="stat-card warm"><span class="stat-label">待攻克</span><strong>' + s.weak + '<small>个</small></strong>' +
      '<span class="stat-foot">待巩固 ' + s.consolidating + ' · 待复习 ' + s.due + ' · 未开始 ' + s.new + '</span></div>' +
      '<div class="stat-card"><span class="stat-label">累计作答</span><strong>' + ov.attempt_total + '<small>次</small></strong>' +
      '<span class="stat-foot">正确率 ' + pctText(ov.accuracy) + ' · ' + esc(ov.learner.name) + '</span></div></div>';

    var recHtml = rec ? '<section class="recommend-card">' +
      '<div><div class="rc-tag">建议下一步 · ' + esc(rec.status_label) + '</div>' +
      '<h2>' + esc(rec.kp_title) + '</h2><p>' + esc(rec.reason) + '</p></div>' +
      '<button class="btn btn-light" data-action="practice-kp" data-kp="' + esc(rec.kp_id) + '">开始练习 →</button>' +
      '</section>' : '';

    var toolbar = '<div class="practice-toolbar">' +
      '<button class="btn btn-primary" data-action="smart-practice">开始智能练习</button>' +
      '<label class="tool-inline">每组 <select id="groupSize">' +
      [5, 10, 20].map(function (n) { return '<option value="' + n + '"' + (n === state.groupSize ? ' selected' : '') + '>' + n + '</option>'; }).join('') +
      '</select> 题</label>' +
      '<button class="btn" data-action="start-recite">背题模式</button>' +
      '<button class="btn btn-ghost" data-action="open-settings">学习数据</button>' +
      '</div>';

    var tabsHtml = '<div class="tabs">' +
      '<button class="tab ' + (state.learnerTab === 'kps' ? 'active' : '') + '" data-ltab="kps">知识点掌握</button>' +
      '<button class="tab ' + (state.learnerTab === 'wrong' ? 'active' : '') + '" data-ltab="wrong">错题本 <span class="badge ' + (wrongCount ? '' : 'zero') + '">' + wrongCount + '</span></button>' +
      '<button class="tab ' + (state.learnerTab === 'fav' ? 'active' : '') + '" data-ltab="fav">收藏 <span class="badge ' + (favCount ? '' : 'zero') + '">' + favCount + '</span></button>' +
      '<button class="tab ' + (state.learnerTab === 'starmap' ? 'active' : '') + '" data-ltab="starmap">考点星图</button>' +
      '<button class="tab ' + (state.learnerTab === 'stats' ? 'active' : '') + '" data-ltab="stats">学习统计</button>' +
      '</div>';

    var body = '';
    if (state.learnerTab === 'kps') {
      body = '<div class="kp-list">' + ov.kps.map(function (k, i) {
        var w = k.score === null ? 0 : Math.round(k.score * 100);
        return '<button class="kp-row" data-action="open-kp" data-kp="' + esc(k.id) + '">' +
          '<span class="kp-no">' + ('0' + (i + 1)).slice(-2) + '</span>' +
          '<span class="kp-main"><span class="kp-title">' + esc(k.title) + '</span>' +
          '<span class="kp-summary">' + esc(k.summary || '') + '</span></span>' +
          '<span class="kp-meter"><span class="bar ' + barClass(k.status) + '"><i style="width:' + w + '%"></i></span>' +
          '<span class="kp-score">' + (k.score === null ? '—' : w + '%') + '</span></span>' +
          '<span class="chip status-' + k.status + '">' + esc(k.status_label) + '</span>' +
          '<span class="kp-arrow">→</span></button>';
      }).join('') + '</div>';
    } else if (state.learnerTab === 'wrong') {
      body = renderWrongbook();
    } else if (state.learnerTab === 'fav') {
      body = renderFavorites();
    } else if (state.learnerTab === 'starmap') {
      body = renderStarMap();
    } else {
      body = renderStats();
    }

    main.innerHTML = '<section class="hero learner-hero">' + HERO_DECOR +
      '<div class="hero-text"><span class="eyebrow">' + VIEW_LABEL.learner + '</span>' +
      '<h1>' + esc(ov.pack.name) + '</h1>' +
      '<p class="sub">' + esc(ov.pack.description || '') + '</p></div></section>' +
      renderLevelBanner(ov) + statsHtml + recHtml + toolbar + tabsHtml + body;

    $('[data-action="open-levels"]', main).addEventListener('click', function () { openLevelsModal(); });
    $all('[data-ltab]', main).forEach(function (b) {
      b.addEventListener('click', function () {
        state.learnerTab = b.dataset.ltab;
        renderLearner();
      });
    });
    $all('[data-action="open-kp"]', main).forEach(function (b) {
      if (b.closest && b.closest('.starmap')) return;
      b.addEventListener('click', function () { openLearnerKp(b.dataset.kp); });
    });
    $all('[data-action="practice-kp"]', main).forEach(function (b) {
      b.addEventListener('click', function () { startPractice({ kpId: b.dataset.kp }); });
    });
    $all('[data-action="practice-wrong"]', main).forEach(function (b) {
      b.addEventListener('click', function () { startPractice({ mode: 'wrong', count: 20 }); });
    });
    $all('[data-action="toggle-fav"]', main).forEach(function (b) {
      b.addEventListener('click', function () { handleToggleFav(b); });
    });
    $('[data-action="smart-practice"]', main).addEventListener('click', function () { startPractice({}); });
    $('[data-action="start-recite"]', main).addEventListener('click', function () { startRecite({}); });
    $('[data-action="open-settings"]', main).addEventListener('click', function () { openSettingsModal(); });
    var gs = $('#groupSize', main);
    if (gs) gs.addEventListener('change', function () { state.groupSize = parseInt(gs.value, 10) || 10; });
  }

  function handleToggleFav(btn) {
    var qid = btn.dataset.q;
    var on = btn.dataset.on !== '1';
    apiPost('/api/learner/favorite', { pack_id: state.packId, question_id: qid, on: on }).then(function () {
      btn.dataset.on = on ? '1' : '0';
      btn.classList.toggle('on', on);
      btn.textContent = on ? '★' : '☆';
      btn.title = on ? '取消收藏' : '收藏这道题';
      toast(on ? '已收藏，可在「收藏」里查看' : '已取消收藏');
      if (state.view === 'learner' && !state.practice && !state.recite) {
        refreshLearnerData(true).catch(function () {});
      }
    }).catch(function (e) { toast(e.message); });
  }

  // ---------------------------- 学习者考点抽屉 / 讲义 ---------------------------- //
  function openLearnerKp(kpId) {
    var kp = null;
    (state.overview.kps || []).forEach(function (k) { if (k.id === kpId) kp = k; });
    if (!kp) return;
    var w = kp.score === null ? 0 : Math.round(kp.score * 100);
    var prereqs = (kp.prerequisites || []).map(function (pid) {
      var p = (state.overview.kps || []).filter(function (k) { return k.id === pid; })[0];
      return '<span class="chip soft">' + esc(p ? p.title : pid) + '</span>';
    }).join('') || '<span class="muted">无（起点考点）</span>';
    var lectureReady = !!kp.mnemonic || (kp.points && kp.points.length) || (kp.pitfalls && kp.pitfalls.length);
    var canLecture = kp.status === 'weak';
    var lectureBtn = '<button class="btn ' + (canLecture ? 'btn-primary' : '') + ' btn-sm" data-action="kp-lecture"' + (canLecture ? '' : ' disabled') + '>专属讲义</button>';
    var lectureHint = canLecture ? '当前是薄弱考点，讲义已点亮' : (kp.status === 'new' ? '先做几题，判定为薄弱后讲义才会亮' : '这块掌握得不错，讲义暂时收起');

    openDrawer('<div class="drawer-head"><div><h2>' + esc(kp.title) + '</h2>' +
      '<div class="sub">' + esc(state.overview.pack.name) + ' · 第 ' + kp.question_count + ' 题可练</div></div>' +
      '<button class="drawer-close">✕</button></div>' +
      '<div class="drawer-body">' +
      (kp.summary ? '<p class="drawer-summary">' + esc(kp.summary) + '</p>' : '') +
      '<div class="divider-stats">' +
      '<div><b>' + (kp.score === null ? '—' : w + '%') + '</b><span>掌握度</span></div>' +
      '<div><b>' + kp.total + '</b><span>累计作答</span></div>' +
      '<div><b>' + kp.question_count + '</b><span>题目数</span></div>' +
      '<div><b>' + esc(kp.status_label) + '</b><span>当前状态</span></div></div>' +
      '<div class="drawer-section-title">前置考点</div><div class="chip-row">' + prereqs + '</div>' +
      '<div class="drawer-section-title">专属讲义</div>' +
      (lectureReady
        ? '<div class="lecture-peek">' + (kp.mnemonic ? '<p class="lecture-peek-line"><b>口诀</b>' + esc(kp.mnemonic) + '</p>' : '') +
          '<div class="drawer-actions">' + lectureBtn + '<span class="drawer-hint">' + lectureHint + '</span></div></div>'
        : '<p class="drawer-hint">这个考点还没有编讲义内容（pack.json 的 mnemonic / points / pitfalls 字段）。</p>') +
      '<div class="drawer-actions big">' +
      '<button class="btn btn-primary" data-action="kp-practice">练这个考点</button>' +
      '<button class="btn" data-action="kp-recite">背题这个考点</button></div>' +
      '</div>');

    var root = $('#drawer');
    var closeBtn = $('.drawer-close', root);
    if (closeBtn) closeBtn.addEventListener('click', closeDrawer);
    var pBtn = $('[data-action="kp-practice"]', root);
    if (pBtn) pBtn.addEventListener('click', function () { closeDrawer(); startPractice({ kpId: kpId }); });
    var rBtn = $('[data-action="kp-recite"]', root);
    if (rBtn) rBtn.addEventListener('click', function () { closeDrawer(); startRecite({ kpId: kpId }); });
    var lBtn = $('[data-action="kp-lecture"]', root);
    if (lBtn && canLecture) lBtn.addEventListener('click', function () { openLecture(kpId); });
  }

  function openLecture(kpId) {
    apiGet('/api/learner/lecture', { pack_id: state.packId, kp_id: kpId }).then(function (d) {
      var kp = d.kp;
      var m = d.mastery;
      var wrongHtml = d.wrong_items.length ? d.wrong_items.map(function (it) {
        var ans = it.correct_answer || [];
        var given = Array.isArray(it.given) ? it.given : (it.given === null || it.given === undefined ? [] : [it.given]);
        var opts = it.options.map(function (o, i) {
          var cls = ans.indexOf(i) >= 0 ? 'correct' : (given.indexOf(i) >= 0 ? 'given-wrong' : '');
          return '<span class="lecture-opt ' + cls + '">' + LETTERS[i] + '. ' + esc(o) + '</span>';
        }).join('');
        return '<div class="lecture-wrong"><div class="lw-stem">✗ ' + esc(it.stem) + '</div>' +
          '<div class="lw-opts">' + opts + '</div>' +
          (it.explanation ? '<div class="lw-exp">' + esc(it.explanation) + '</div>' : '') + '</div>';
      }).join('') : '<p class="lecture-empty">这个考点暂时没有错题记录，保持住。</p>';

      var pointsHtml = (kp.points || []).map(function (p) { return '<li>' + esc(p) + '</li>'; }).join('');
      var pitfallsHtml = (kp.pitfalls || []).map(function (p) { return '<li>' + esc(p) + '</li>'; }).join('');

      var root = $('#modal');
      root.hidden = false;
      root.innerHTML = '<div class="modal-mask"></div><div class="modal lecture-modal">' +
        '<div class="modal-head"><h2>专属讲义 · ' + esc(kp.title) + '</h2><div class="modal-actions">' +
        '<button class="btn btn-ghost btn-sm" data-action="close-modal">关闭</button>' +
        '<button class="btn btn-primary btn-sm" data-action="print-lecture">打印 / 存为 PDF</button></div></div>' +
        '<div class="modal-body"><div class="paper-sheet lecture-sheet">' +
        '<div class="lecture-top"><span class="lecture-tag">薄弱考点专属讲义</span>' +
        '<h2>' + esc(kp.title) + '</h2>' +
        '<p class="lecture-sub">' + esc(kp.summary || '') + '　当前掌握度 ' + pctText(m.score) + '（' + esc(m.status_label) + '，已答 ' + d.attempt_total + ' 次）</p></div>' +
        (kp.mnemonic ? '<div class="lecture-mnemonic"><div class="lm-label">记 忆 口 诀</div><p>' + esc(kp.mnemonic) + '</p></div>' : '') +
        (pointsHtml ? '<div class="lecture-block"><h3>要点</h3><ol class="lecture-points">' + pointsHtml + '</ol></div>' : '') +
        (pitfallsHtml ? '<div class="lecture-block"><h3>易错点</h3><ul class="lecture-pitfalls">' + pitfallsHtml + '</ul></div>' : '') +
        (kp.lecture ? '<div class="lecture-block"><h3>补充讲解</h3><p class="lecture-extra">' + esc(kp.lecture) + '</p></div>' : '') +
        '<div class="lecture-block"><h3>错题回顾</h3>' + wrongHtml + '</div>' +
        '</div></div></div>';

      $('.modal-mask', root).addEventListener('click', closeModal);
      $('[data-action="close-modal"]', root).addEventListener('click', closeModal);
      $('[data-action="print-lecture"]', root).addEventListener('click', function () { window.print(); });
    }).catch(function (e) { toast(e.message); });
  }

  function openLevelsModal() {
    var lv = state.overview.level;
    var rows = lv.ladder.map(function (item) {
      var cur = item.level === lv.level;
      return '<div class="ladder-row ' + (cur ? 'cur' : '') + '">' +
        '<span class="ladder-lv">Lv.' + item.level + '</span>' +
        '<span class="ladder-title">' + esc(item.title) + '</span>' +
        '<span class="ladder-xp">' + item.xp + ' XP' + (cur ? ' ← 当前' : '') + '</span></div>';
    }).join('');
    var root = $('#modal');
    root.hidden = false;
    root.innerHTML = '<div class="modal-mask"></div><div class="modal level-modal">' +
      '<div class="modal-head"><h2>等级阶梯</h2><div class="modal-actions">' +
      '<button class="btn btn-ghost btn-sm" data-action="close-modal">关闭</button></div></div>' +
      '<div class="modal-body"><p class="level-modal-hint">经验只来自真实作答：答对 +10，答错 +1，只涨不退，不设签到。当前 <b>' + lv.xp + ' XP</b> · Lv.' + lv.level + ' ' + esc(lv.title) + '</p>' +
      '<div class="ladder">' + rows + '</div></div></div>';
    $('.modal-mask', root).addEventListener('click', closeModal);
    $('[data-action="close-modal"]', root).addEventListener('click', closeModal);
  }

  function openSettingsModal() {
    var root = $('#modal');
    root.hidden = false;
    root.innerHTML = '<div class="modal-mask"></div><div class="modal settings-modal">' +
      '<div class="modal-head"><h2>学习数据</h2><div class="modal-actions">' +
      '<button class="btn btn-ghost btn-sm" data-action="close-modal">关闭</button></div></div>' +
      '<div class="modal-body">' +
      '<div class="setting-row"><div><b>导出学习数据</b><p>把当前学科包的作答记录、错题本、收藏导出成一个 JSON 备份文件。</p></div>' +
      '<button class="btn btn-sm" data-action="export-data">导出 JSON</button></div>' +
      '<div class="setting-row"><div><b>导入学习数据</b><p>选择之前导出的 JSON 备份，覆盖当前学科包的作答记录与收藏；题库本身不变。</p></div>' +
      '<span class="import-tools"><input id="importFile" class="file-input" type="file" accept="application/json,.json">' +
      '<button class="btn btn-sm" data-action="import-data">导入 JSON</button></span></div>' +
      '<div class="setting-row"><div><b>重新扫描学科包</b><p>在 packs/ 目录里放了新学科包之后点这里，不用重启服务。</p></div>' +
      '<button class="btn btn-sm" data-action="reload-packs">重新扫描</button></div>' +
      '<div class="setting-row danger"><div><b>重置本学科包学习进度</b><p>会清空本学科包的学习者作答记录、错题本和收藏，经验与掌握度归零，不可撤销。</p></div>' +
      '<button class="btn btn-sm btn-danger" data-action="reset-learner">重置…</button></div>' +
      '</div></div>';
    $('.modal-mask', root).addEventListener('click', closeModal);
    $('[data-action="close-modal"]', root).addEventListener('click', closeModal);
    $('[data-action="export-data"]', root).addEventListener('click', function () {
      apiGet('/api/learner/export', { pack_id: state.packId }).then(function (payload) {
        var blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'learning-system-' + state.packId + '-' + new Date().toISOString().slice(0, 10) + '.json';
        document.body.appendChild(a); a.click(); document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
        toast('已导出 JSON 备份');
      }).catch(function (e) { toast(e.message); });
    });
    $('[data-action="import-data"]', root).addEventListener('click', function () {
      var input = $('#importFile', root);
      var file = input && input.files && input.files[0];
      if (!file) { toast('先选择一个 JSON 备份文件'); return; }
      file.text().then(function (text) {
        var backup;
        try { backup = JSON.parse(text); } catch (e) { throw new Error('这个文件不是合法的 JSON'); }
        if (!window.confirm('导入会覆盖当前学科包的作答记录和收藏，确定继续吗？')) return null;
        return apiPost('/api/learner/import', { backup: backup, mode: 'replace' });
      }).then(function (r) {
        if (!r) return;
        closeModal();
        toast('已导入 ' + r.added_attempts + ' 条作答记录' + (r.skipped_attempts ? '（跳过 ' + r.skipped_attempts + ' 条无效题号）' : ''));
        loadLearner();
      }).catch(function (e) { toast(e.message); });
    });
    $('[data-action="reload-packs"]', root).addEventListener('click', function () {
      apiPost('/api/packs/reload', {}).then(function () {
        return apiGet('/api/meta');
      }).then(function (meta) {
        state.meta = meta;
        closeModal();
        renderHeader();
        toast('学科包已重新扫描');
        loadLearner();
      }).catch(function (e) { toast(e.message); });
    });
    $('[data-action="reset-learner"]', root).addEventListener('click', function () {
      var txt = window.prompt('重置会清空本学科包的学习记录。请输入 RESET 四个大写字母确认：');
      if (txt !== 'RESET') { toast('已取消'); return; }
      apiPost('/api/learner/reset', { pack_id: state.packId, confirm: 'RESET' }).then(function (r) {
        closeModal();
        toast('已重置，删除 ' + r.deleted_attempts + ' 条作答记录');
        loadLearner();
      }).catch(function (e) { toast(e.message); });
    });
  }

  // ---------------------------- 逐题练习（学测分离） ---------------------------- //
  function startPractice(opts) {
    opts = opts || {};
    var main = $('#main');
    main.innerHTML = '<div class="loading">正在准备题目…</div>';
    var count = opts.count || state.groupSize || 10;
    apiGet('/api/learner/practice', {
      pack_id: state.packId,
      kp_id: opts.kpId || '',
      mode: opts.mode || 'smart',
      count: count,
    }).then(function (data) {
      if (!data.items.length) {
        toast(data.mode === 'wrong' ? '错题本还是空的，先去做几题吧' : '这个知识点暂时没有题目');
        renderLearner();
        return;
      }
      state.recite = null;
      state.practice = {
        title: data.title,
        mode: data.mode,
        kpId: data.kp_id || null,
        items: data.items,
        index: 0,
        selected: data.items[0].type === 'multi' ? [] : null,
        results: {},
        finished: false,
      };
      renderPractice();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }).catch(function (e) {
      main.innerHTML = errorBox(e.message);
    });
  }

  function renderPractice() {
    var main = $('#main');
    var p = state.practice;
    if (!p) { loadLearner(); return; }
    if (p.finished) { renderResult(); return; }

    var q = p.items[p.index];
    var total = p.items.length;
    var res = p.results[q.id];
    var submitted = !!res;
    var isMulti = q.type === 'multi';

    var optionsHtml = q.options.map(function (opt, i) {
      var cls = '';
      var chosen = isMulti ? (p.selected || []).indexOf(i) >= 0 : p.selected === i;
      if (submitted) {
        if (chosen) cls = res.correct ? 'correct' : 'wrong';
        else if (chosen === false && !isMulti && res.correct) cls = '';
      } else if (chosen) {
        cls = 'selected';
      }
      return '<button class="option ' + cls + '" data-action="choose" data-i="' + i + '"' + (submitted ? ' disabled' : '') + '>' +
        '<span class="opt-letter">' + LETTERS[i] + '</span><span>' + esc(opt) + '</span>' +
        (isMulti && !submitted && chosen ? '<span class="opt-check">✓</span>' : '') + '</button>';
    }).join('');

    var afterHtml = '';
    if (submitted) {
      afterHtml = '<div class="feedback ' + (res.correct ? 'good' : 'bad') + '">' +
        '<div class="fb-title">' + (res.correct ? '✓ 回答正确 · 经验 +' + res.xp_gain : '✗ 答错了 · 经验 +' + res.xp_gain + '，正确答案和解析在本组结束后展开') + '</div>' +
        '<div class="fb-kp">知识点「' + esc(res.kp.title) + '」更新为 ' +
        '<span class="chip status-' + res.kp.status + '">' + esc(res.kp.status_label) + '</span>' +
        (res.kp.score === null ? '' : Math.round(res.kp.score * 100) + '%') +
        '　<span class="fb-xp">当前 Lv.' + res.level.level + ' · ' + res.level.xp + ' XP</span></div></div>';
    }

    var actions = submitted
      ? '<button class="btn btn-primary" data-action="next-q">' + (p.index === total - 1 ? '查看本组解析 →' : '下一题 →') + '</button>'
      : '<button class="btn btn-primary" data-action="submit-q"' + (isEmptySelection(p, q) ? ' disabled' : '') + '>' + (isMulti ? '提交多选' : '提交答案') + '</button>';

    var answered = Object.keys(p.results).length;
    var progress = Math.round(((p.index + (submitted ? 1 : 0)) / total) * 100);
    var endBtn = '<button class="btn btn-ghost btn-sm" data-action="finish-group">结束本组看解析</button>';

    main.innerHTML = '<div class="practice-wrap">' +
      '<div class="practice-head">' +
      '<button class="btn btn-ghost btn-sm" data-action="exit-practice">← 返回总览</button>' +
      '<span class="practice-title">' + esc(p.title) + '</span>' +
      '<div class="practice-progress"><i style="width:' + progress + '%"></i></div>' +
      '<span class="progress-text">第 ' + (p.index + 1) + ' / ' + total + ' 题 · 已答 ' + answered + '</span>' + endBtn + '</div>' +
      '<div class="question-card">' +
      '<div class="question-meta"><span class="chip soft">' + esc(q.kp_title) + '</span>' +
      '<span class="chip soft">' + typeLabel(q.type) + '</span>' + starBtn(q.id, q.favorite) + '</div>' +
      '<div class="question-stem">' + esc(q.stem) + '</div>' +
      '<div class="options ' + (isMulti ? 'multi' : '') + '">' + optionsHtml + '</div>' + afterHtml +
      '<div class="question-actions">' + actions + '</div></div>' +
      '<p class="practice-note">学测分离：一组题做完（或点「结束本组看解析」）后统一展开正确答案、解析和错题回顾。</p></div>';

    $all('[data-action="choose"]', main).forEach(function (b) {
      b.addEventListener('click', function () {
        if (submitted) return;
        var idx = parseInt(b.dataset.i, 10);
        if (isMulti) {
          var arr = p.selected || [];
          var pos = arr.indexOf(idx);
          if (pos >= 0) arr.splice(pos, 1); else arr.push(idx);
          arr.sort(function (a, b2) { return a - b2; });
          p.selected = arr;
        } else {
          p.selected = idx;
        }
        renderPractice();
      });
    });
    var submitBtn = $('[data-action="submit-q"]', main);
    if (submitBtn) submitBtn.addEventListener('click', submitCurrent);
    var nextBtn = $('[data-action="next-q"]', main);
    if (nextBtn) nextBtn.addEventListener('click', nextQuestion);
    var exitBtn = $('[data-action="exit-practice"]', main);
    if (exitBtn) exitBtn.addEventListener('click', loadLearner);
    var finBtn = $('[data-action="finish-group"]', main);
    if (finBtn) finBtn.addEventListener('click', function () {
      if (answered === 0) { toast('还没答题，先做一题吧'); return; }
      p.finished = true;
      renderPractice();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    $all('[data-action="toggle-fav"]', main).forEach(function (b) {
      b.addEventListener('click', function () {
        var qid = b.dataset.q;
        var on = b.dataset.on !== '1';
        apiPost('/api/learner/favorite', { pack_id: state.packId, question_id: qid, on: on }).then(function () {
          p.items.forEach(function (it) { if (it.id === qid) it.favorite = on; });
          b.dataset.on = on ? '1' : '0';
          b.classList.toggle('on', on);
          b.textContent = on ? '★' : '☆';
          toast(on ? '已收藏' : '已取消收藏');
        }).catch(function (e) { toast(e.message); });
      });
    });
  }

  function isEmptySelection(p, q) {
    if (q.type === 'multi') return !p.selected || !p.selected.length;
    return p.selected === null || p.selected === undefined;
  }

  function submitCurrent() {
    var p = state.practice;
    if (!p) return;
    var q = p.items[p.index];
    if (isEmptySelection(p, q)) return;
    var chosen = q.type === 'multi' ? p.selected.slice().sort(function (a, b) { return a - b; }) : p.selected;
    apiPost('/api/learner/answer', { pack_id: state.packId, question_id: q.id, answer: chosen })
      .then(function (res) {
        res.given = chosen;
        if (res.level) state.overview.level = res.level;
        p.results[q.id] = res;
        renderPractice();
      }).catch(function (e) { toast(e.message); });
  }

  function nextQuestion() {
    var p = state.practice;
    if (!p) return;
    if (p.index < p.items.length - 1) {
      p.index += 1;
      var nq = p.items[p.index];
      p.selected = nq.type === 'multi' ? [] : null;
      renderPractice();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else {
      p.finished = true;
      renderPractice();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  function renderResult() {
    var main = $('#main');
    var p = state.practice;
    var total = p.items.length;
    var answered = 0, correct = 0, xpGain = 0;
    p.items.forEach(function (q) {
      var r = p.results[q.id];
      if (!r) return;
      answered += 1;
      if (r.correct) correct += 1;
      xpGain += r.xp_gain || 0;
    });

    var listHtml = p.items.map(function (q, idx) {
      var r = p.results[q.id];
      if (!r) {
        return '<div class="result-item skip"><span class="mark">–</span><div><div>' + (idx + 1) + '. ' + esc(q.stem) +
          '</div><span class="ri-sub">未作答 · ' + esc(q.kp_title) + '</span></div></div>';
      }
      var ok = r.correct;
      var yourAns = answerFull(q, r.given);
      var correctAns = answerFull(q, r.correct_answer);
      return '<div class="result-item ' + (ok ? 'ok' : 'no') + '">' +
        '<span class="mark">' + (ok ? '✓' : '✗') + '</span>' +
        '<div class="ri-main"><div>' + (idx + 1) + '. ' + esc(q.stem) + '</div>' +
        '<span class="ri-sub">' + esc(q.kp_title) + ' · ' + typeLabel(q.type) +
        (ok ? '' : ' · 你的答案：' + esc(yourAns) + ' → 正确答案：' + esc(correctAns)) + '</span>' +
        (r.explanation ? '<div class="ri-explain">' + esc(r.explanation) + '</div>' : '') +
        '</div></div>';
    }).join('');

    main.innerHTML = '<div class="practice-wrap"><div class="result-card">' +
      '<div class="result-score">' + correct + ' / ' + answered + '</div>' +
      '<div class="result-label">本次「' + esc(p.title) + '」：已答 ' + answered + ' / ' + total + ' 题，答对 ' + correct + ' 题' + (xpGain ? ' · 经验 +' + xpGain : '') + '</div>' +
      '<div class="result-list">' + listHtml + '</div>' +
      '<div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">' +
      '<button class="btn" data-action="exit-practice">返回总览</button>' +
      '<button class="btn btn-primary" data-action="again-practice">再练一组</button>' +
      '</div></div></div>';

    $('[data-action="exit-practice"]', main).addEventListener('click', loadLearner);
    $('[data-action="again-practice"]', main).addEventListener('click', function () {
      startPractice({ kpId: p.kpId, mode: p.mode, count: p.mode === 'wrong' ? 20 : undefined });
    });
  }

  // ---------------------------- 背题模式 ---------------------------- //
  function startRecite(opts) {
    opts = opts || {};
    var main = $('#main');
    main.innerHTML = '<div class="loading">正在准备背题卡…</div>';
    apiGet('/api/learner/recite', { pack_id: state.packId, kp_id: opts.kpId || '', count: opts.count || 0 }).then(function (data) {
      if (!data.items.length) {
        toast('没有可背的题目');
        loadLearner();
        return;
      }
      state.practice = null;
      state.recite = {
        title: data.title,
        kpId: data.kp_id || null,
        all: data.items,
        queue: data.items.slice(),
        total: data.items.length,
        known: 0,
        again: 0,
        round: 1,
      };
      renderRecite();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }).catch(function (e) {
      main.innerHTML = errorBox(e.message);
    });
  }

  function renderRecite() {
    var main = $('#main');
    var r = state.recite;
    if (!r) { loadLearner(); return; }
    if (!r.queue.length) {
      main.innerHTML = '<div class="practice-wrap"><div class="result-card">' +
        '<div class="result-score">全部记住了</div>' +
        '<div class="result-label">「' + esc(r.title) + '」共 ' + r.total + ' 题，本遍走完</div>' +
        '<div class="result-list">' +
        '<div class="result-item ok"><span class="mark">✓</span><div>记住 ' + r.known + ' 次<span class="ri-sub">按「记住了」的次数累计</span></div></div>' +
        '<div class="result-item no"><span class="mark">↻</span><div>回头再背 ' + r.again + ' 次<span class="ri-sub">按「没记住」放回队尾的次数累计</span></div></div>' +
        '</div><div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">' +
        '<button class="btn" data-action="exit-practice">返回总览</button>' +
        '<button class="btn btn-primary" data-action="recite-restart">再背一遍</button>' +
        '</div></div></div>';
      $('[data-action="exit-practice"]', main).addEventListener('click', loadLearner);
      $('[data-action="recite-restart"]', main).addEventListener('click', function () {
        startRecite({ kpId: r.kpId });
      });
      return;
    }

    var q = r.queue[0];
    var correct = Array.isArray(q.answer) ? q.answer : [q.answer];
    var optionsHtml = q.options.map(function (opt, i) {
      var isAns = correct.indexOf(i) >= 0;
      return '<div class="option reveal ' + (isAns ? 'correct' : '') + '">' +
        '<span class="opt-letter">' + LETTERS[i] + '</span><span>' + esc(opt) + '</span>' +
        (isAns ? '<span class="opt-right">✓ 正确答案</span>' : '') + '</div>';
    }).join('');

    main.innerHTML = '<div class="practice-wrap">' +
      '<div class="practice-head">' +
      '<button class="btn btn-ghost btn-sm" data-action="exit-practice">← 返回总览</button>' +
      '<span class="practice-title">' + esc(r.title) + '</span>' +
      '<div class="practice-progress"><i style="width:' + Math.round((r.total - r.queue.length) / r.total * 100) + '%"></i></div>' +
      '<span class="progress-text">还剩 ' + r.queue.length + ' / ' + r.total + ' 题</span></div>' +
      '<div class="question-card recite-card">' +
      '<div class="question-meta"><span class="chip soft">' + esc(q.kp_title) + '</span><span class="chip soft">' + typeLabel(q.type) + '</span>' +
      starBtn(q.id, q.favorite) + '<span class="recite-flag">背题 · 答案已展开</span></div>' +
      '<div class="question-stem">' + esc(q.stem) + '</div>' +
      '<div class="options ' + (q.type === 'multi' ? 'multi' : '') + '">' + optionsHtml + '</div>' +
      (q.explanation ? '<div class="explanation recite-exp"><b>解析：</b>' + esc(q.explanation) + '</div>' : '') +
      '<div class="recite-actions">' +
      '<button class="btn" data-action="recite-again">没记住，回头再背</button>' +
      '<button class="btn btn-primary" data-action="recite-known">记住了 ✓</button></div>' +
      '</div></div>';

    $('[data-action="exit-practice"]', main).addEventListener('click', loadLearner);
    $('[data-action="recite-known"]', main).addEventListener('click', function () {
      r.known += 1;
      r.queue.shift();
      renderRecite();
    });
    $('[data-action="recite-again"]', main).addEventListener('click', function () {
      r.again += 1;
      r.queue.push(r.queue.shift());
      renderRecite();
    });
    $all('[data-action="toggle-fav"]', main).forEach(function (b) {
      b.addEventListener('click', function () {
        var qid = b.dataset.q;
        var on = b.dataset.on !== '1';
        apiPost('/api/learner/favorite', { pack_id: state.packId, question_id: qid, on: on }).then(function () {
          b.dataset.on = on ? '1' : '0';
          b.classList.toggle('on', on);
          b.textContent = on ? '★' : '☆';
          toast(on ? '已收藏' : '已取消收藏');
        }).catch(function (e) { toast(e.message); });
      });
    });
  }

  // ------------------------------------------------------------------ //
  // 教学者视角
  // ------------------------------------------------------------------ //
  function loadTeacher() {
    var main = $('#main');
    state.practice = null;
    state.recite = null;
    var classes = (state.meta && state.meta.classes) || [];
    if (!classes.length) {
      main.innerHTML = '<div class="empty-state"><strong>还没有班级</strong>建一个班级、粘贴学生名单，就能开始记录学情。<br><br>' +
        '<button class="btn btn-primary" data-action="new-class">＋ 新建班级</button></div>';
      var btn = $('[data-action="new-class"]', main);
      if (btn) btn.addEventListener('click', openClassModal);
      return;
    }
    if (!state.classId) state.classId = String(classes[0].id);
    main.innerHTML = '<div class="loading">正在加载…</div>';
    Promise.all([
      apiGet('/api/teacher/overview', { class_id: state.classId }),
      apiGet('/api/teacher/papers', { class_id: state.classId }),
    ]).then(function (res) {
      state.teacher = res[0];
      state.papers = res[1].items || [];
      state.selectedKps = {};
      res[0].weak_ranking.slice(0, 3).forEach(function (id) { state.selectedKps[id] = true; });
      renderTeacher();
    }).catch(function (e) {
      main.innerHTML = errorBox(e.message);
    });
  }

  function renderTeacher() {
    var main = $('#main');
    var t = state.teacher;
    var s = t.stats;
    var total = t.stats.students || 1;
    var kpById = {};
    t.kps.forEach(function (k) { kpById[k.id] = k; });

    var statsHtml = '<div class="stat-grid">' +
      '<div class="stat-card"><span class="stat-label">班级人数</span><strong>' + s.students + '<small>人</small></strong>' +
      '<span class="stat-foot">' + esc(t.class.name) + '</span></div>' +
      '<div class="stat-card"><span class="stat-label">班级平均掌握度</span><strong>' + pctText(s.avg_score) + '</strong>' +
      '<span class="stat-foot">先算个人，再汇总到全班</span></div>' +
      '<div class="stat-card"><span class="stat-label">已掌握占比</span><strong>' + pctText(s.mastered_rate) + '</strong>' +
      '<span class="stat-foot">已覆盖 ' + pctText(s.coverage) + ' 的知识点</span></div>' +
      '<div class="stat-card warm"><span class="stat-label">待攻克人次</span><strong>' + s.weak_incidents + '<small>人次</small></strong>' +
      '<span class="stat-foot">按「学生 × 知识点」统计</span></div></div>';

    var rankHtml = t.weak_ranking.slice().map(function (id, i) {
      var k = kpById[id];
      var d = k.distribution;
      var segs = [
        ['mastered', d.mastered], ['consolidating', d.consolidating],
        ['weak', d.weak], ['due', d.due || 0], ['new', d.new],
      ].filter(function (x) { return x[1] > 0; }).map(function (x) {
        return '<span class="dist-' + x[0] + '" style="width:' + (x[1] / total * 100).toFixed(1) + '%"></span>';
      }).join('');
      return '<button class="rank-row' + (i < 3 ? ' top' + (i + 1) : '') + '" data-action="kp-detail" data-kp="' + esc(k.id) + '">' +
        '<span class="rank-no">' + (i + 1) + '</span>' +
        '<span style="min-width:0"><div class="rank-title">' + esc(k.title) + '</div>' +
        '<div class="rank-sub">已掌握 ' + d.mastered + ' 人 · 待攻克 ' + k.weak_count + ' 人' + (k.new_count ? ' · 未开始 ' + k.new_count + ' 人' : '') + '</div></span>' +
        '<span class="dist-bar" title="已掌握 / 待巩固 / 待攻克 / 未开始">' + segs + '</span>' +
        '<span class="rank-avg">' + pctText(k.avg_score) + '<small>平均</small></span></button>';
    }).join('');

    var historyHtml = state.papers.length ? '<div class="history-list"><div class="drawer-section-title">最近组卷</div>' +
      state.papers.slice(0, 6).map(function (p) {
        return '<button class="history-row" data-action="open-paper" data-id="' + p.id + '">' +
          '<span class="hr-title">' + esc(p.title) + '</span>' +
          '<span class="hr-meta">' + p.question_count + ' 题 · ' + fmtTime(p.created_at) + '</span></button>';
      }).join('') + '</div>' : '';

    var builderHtml = '<div class="panel paper-builder">' +
      '<div class="panel-head"><h2>一键组卷</h2><span class="hint">勾选知识点，生成可打印练习卷</span></div>' +
      '<div class="kp-checks">' + t.kps.map(function (k) {
        return '<button class="check-chip ' + (state.selectedKps[k.id] ? 'on' : '') + '" data-action="toggle-kp" data-kp="' + esc(k.id) + '">' + esc(k.title) + '</button>';
      }).join('') + '</div>' +
      '<div class="builder-row"><span>每个知识点</span><input type="number" id="perKp" min="1" max="10" value="' + state.perKp + '"><span>道题</span>' +
      '<input type="text" id="paperTitle" placeholder="试卷标题（可留空自动生成）"></div>' +
      '<button class="btn btn-primary" data-action="build-paper">生成练习卷</button>' + historyHtml + '</div>';

    var rowsHtml = t.students.map(function (st) {
      var w = st.avg_score === null ? 0 : Math.round(st.avg_score * 100);
      var bc = st.avg_score === null ? 'gray' : (st.avg_score >= 0.85 ? '' : (st.avg_score >= 0.6 ? 'amber' : 'red'));
      return '<tr data-action="student-detail" data-id="' + st.id + '">' +
        '<td class="muted">' + esc(st.seat_no) + '</td>' +
        '<td class="name-cell">' + esc(st.name) + '</td>' +
        '<td>' + st.attempts + '</td>' +
        '<td>' + st.mastered + '</td>' +
        '<td>' + st.weak + '</td>' +
        '<td><span class="mini-bar"><span class="bar ' + bc + '"><i style="width:' + w + '%"></i></span>' + pctText(st.avg_score) + '</span></td>' +
        '<td>' + (st.weakest_kp ? '<span class="chip status-' + st.weakest_kp.status + '">' + esc(st.weakest_kp.title) + '</span>' : '<span class="muted">—</span>') + '</td>' +
        '</tr>';
    }).join('');

    var tableHtml = '<div class="panel">' +
      '<div class="panel-head"><h2>学生学情</h2><span class="hint">点击任意一行查看个人详情</span>' +
      '<span class="panel-actions"><button class="btn btn-sm" data-action="import-students">＋ 导入名单</button>' +
      '<button class="btn btn-sm" data-action="export-csv">导出 CSV</button></span>' +
      '<span class="more">共 ' + t.students.length + ' 人</span></div>' +
      '<div class="table-wrap"><table class="students"><thead><tr>' +
      '<th>学号</th><th>姓名</th><th>作答</th><th>已掌握</th><th>待攻克</th><th>平均掌握度</th><th>最薄弱考点</th>' +
      '</tr></thead><tbody>' + rowsHtml + '</tbody></table></div></div>';

    main.innerHTML = '<section class="hero teacher-hero">' + HERO_DECOR +
      '<div class="hero-text"><span class="eyebrow">' + VIEW_LABEL.teacher + '</span>' +
      '<h1>' + esc(t.class.name) + '</h1>' +
      '<p class="sub">' + esc(t.pack.name) + ' · 同一个知识库、同一套掌握度规则，聚合到全班</p></div></section>' +
      statsHtml +
      '<div class="teacher-grid">' +
      '<div class="panel"><div class="panel-head"><h2>最薄弱考点</h2><span class="hint">从平均掌握度最低的开始</span>' +
      '<span class="more">点击看明细</span></div><div class="rank-list">' + rankHtml + '</div></div>' +
      builderHtml + '</div>' + tableHtml;

    $all('[data-action="kp-detail"]', main).forEach(function (b) {
      b.addEventListener('click', function () { openKpDrawer(b.dataset.kp); });
    });
    $all('[data-action="toggle-kp"]', main).forEach(function (b) {
      b.addEventListener('click', function () {
        var id = b.dataset.kp;
        if (state.selectedKps[id]) delete state.selectedKps[id];
        else state.selectedKps[id] = true;
        b.classList.toggle('on');
      });
    });
    $('[data-action="build-paper"]', main).addEventListener('click', buildPaper);
    $all('[data-action="student-detail"]', main).forEach(function (tr) {
      tr.addEventListener('click', function () { openStudentDrawer(tr.dataset.id); });
    });
    $all('[data-action="open-paper"]', main).forEach(function (b) {
      b.addEventListener('click', function () {
        apiGet('/api/paper', { id: b.dataset.id }).then(showPaperModal).catch(function (e) { toast(e.message); });
      });
    });
    $('[data-action="import-students"]', main).addEventListener('click', openStudentsModal);
    $('[data-action="export-csv"]', main).addEventListener('click', exportCsv);
  }

  function buildPaper() {
    var t = state.teacher;
    var per = parseInt($('#perKp').value, 10) || 2;
    state.perKp = Math.max(1, Math.min(per, 10));
    var kpIds = t.kps.filter(function (k) { return state.selectedKps[k.id]; }).map(function (k) { return k.id; });
    if (!kpIds.length) { toast('先勾选至少一个知识点'); return; }
    var title = ($('#paperTitle').value || '').trim();
    apiPost('/api/teacher/paper', {
      class_id: t.class.id,
      kp_ids: kpIds,
      count_per_kp: state.perKp,
      title: title || undefined,
    }).then(function (paper) {
      showPaperModal(paper);
      return apiGet('/api/teacher/papers', { class_id: state.classId });
    }).then(function (res) {
      state.papers = res.items || [];
      var panel = $('.paper-builder');
      if (panel && state.teacher) {
        var old = $('.history-list', panel);
        if (old) old.remove();
        var wrap = document.createElement('div');
        wrap.innerHTML = (state.papers.length ? '<div class="history-list"><div class="drawer-section-title">最近组卷</div>' +
          state.papers.slice(0, 6).map(function (p) {
            return '<button class="history-row" data-action="open-paper" data-id="' + p.id + '">' +
              '<span class="hr-title">' + esc(p.title) + '</span>' +
              '<span class="hr-meta">' + p.question_count + ' 题 · ' + fmtTime(p.created_at) + '</span></button>';
          }).join('') + '</div>' : '');
        panel.appendChild(wrap.firstChild);
        $all('[data-action="open-paper"]', panel).forEach(function (b) {
          b.addEventListener('click', function () {
            apiGet('/api/paper', { id: b.dataset.id }).then(showPaperModal).catch(function (e) { toast(e.message); });
          });
        });
      }
    }).catch(function (e) { toast(e.message); });
  }

  function exportCsv() {
    var t = state.teacher;
    if (!t) return;
    var header = ['学号', '姓名', '作答数', '已掌握', '待巩固', '待攻克', '未开始', '平均掌握度', '最薄弱考点'];
    var lines = [header.join(',')];
    t.students.forEach(function (st) {
      var cells = [
        st.seat_no, st.name, st.attempts, st.mastered, st.consolidating, st.weak, st.new,
        st.avg_score === null ? '' : Math.round(st.avg_score * 100) + '%',
        st.weakest_kp ? st.weakest_kp.title : '',
      ].map(function (c) {
        var s = String(c === null || c === undefined ? '' : c);
        return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
      });
      lines.push(cells.join(','));
    });
    var blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '学情_' + (t.class.name || '班级').replace(/[\\/:*?"<>|]/g, '_') + '.csv';
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
    toast('已导出学情 CSV');
  }

  function openClassModal() {
    var packs = (state.meta && state.meta.packs) || [];
    var root = $('#modal');
    root.hidden = false;
    root.innerHTML = '<div class="modal-mask"></div><div class="modal form-modal">' +
      '<div class="modal-head"><h2>新建班级</h2><div class="modal-actions">' +
      '<button class="btn btn-ghost btn-sm" data-action="close-modal">关闭</button></div></div>' +
      '<div class="modal-body">' +
      '<div class="field"><label>班级名称</label><input id="newClassName" type="text" placeholder="例如：五年级 2 班 · 英语"></div>' +
      '<div class="field"><label>学科包</label><select id="newClassPack">' + packs.map(function (p) {
        return '<option value="' + esc(p.id) + '">' + esc(p.name) + '</option>';
      }).join('') + '</select></div>' +
      '<div class="field"><label>备注（可选）</label><input id="newClassNote" type="text" placeholder="例如：2026 秋季学期"></div>' +
      '<div class="form-actions"><button class="btn btn-primary" data-action="create-class">创建班级</button></div>' +
      '</div></div>';
    $('.modal-mask', root).addEventListener('click', closeModal);
    $('[data-action="close-modal"]', root).addEventListener('click', closeModal);
    $('[data-action="create-class"]', root).addEventListener('click', function () {
      var name = ($('#newClassName').value || '').trim();
      if (!name) { toast('请填写班级名称'); return; }
      apiPost('/api/teacher/class', {
        name: name,
        pack_id: $('#newClassPack').value,
        note: ($('#newClassNote').value || '').trim(),
      }).then(function (cls) {
        return apiGet('/api/meta').then(function (meta) {
          state.meta = meta;
          state.classId = String(cls.id);
          state.view = 'teacher';
          closeModal();
          renderHeader();
          toast('班级已创建，接着导入学生名单吧');
          loadTeacher();
        });
      }).catch(function (e) { toast(e.message); });
    });
  }

  function openStudentsModal() {
    var t = state.teacher;
    var root = $('#modal');
    root.hidden = false;
    root.innerHTML = '<div class="modal-mask"></div><div class="modal form-modal">' +
      '<div class="modal-head"><h2>导入学生名单 · ' + esc(t.class.name) + '</h2><div class="modal-actions">' +
      '<button class="btn btn-ghost btn-sm" data-action="close-modal">关闭</button></div></div>' +
      '<div class="modal-body">' +
      '<p class="form-hint">一行一个学生。可以写「01 张三」带学号，也可以只写姓名（自动接着排学号）。</p>' +
      '<div class="field"><textarea id="studentsText" rows="10" placeholder="01 张三&#10;02 李四&#10;王五"></textarea></div>' +
      '<div class="form-actions"><button class="btn btn-primary" data-action="add-students">添加到班级</button></div>' +
      '</div></div>';
    $('.modal-mask', root).addEventListener('click', closeModal);
    $('[data-action="close-modal"]', root).addEventListener('click', closeModal);
    $('[data-action="add-students"]', root).addEventListener('click', function () {
      var text = ($('#studentsText').value || '').trim();
      if (!text) { toast('先粘贴学生名单'); return; }
      apiPost('/api/teacher/students', { class_id: t.class.id, text: text }).then(function (r) {
        closeModal();
        toast('已添加 ' + r.added + ' 名学生');
        loadTeacher();
      }).catch(function (e) { toast(e.message); });
    });
  }

  // ---------------------------- 抽屉 ---------------------------- //
  function openDrawer(html) {
    var root = $('#drawer');
    root.hidden = false;
    root.innerHTML = '<div class="drawer-mask"></div><aside class="drawer">' + html + '</aside>';
    $('.drawer-mask', root).addEventListener('click', closeDrawer);
    var btn = $('.drawer-close', root);
    if (btn) btn.addEventListener('click', closeDrawer);
  }

  function closeDrawer() {
    var root = $('#drawer');
    root.hidden = true;
    root.innerHTML = '';
  }

  function openKpDrawer(kpId) {
    apiGet('/api/teacher/kp', { class_id: state.classId, kp_id: kpId }).then(function (d) {
      var dist = d.distribution;
      var rows = d.students.map(function (s) {
        return '<div class="d-student-row">' +
          '<span class="nm">' + esc(s.seat_no) + ' ' + esc(s.name) + '</span>' +
          '<span class="sc">' + (s.score === null ? '—' : Math.round(s.score * 100) + '%') + ' <small>· ' + s.total + '题</small></span>' +
          '<span style="text-align:right"><span class="chip status-' + s.status + '">' + esc(s.status_label) + '</span></span></div>';
      }).join('');
      var lectureHtml = '';
      if (d.kp.mnemonic || (d.kp.points && d.kp.points.length) || (d.kp.pitfalls && d.kp.pitfalls.length)) {
        lectureHtml = '<div class="drawer-section-title">讲义速览（可讲给学生）</div>' +
          (d.kp.mnemonic ? '<div class="lecture-peek"><p class="lecture-peek-line"><b>口诀</b>' + esc(d.kp.mnemonic) + '</p></div>' : '') +
          ((d.kp.points && d.kp.points.length) ? '<ul class="drawer-points">' + d.kp.points.map(function (p) { return '<li>' + esc(p) + '</li>'; }).join('') + '</ul>' : '') +
          ((d.kp.pitfalls && d.kp.pitfalls.length) ? '<div class="drawer-pitfalls">易错：' + d.kp.pitfalls.map(esc).join('；') + '</div>' : '');
      }
      openDrawer('<div class="drawer-head"><div><h2>' + esc(d.kp.title) + '</h2>' +
        '<div class="sub">' + esc(d.pack.name) + ' · 全班 ' + d.students.length + ' 人</div></div>' +
        '<button class="drawer-close">✕</button></div>' +
        '<div class="drawer-body">' +
        (d.kp.summary ? '<p style="font-size:13.5px;color:var(--ink-soft);margin-bottom:14px">' + esc(d.kp.summary) + '</p>' : '') +
        '<div class="divider-stats">' +
        '<div><b>' + pctText(d.avg_score) + '</b><span>平均掌握度</span></div>' +
        '<div><b>' + dist.mastered + '</b><span>已掌握</span></div>' +
        '<div><b>' + dist.consolidating + '</b><span>待巩固</span></div>' +
        '<div><b>' + dist.weak + '</b><span>待攻克</span></div></div>' +
        lectureHtml +
        '<div class="drawer-section-title">学生明细（薄弱的排在前面）</div>' + rows + '</div>');
    }).catch(function (e) { toast(e.message); });
  }

  function openStudentDrawer(studentId) {
    apiGet('/api/teacher/student', { student_id: studentId }).then(function (d) {
      var sm = d.summary;
      var kpsHtml = d.kps.map(function (kp) {
        var m = d.mastery[kp.id] || { score: null, status: 'new', status_label: '未开始', total: 0 };
        var w = m.score === null ? 0 : Math.round(m.score * 100);
        return '<div class="d-student-row" style="grid-template-columns:minmax(0,1fr) 78px 74px">' +
          '<span class="nm">' + esc(kp.title) + '</span>' +
          '<span class="sc">' + (m.score === null ? '—' : w + '%') + ' <small>· ' + m.total + '题</small></span>' +
          '<span style="text-align:right"><span class="chip status-' + m.status + '">' + esc(m.status_label) + '</span></span></div>';
      }).join('');
      var recentHtml = d.recent.length ? d.recent.map(function (r) {
        return '<div class="recent-item ' + (r.correct ? 'ok' : 'no') + '">' +
          '<span class="mark">' + (r.correct ? '✓' : '✗') + '</span>' +
          '<div>' + esc(r.stem) + '<span class="sub">' + esc(r.kp_title) + ' · ' + fmtTime(r.created_at) + '</span></div></div>';
      }).join('') : '<div class="empty-state" style="padding:24px">还没有作答记录</div>';

      openDrawer('<div class="drawer-head"><div><h2>' + esc(d.student.seat_no) + ' ' + esc(d.student.name) + '</h2>' +
        '<div class="sub">' + esc(d.class.name) + ' · ' + esc(d.pack.name) + '</div></div>' +
        '<button class="drawer-close">✕</button></div>' +
        '<div class="drawer-body">' +
        '<div class="divider-stats">' +
        '<div><b>' + pctText(sm.avg_score) + '</b><span>平均掌握度</span></div>' +
        '<div><b>' + sm.mastered + '</b><span>已掌握</span></div>' +
        '<div><b>' + sm.weak + '</b><span>待攻克</span></div>' +
        '<div><b>' + d.attempt_total + '</b><span>累计作答</span></div></div>' +
        '<div class="drawer-section-title">知识点掌握</div>' + kpsHtml +
        '<div class="drawer-section-title">最近作答（最多 30 条）</div>' + recentHtml +
        '</div>');
    }).catch(function (e) { toast(e.message); });
  }

  // ---------------------------- 试卷弹窗 ---------------------------- //
  function showPaperModal(paper) {
    var root = $('#modal');
    root.hidden = false;
    var itemsHtml = paper.items.map(function (it) {
      var opts = it.options.map(function (o, i) {
        return '<span>' + LETTERS[i] + '. ' + esc(o) + '</span>';
      }).join('');
      return '<div class="paper-q"><div class="pq-stem">' + it.no + '. ' + esc(it.stem) +
        ' <span class="pq-tags">（' + typeLabel(it.type) + ' · ' + esc(it.kp_title) + '）</span></div>' +
        '<div class="pq-opts">' + opts + '</div></div>';
    }).join('');
    var ansHtml = paper.items.map(function (it) {
      return '<div class="paper-ans-row"><b>' + it.no + '. ' + esc(answerLetter(it.answer)) + '</b> ' +
        (it.explanation ? '<span class="exp">' + esc(it.explanation) + '</span>' : '') + '</div>';
    }).join('');

    root.innerHTML = '<div class="modal-mask"></div><div class="modal">' +
      '<div class="modal-head"><h2>练习卷预览</h2><div class="modal-actions">' +
      '<button class="btn btn-ghost btn-sm" data-action="close-modal">关闭</button>' +
      '<button class="btn btn-primary btn-sm" data-action="print-paper">打印 / 存为 PDF</button></div></div>' +
      '<div class="modal-body"><div class="paper-sheet">' +
      '<div class="paper-title">' + esc(paper.title) + '</div>' +
      '<div class="paper-meta">' + esc(paper.class.name) + ' · 共 ' + paper.items.length + ' 题 · 姓名：__________　得分：__________</div>' +
      itemsHtml +
      '<div class="paper-answers"><h3>参考答案与解析</h3>' + ansHtml + '</div>' +
      '</div></div></div>';

    $('.modal-mask', root).addEventListener('click', closeModal);
    $('[data-action="close-modal"]', root).addEventListener('click', closeModal);
    $('[data-action="print-paper"]', root).addEventListener('click', function () { window.print(); });
  }

  function closeModal() {
    var root = $('#modal');
    root.hidden = true;
    root.innerHTML = '';
  }

  // ------------------------------------------------------------------ //
  // 登录门禁（仅当服务端设置访问口令时出现）
  // ------------------------------------------------------------------ //
  function renderLogin() {
    state.meta = null;
    var modal = $('#modal'); if (modal) { modal.hidden = true; modal.innerHTML = ''; }
    var drawer = $('#drawer'); if (drawer) { drawer.hidden = true; drawer.innerHTML = ''; }
    $('#topbar').innerHTML = '<div class="topbar-inner">' +
      '<div class="brand"><div class="brand-mark">' + SPROUT_SVG + '</div>' +
      '<div><div class="brand-name">学习系统</div><div class="brand-sub">Learning System</div></div></div></div>';
    $('#main').innerHTML = '<div class="login-wrap"><div class="login-card">' +
      '<div class="login-mark">' + SPROUT_SVG + '</div>' +
      '<h1>需要访问口令</h1>' +
      '<p class="login-hint">这个学习系统开启了访问保护。请输入部署时设置的访问口令（不是系统账号密码）。</p>' +
      '<div class="field"><label for="loginPassword">访问口令</label>' +
      '<input id="loginPassword" type="password" autocomplete="current-password" placeholder="输入访问口令"></div>' +
      '<button class="btn btn-primary login-btn" data-action="login">进入</button>' +
      '<div id="loginError" class="login-error" hidden></div>' +
      '</div></div>';
    var input = $('#loginPassword');
    var errEl = $('#loginError');
    function submit() {
      var pw = (input.value || '').trim();
      if (!pw) { errEl.textContent = '请输入访问口令'; errEl.hidden = false; return; }
      errEl.hidden = true;
      apiPost('/api/auth/login', { password: pw }).then(function () {
        return apiGet('/api/auth/status');
      }).then(function (st) {
        if (!st.authenticated) throw new Error('登录状态未保存，请检查浏览器 Cookie 设置');
        loadApp();
      }).catch(function (e) {
        errEl.textContent = e.message || '登录失败';
        errEl.hidden = false;
        input.focus();
        input.select();
      });
    }
    $('[data-action="login"]').addEventListener('click', submit);
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); submit(); }
    });
    input.focus();
  }

  // ------------------------------------------------------------------ //
  // 启动
  // ------------------------------------------------------------------ //
  function loadApp() {
    apiGet('/api/meta').then(function (meta) {
      state.meta = meta;
      if (meta.packs.length) state.packId = meta.packs[0].id;
      if (meta.classes.length) state.classId = String(meta.classes[0].id);
      renderHeader();
      loadLearner();
    }).catch(function (e) {
      if (e && e.authRequired) return;
      $('#main').innerHTML = errorBox(e.message);
    });
  }

  function boot() {
    apiGet('/api/auth/status').then(function (st) {
      state.authEnabled = !!st.auth_enabled;
      if (st.auth_enabled && !st.authenticated) {
        renderLogin();
        return;
      }
      loadApp();
    }).catch(function (e) {
      $('#main').innerHTML = errorBox(e.message);
    });

    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        closeModal();
        closeDrawer();
      }
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();