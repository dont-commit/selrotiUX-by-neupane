// Only current, locally rendered markup is retained. Never restore an action or a page from history.
function restorePosition(state) {
  if (document.querySelector('[role="alert"]')) {
    window.scrollTo(0,0);
    return;
  }
  if (state.strips) {
    document.querySelectorAll('.filters,.folderstrip,.group').forEach((node,i) => {
      if (state.strips[i]) node.scrollLeft = state.strips[i];
    });
  }
  if (state.expanded) {
    for (const node of document.querySelectorAll('details')) {
      const summary = node.querySelector('summary');
      if (summary && state.expanded.includes(summary.textContent)) node.open = true;
    }
  }
  let y = state.y || 0;
  if (state.pin) {
    const row = Array.from(document.querySelectorAll('[data-pin]')).find(n => n.dataset.pin === state.pin);
    if (row && row.offsetHeight) y = window.scrollY + row.getBoundingClientRect().top - state.top;
  }
  window.scrollTo(0, Math.max(0,y));
}

function startSelroti(initial) {
  const main = document.querySelector('main');
  const snapshots = new Map(), styles = new Map(), cleanup = [];
  let active = initial, source = '', timer, lastOffset;
  const feedback = launcherMotion(main,()=>active);
  function report() {
    if (!active.key || typeof window.desktopRoute === 'function') return;
    const offset = active.key + ':' + Math.max(0,Math.round(window.scrollY));
    if (offset !== lastOffset) console.log('selrotiux:offset:' + offset);
    lastOffset = offset;
  }
  function delayedReport() {
    clearTimeout(timer);
    timer = setTimeout(report,120);
  }
  if ('onscrollend' in document) document.addEventListener('scrollend',report,{passive:true});
  else window.addEventListener('scroll',delayedReport,{passive:true});
  window.addEventListener('pagehide',report);
  document.addEventListener('click',report,true);

  function remember() {
    if (!active.key) return;
    report();
    const y = window.scrollY;
    const state = {y, strips: Array.from(main.querySelectorAll('.filters,.folderstrip,.group'), n => n.scrollLeft)};
    const search = main.querySelector('.live-find input');
    if (search) state.search = search.value.slice(0,100);
    const query = main.querySelector('.settings-find input');
    if (query) state.settingsQuery = query.value.slice(0,80);
    const input = main.querySelector('#codepad #source');
    if (input) state.editor = [input.selectionStart,input.selectionEnd,input.scrollLeft,input.scrollTop];
    if (active.page === 'settings' || active.page === 'dashboard') {
      state.expanded = Array.from(main.querySelectorAll('details[open] > summary'),n => n.textContent);
    }
    if (y > 0) {
      for (const row of main.querySelectorAll('[data-pin]')) {
        const rect = row.getBoundingClientRect();
        if (rect.bottom > 0 && rect.top < innerHeight && rect.height) {
          state.pin = row.dataset.pin;
          state.top = rect.top;
          break;
        }
      }
    }
    snapshots.delete(active.key);
    snapshots.set(active.key,state);
    if (snapshots.size>48) snapshots.delete(snapshots.keys().next().value);
  }

  // Keep matching nodes and touch targets. Reconcile attributes too, including the new URL on every link.
  function update(node,fresh) {
    if (node.isEqualNode(fresh)) return;
    if (node.nodeName !== fresh.nodeName || node.namespaceURI !== fresh.namespaceURI ||
        (node.id || fresh.id) && node.id !== fresh.id) {
      node.replaceWith(fresh);
      return;
    }
    if (node.nodeType !== 1) {
      node.nodeValue = fresh.nodeValue;
      return;
    }
    for (const attr of Array.from(node.attributes)) {
      if (!fresh.hasAttribute(attr.name)) node.removeAttribute(attr.name);
    }
    for (const attr of fresh.attributes) {
      if (node.getAttribute(attr.name) !== attr.value) node.setAttribute(attr.name,attr.value);
    }
    let a = node.firstChild, b = fresh.firstChild;
    while (a && b) {
      const nextA = a.nextSibling, nextB = b.nextSibling;
      update(a,b);
      a = nextA;
      b = nextB;
    }
    while (a) { const next = a.nextSibling; a.remove(); a = next; }
    while (b) { const next = b.nextSibling; node.appendChild(b); b = next; }
  }

  function mounted() {
    mountSheets(cleanup,active);
    if (active.focus === 'top') snapshots.delete(active.key);
    const state = snapshots.get(active.key) || {y:active.y};
    if (active.page === 'studio') {
      restorePosition(state);
      mountEditor(cleanup,state);
    } else if (active.page !== 'busy') mountGestures(cleanup,state,active.token);
    console.log('selrotiux:mounted:' + active.token);
  }
  window.selrotiPaint = frame => {
    if (frame.from !== active.token) return;
    const reveal = feedback.before(frame);
    const same = frame.key && frame.key === active.key;
    let html = frame.body;
    if (Array.isArray(html)) {
      const [left,right,middle] = html;
      const old = source.split(active.prefix).join(frame.prefix);
      html = old.slice(0,left) + middle + old.slice(old.length-right);
    }
    const fresh = document.createElement('main');
    fresh.innerHTML = html;
    remember();
    clearTimeout(timer);
    while (cleanup.length) cleanup.pop()();
    sheetBackground(main,fresh,active.page,frame.page);
    const busy = frame.page === 'busy';
    main.classList.remove('expanded','finished');
    const base = document.getElementById('base-style');
    if (base.disabled !== busy) base.disabled = busy;
    if (frame.styleKey) {
      if (frame.css !== undefined) styles.set(frame.styleKey,frame.css);
      else frame.css = styles.get(frame.styleKey);
    }
    if (frame.css !== undefined) document.getElementById('screen-style').textContent = frame.css;
    document.title = frame.title + ' · selrotiUX';
    if (active.theme !== frame.theme) document.documentElement.className = frame.theme;
    if (document.body.className !== 'page-' + frame.page) document.body.className = 'page-' + frame.page;
    document.body.dataset.focus = frame.focus;
    if (busy) fresh.setAttribute('role','status');
    if (same && frame.page !== 'studio') update(main,fresh);
    else {
      if (busy) main.setAttribute('role','status');
      else main.removeAttribute('role');
      main.replaceChildren(...fresh.childNodes);
    }
    active = frame;
    source = html;
    delete frame.body;
    delete frame.css;
    mounted();
    reveal();
  };
  mounted();
  return () => {
    clearTimeout(timer);
    snapshots.clear();
    styles.clear();
    source = "";
    initial = active = {};
    document.removeEventListener("scrollend",report);
    window.removeEventListener("scroll",delayedReport);
    window.removeEventListener("pagehide",report);
    document.removeEventListener("click",report,true);
    delete window.selrotiPaint;
    while (cleanup.length) cleanup.pop()();
  };
}
