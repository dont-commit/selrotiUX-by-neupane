// Reserve Android's system edges. A horizontal gesture never crosses a page boundary
// while editing text, dragging a slider, or scrolling a project's filter strip.
function gestureStart(event) {
  const t = event.touches[0];
  return event.touches.length === 1 && t.clientX > 24 && t.clientX < innerWidth - 24 ? t : null;
}

function mountNavigation(listen,cleanup,token) {
  const bar = document.querySelector('.app-bar');
  const dock = document.querySelector('.dock');
  const more = document.querySelector('.pick-more');
  const drawer = document.querySelector('.drawer');
  const refresh = document.querySelector('a[href$="/refresh"], a[href$="/reload-files"]');
  let panel, anchor, hold;

  if (bar) {
    let compacted = bar.classList.contains('compact');
    const compact = () => {
      const next = window.scrollY > 16;
      if (next !== compacted) bar.classList.toggle('compact', compacted = next);
    };
    listen(window,'scroll',compact,{passive:true});
    compact();
  }
  const background = dock ? [...document.querySelector('main').children].filter(n => !n.contains(dock)) : [];
  function setModal(disabled) {
    for (const node of background) node.inert = disabled;
    dock.inert = disabled;
  }
  if (dock || more) {
    const report = () => console.log('selrotiux:overlay:' + Number(!!panel || !!more?.open) + ':' + token);
    if (more) listen(more,'toggle',report);
    window.dismissOverlay = () => {
      if (panel) {
        panel.hidden = true;
        anchor.setAttribute('aria-expanded','false');
        document.body.classList.remove('quick-open');
        setModal(false);
        panel = null;
        anchor.focus({preventScroll:true});
      }
      if (more) more.open = false;
      report();
    };
    cleanup.push(() => {
      if (panel) setModal(false);
      clearTimeout(hold);
      delete window.dismissOverlay;
    });
    listen(document,'keydown',e => {
      if (e.key === 'Escape' && (panel || more?.open)) {
        e.preventDefault();
        window.dismissOverlay();
      }
    });
    listen(document,'click',e => {
      if (panel && !panel.contains(e.target) || more?.open && !e.target.closest('.pick-sheet,summary')) {
        e.stopPropagation();
        e.preventDefault();
        window.dismissOverlay();
      }
    },true);
  }
  if (dock) {
    const tabs = [...dock.children];
    const menus = document.querySelectorAll('.dock-space .quick');
    let start;
    function open(tab) {
      clearTimeout(hold);
      if (!tab || panel) return;
      anchor = tab;
      panel = menus[tabs.indexOf(tab)];
      panel.hidden = false;
      panel.scrollTop = 0;
      document.body.classList.add('quick-open');
      setModal(true);
      anchor.setAttribute('aria-expanded','true');
      panel.querySelector('a').focus({preventScroll:true});
      console.log('selrotiux:overlay:1:' + token);
    }
    for (const menu of menus) {
      addGrip(menu,listen,() => window.dismissOverlay());
    }
    tabs.forEach(tab => tab.setAttribute('aria-expanded','false'));
    listen(dock,'contextmenu',e => {
      e.preventDefault();
      open(e.target.closest('a'));
    });
    listen(dock,'keydown',e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        open(e.target.closest('a'));
      }
    });
    listen(dock,'touchstart',e => {
      clearTimeout(hold);
      start = gestureStart(e);
      const tab = e.target.closest('a');
      if (tab && start && !panel) hold = setTimeout(() => open(tab),420);
    },{passive:true});
    listen(dock,'touchmove',e => {
      if (e.touches.length !== 1) start = null;
      if (!start || Math.hypot(e.touches[0].clientX-start.clientX,e.touches[0].clientY-start.clientY)>10)
        clearTimeout(hold);
    },{passive:true});
    listen(dock,'touchcancel',() => {clearTimeout(hold); start = null;});
    listen(dock,'touchend',e => {
      clearTimeout(hold);
      if (panel) { e.preventDefault(); return; }
      if (!start || e.touches.length) return;
      const dx = e.changedTouches[0].clientX-start.clientX;
      const dy = e.changedTouches[0].clientY-start.clientY;
      start = null;
      if (Math.abs(dx)<55 || Math.abs(dx)<2*Math.abs(dy)) return;
      e.preventDefault();
      const index = tabs.findIndex(tab => tab.hasAttribute('aria-current'));
      tabs[index + (dx<0 ? 1 : -1)]?.click();
    },{passive:false});
  }

  // Only bind pull-to-refresh to two read-only operations with a visible alternative.
  const pull = !more && refresh && document.body.matches('.page-files,.page-dashboard');
  if (!pull && !drawer) return;
  let origin, distance = 0;
  const hint = document.createElement('div');
  if (pull) {
    hint.className = 'pull-hint';
    hint.hidden = true;
    hint.setAttribute('role','status');
    document.body.append(hint);
    cleanup.push(() => hint.remove());
  }
  function cancel() {
    origin = null;
    distance = 0;
    if (!hint.hidden) hint.hidden = true;
    if (pull) document.removeEventListener('touchmove',move);
  }
  cleanup.push(cancel);
  listen(document,'touchstart',e => {
    cancel();
    if (panel || e.target.closest('.dock-space,.app-bar,input,textarea,pre,.group,.filters,.folderstrip')) return;
    if (drawer || window.scrollY <= 0) origin = gestureStart(e);
    if (pull && origin) document.addEventListener('touchmove',move,{passive:false});
  },{passive:true});
  function move(e) {
    if (!origin) return;
    if (e.touches.length !== 1) return cancel();
    const dx = e.touches[0].clientX-origin.clientX;
    const dy = e.touches[0].clientY-origin.clientY;
    if (dy < 0 || Math.abs(dx)>Math.max(12,dy*.6) || window.scrollY>0) return cancel();
    if (e.cancelable) e.preventDefault();
    distance = dy;
    if (hint.hidden !== (dy<12)) hint.hidden = dy<12;
    const label = dy>=88 ? 'Release to refresh' : 'Pull to refresh';
    hint.classList.toggle('armed',dy>=88);
    if (hint.textContent!==label) hint.textContent = label;
  }
  listen(document,'touchcancel',cancel);
  listen(document,'touchend',e => {
    if (!origin || e.touches.length) return;
    const dx = e.changedTouches[0].clientX-origin.clientX;
    const dy = e.changedTouches[0].clientY-origin.clientY;
    if (drawer && dx < -72 && Math.abs(dy)<Math.abs(dx)*.5) {
      e.preventDefault();
      document.querySelector('.scrim').click();
    } else if (pull && distance>=88 && dy>=88) {
      e.preventDefault();
      refresh.click();
    }
    cancel();
  },{passive:false});
}
