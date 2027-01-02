// Registered for the active view only. Dispose every listener and timer before the next paint.
function selrotiRoute(url) {
  if (typeof window.desktopRoute === "function") window.desktopRoute(url);
  else location.href = url;
}
function mountGestures(cleanup, state, token) {
  function listen(node, event, callback, opt) {
    node.addEventListener(event, callback, opt);
    cleanup.push(() => node.removeEventListener(event, callback, opt));
  }
  const selectable = '.file-entry[data-select],article[data-select],.folderstrip [data-select]';
  if (document.querySelector(selectable)) {
    // One hold recognizer per list instead of six listeners per visible row.
    const list = document.querySelector('main');
    let row, timer, x, y, held = false, moved = false;
    const clear = () => { clearTimeout(timer); timer = null; };
    cleanup.push(clear);
    function select() {
      clear();
      if (!row || held || moved || !row.isConnected) return;
      held = true;
      selrotiRoute(row.dataset.select);
    }
    listen(list, 'touchstart', e => {
      clear();
      row = e.target.closest(selectable);
      moved = e.touches.length !== 1 || !!e.target.closest('.actions');
      held = false;
      if (!row || moved) return;
      x = e.touches[0].clientX;
      y = e.touches[0].clientY;
      timer = setTimeout(select, 360);
    }, {passive:true});
    listen(list, 'touchmove', e => {
      if (!timer) return;
      const t = e.touches[0];
      if (e.touches.length !== 1 || Math.hypot(x-t.clientX,y-t.clientY)>10) {
        moved = true;
        clear();
      }
    }, {passive:true});
    listen(list, 'touchend',clear,{passive:true});
    listen(list, 'touchcancel',()=>{ clear(); moved = true; },{passive:true});
    listen(list, 'contextmenu', e => {
      const target = e.target.closest(selectable);
      if (!target || e.target.closest('.actions')) return;
      e.preventDefault();
      if (target !== row) { row = target; held = moved = false; }
      select();
    });
    listen(list, 'click', e => { if (held && row?.contains(e.target)) e.preventDefault(); }, true);
  }
  mountNavigation(listen,cleanup,token);
  const grant = document.getElementById('grant-access');
  if (grant) {
    const label = grant.querySelector('span'), hint = document.getElementById('grant-hint');
    const seconds = Number(grant.dataset.seconds), original = label.textContent;
    grant.style.setProperty('--hold-time',seconds+'s');
    const route = document.querySelector('main a[href$="/cancel-access"]').getAttribute('href').replace(/cancel-access$/,'grant-task');
    let pointer, start, timer, sent = false;
    grant.hidden = false;
    hint.textContent = 'Release early to cancel.';
    function clearHold(){
      if (pointer===undefined || sent) return;
      clearInterval(timer);
      pointer = undefined;
      grant.classList.remove('holding');
      label.textContent = original;
      console.log('selrotiux:release:'+token);
    }
    function begin(e,id){
      if (!e.isTrusted || sent || document.hidden || pointer!==undefined) return;
      pointer = id;
      start = performance.now();
      console.log('selrotiux:hold:'+token);
      grant.classList.add('holding');
      label.textContent = 'Keep holding · '+seconds+'s';
      timer = setInterval(()=>{
        const elapsed = performance.now()-start;
        if (document.hidden || elapsed>seconds*1000+2500) return clearHold();
        if (elapsed>=seconds*1000+100) {
          clearInterval(timer);
          sent = true;
          label.textContent = 'Starting…';
          selrotiRoute(route);
        } else {
          const next = 'Keep holding · '+Math.max(1,Math.ceil(seconds-elapsed/1000))+'s';
          if (label.textContent!==next) label.textContent = next;
        }
      },60);
    }
    listen(grant,'pointerdown',e=>{
      if (e.button!==0 || !e.isPrimary) return clearHold();
      grant.setPointerCapture(e.pointerId);
      begin(e,e.pointerId);
    });
    listen(grant,'pointermove',e=>{
      if(pointer!==e.pointerId) return;
      const r = grant.getBoundingClientRect();
      if(e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) clearHold();
    });
    listen(grant,'keydown',e=>{if(!e.repeat && e.key===' ') begin(e,'key');});
    listen(document,'pointerdown',e=>{if(pointer!==undefined && pointer!==e.pointerId) clearHold();},true);
    for(const type of ['pointerup','pointercancel','lostpointercapture','keyup','blur']) listen(grant,type,clearHold);
    listen(document,'visibilitychange',clearHold);
    listen(window,'blur',clearHold);
    cleanup.push(clearHold);
  }
  const settings = document.querySelector('.settings-find input');
  if (settings) {
    const sections = [...document.querySelectorAll('.setting-section')];
    const entries = [...document.querySelectorAll('.setting-list .option,.prefs .slab,main>.option,.web-info')];
    let labels;
    function label(node) {
      const walker = document.createTreeWalker(node,NodeFilter.SHOW_TEXT);
      const words = [];
      while(walker.nextNode()) words.push(walker.currentNode.textContent);
      return words.join(' ').toLowerCase().replace(/\s+/g,' ');
    }
    settings.parentElement.hidden = false;
    settings.value = state.settingsQuery || '';
    function filterSettings() {
      const query = settings.value.trim().toLowerCase();
      if (query && !labels) labels = entries.map(label);
      const terms = query.split(/\s+/);
      entries.forEach((node,i)=>{node.hidden = !!query && !terms.every(term=>labels[i].includes(term));});
      for(const section of sections) section.hidden = !section.querySelector('.option:not([hidden])');
      document.querySelector('.prefs').hidden = !document.querySelector('.slab:not([hidden])');
      document.getElementById('settings-empty').hidden = entries.some(node=>!node.hidden);
      console.log('selrotiux:search:'+Number(!!query));
    }
    window.clearProjectSearch = () => {settings.value='';filterSettings();settings.blur();};
    cleanup.push(()=>{delete window.clearProjectSearch;});
    listen(settings,'input',filterSettings);
    if (settings.value || document.querySelector('.setting-list .option[hidden],.prefs .slab[hidden]')) filterSettings();
  }
  const search = document.querySelector('.live-find input');
  if (search) {
    if (!state.search) search.value = '';
    const list = [...document.querySelectorAll('[data-name]')].map(node => [node, node.dataset.name.toLowerCase()]);
    document.querySelector('.native-find').hidden = true;
    search.parentElement.hidden = false;
    let active = false;
    window.clearProjectSearch = () => {
      search.value = '';
      search.dispatchEvent(new Event('input'));
      search.blur();
    };
    cleanup.push(() => { delete window.clearProjectSearch; });
    listen(search, 'input', () => {
      const query = search.value.trim().toLowerCase();
      if (active !== Boolean(search.value)) {
        active = Boolean(search.value);
        console.log('selrotiux:search:' + Number(active));
      }
      let visible = 0;
      for (const [item, name] of list) {
        item.hidden = !name.includes(query);
        if (!item.hidden) visible++;
      }
      document.getElementById('nothing').hidden = !list.length || visible > 0;
      document.getElementById('results').textContent = visible === 1 ? '1 project' : visible + ' projects';
    });
    if (state.search || search.value) {
      search.value = state.search || '';
      search.dispatchEvent(new Event('input'));
    }
  }
  if (document.querySelector('.filters') && document.querySelector('.library')) {
    const filters = [...document.querySelectorAll('.filters a')];
    let origin;
    const library = document.querySelector('.library');
    listen(library, 'touchstart', event => {
      origin = gestureStart(event);
    }, {passive: true});
    listen(library, 'touchcancel', () => { origin = null; });
    listen(library, 'touchend', event => {
      if (!origin || event.touches.length) return;
      const end = event.changedTouches[0];
      const dx = end.clientX - origin.clientX, dy = end.clientY - origin.clientY;
      origin = null;
      if (Math.abs(dx) < 72 || Math.abs(dy) > 32) return;
      const index = filters.findIndex(el => el.classList.contains('selected'));
      filters[index + (dx < 0 ? 1 : -1)]?.click();
    }, {passive: true});
  }

  const watch = document.getElementById('svc-watch');
  if (watch) {
    window.updateServices = values => {
      for (const [key, text] of Object.entries(values)) {
        const meter = document.getElementById('meter-' + key);
        if (meter) meter.textContent = text;
      }
    };
    let timer;
    function schedule() {
      clearInterval(timer);
      if (!document.hidden) timer = setInterval(() => {
        if (!document.hidden) selrotiRoute(watch.dataset.pulse);
      }, 4000);
    }
    listen(document, 'visibilitychange', schedule);
    cleanup.push(() => {clearInterval(timer); delete window.updateServices;});
    schedule();
  }
  const board = document.getElementById('board');
  if (board) {
    const cadence = document.getElementById('cadence');
    cadence.textContent = cadence.dataset.active;
    const delay = Number(board.dataset.seconds) * 1000;
    let timer;
    function schedule(first) {
      clearTimeout(timer);
      if (document.hidden || (!first && !delay)) return;
      timer = setTimeout(() => {
        if (!document.hidden) selrotiRoute(board.dataset.pulse);
        schedule(false);
      }, first ? 180 : delay);
    }
    window.updateDashboard = data => {
      document.getElementById('stamp').textContent = data.time;
      for (const [key, [value, detail, level]] of Object.entries(data.values)) {
        const tile = document.getElementById('w-' + key);
        if (!tile) continue;
        const number = tile.querySelector('strong');
        const note = tile.querySelector('small');
        number.textContent = value;
        number.toggleAttribute('data-unavailable', value === 'Unavailable' || value === 'Measuring');
        note.textContent = detail;
        const percent = Math.max(0, Math.min(100, level || 0));
        if (key === 'running') {
          const [active, total] = value.split(' of ');
          number.textContent = total + (total === '1' ? ' project' : ' projects');
          note.textContent = active + ' running' + (active !== '0' || detail.includes('unknown') ? ' · ' + detail : '');
        } else if (key === 'battery') {
          tile.querySelector('.charge').setAttribute('width', 1.24 * percent);
          tile.querySelector('.bolt').setAttribute('opacity', detail.toLowerCase() === 'charging' ? 1 : 0);
        } else if (key === 'ram') {
          tile.querySelectorAll('rect').forEach((r,i) => r.setAttribute('fill',
            i < Math.round(percent/5) ? (i < 8 ? '#6939be' : '#915ce6') : '#f7f2ff'));
        } else if (key === 'storage') {
          const used = 146 * (1 - percent/100);
          tile.querySelector('.used').setAttribute('width', used);
          tile.querySelector('.free').setAttribute('x', used + 2);
          tile.querySelector('.free').setAttribute('width', 146-used);
          tile.querySelector('.drive').setAttribute('opacity', used > 29 ? 1 : 0);
          tile.querySelector('.drive').setAttribute('transform', 'translate(' + used/2 + ' 46)');
        } else if (key === 'cpu') {
          const trace = data.trace || [];
          tile.querySelector('polyline').setAttribute('points', trace.map((v,i) =>
            (4+152*i/Math.max(1,trace.length-1)) + ',' + (60-Math.max(0,v)*54/Math.max(1,...trace))).join(' '));
        }
      }
    };
    listen(document, 'visibilitychange', () => schedule(Boolean(delay)));
    cleanup.push(() => {clearTimeout(timer); delete window.updateDashboard;});
    schedule(board.dataset.initial === '1');
  }

  function shade(hex, amount) {
    const target = amount < 0 ? 0 : 255;
    const channels = hex.slice(1).match(/../g).map(pair => {
      const value = parseInt(pair, 16);
      const mixed = Math.round(value + (target - value) * Math.abs(amount) / 100);
      return mixed.toString(16).padStart(2, '0');
    });
    return '#' + channels.join('').toUpperCase();
  }

  function setupEditor() {
    const art = document.querySelector('.art');
    const slider = document.getElementById('light');
    const values = [...document.querySelectorAll('.feature code')];
    const originals = values.map(node => node.textContent);
    const names = ['sky', 'sun', 'middle', 'near', 'front'];
    function preview() {
      const amount = slider.valueAsNumber;
      document.getElementById('level').textContent = (amount > 0 ? '+' : '') + amount + '%';
      values.forEach((node, i) => {
        const color = shade(originals[i], amount);
        node.textContent = color;
        node.previousElementSibling.style.backgroundColor = color;
        art.style.setProperty('--' + names[i], color);
        if (i === 2) art.style.setProperty('--far', color);
      });
    }
    listen(slider, 'input', preview);
    listen(document.getElementById('reset'), 'click', () => {
      slider.value = '0';
      preview();
    });
    document.getElementById('hint').textContent =
      'Your palette is saved. Brightness resets when you leave or switch palettes.';
    document.getElementById('editor').hidden = false;
  }

  const links = [...document.querySelectorAll('[data-palette] a')];
  if (links.length) {
    setupEditor();
    let start;
    const art = document.querySelector('.art');
    listen(art, 'touchstart', e => {
      start = gestureStart(e);
    }, {passive: true});
    listen(art, 'touchcancel', () => { start = null; });
    listen(art, 'touchend', e => {
      if (!start || e.touches.length) return;
      const end = e.changedTouches[0];
      const dx = end.clientX - start.clientX;
      const dy = end.clientY - start.clientY;
      start = null;
      if (Math.abs(dx) < 64 || Math.abs(dy) > 35) return;
      const current = links.findIndex(link => link.hasAttribute('aria-current'));
      links[(current + (dx < 0 ? 1 : -1) + links.length) % links.length].click();
    }, {passive: true});
  }
  restorePosition(state);
  const focused = document.body.dataset.focus;
  if (focused && document.body.matches('.page-ai-mini, .page-ai-builder')) {
    const control = [...document.querySelectorAll('.mini-block a, .pick-tools a')]
      .find(link => link.getAttribute('href').endsWith('/' + focused));
    if (control) {
      (control.closest('.mini-block') || control).scrollIntoView({block: 'nearest'});
      control.scrollIntoView({block: 'nearest'});
      control.focus({preventScroll: true});
    }
  } else if (focused) {
    const row = document.getElementById('row-' + focused);
    row?.scrollIntoView({block: 'nearest'});
    if (!focused.startsWith('pick-')) row?.querySelector('a')?.focus({preventScroll: true});
  }

  // A non-privileged readiness signal, never an instruction.
  if (document.getElementById('js')) console.log('selrotiux:ready');
}
