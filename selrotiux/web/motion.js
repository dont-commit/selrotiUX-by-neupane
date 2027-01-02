// One feedback controller per persistent launcher. Avoid moving fixed bars or the focused editor.
function launcherMotion(main,current) {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const enabled = () => !reduced.matches && document.documentElement.classList.contains('automatic')
                         && !document.hidden && !!Element.prototype.animate;
  const tabs = ['dashboard','home','files','settings'];
  const effects = new Set();
  function animate(el,frames,duration) {
    if (!el || !enabled()) return;
    const effect = el.animate(frames,{duration,easing:'cubic-bezier(.18,.82,.22,1)'});
    effects.add(effect);
    effect.onfinish = effect.oncancel = () => effects.delete(effect);
  }
  function stop(){
    for (const animation of effects) animation.cancel();
    effects.clear();
  }
  reduced.addEventListener?.('change',stop);
  let hit, anchor, release, waiting, wasInert;
  function clear(){
    clearTimeout(release);
    hit?.classList.remove('pressed');
    hit = anchor = null;
  }
  document.addEventListener('pointerdown',e=>{
    clear();
    if (!e.isPrimary || e.button!==0 || waiting || e.target.closest('input,textarea,pre,[contenteditable]')) return;
    const target = e.target.closest('a,summary,button:not(:disabled)');
    if (!target || target.matches('.scrim')) return;
    hit = target.matches('.module') ? target.parentElement : target;
    anchor = [e.clientX,e.clientY];
    hit.classList.add('pressed');
  },{passive:true,capture:true});
  document.addEventListener('pointermove',e=>{
    if (anchor && Math.hypot(e.clientX-anchor[0],e.clientY-anchor[1])>9) clear();
  },{passive:true,capture:true});
  document.addEventListener('pointerup',()=>{if(hit) release=setTimeout(clear,70);},true);
  document.addEventListener('pointercancel',clear,true);
  document.addEventListener('visibilitychange',()=>{clear();stop();});
  window.selrotiDone = () => {
    if (!waiting) return;
    waiting.remove();
    waiting = null;
    main.inert = wasInert;
    main.removeAttribute('aria-busy');
  };
  window.selrotiWait = (token,title,step) => {
    if (token!==current().token || waiting) return;
    clear();
    wasInert = main.inert;
    main.inert = true;
    main.setAttribute('aria-busy','true');
    waiting = document.createElement('aside');
    waiting.className = 'task-hint';
    waiting.setAttribute('role','status');
    const titleEl = document.createElement('strong'), detail = document.createElement('small');
    titleEl.textContent = title;
    detail.textContent = step;
    waiting.append(titleEl,detail);
    document.body.append(waiting);
    animate(waiting,[{opacity:.4,transform:'translateY(5px)'},{opacity:1,transform:'none'}],125);
  };
  return {before(next){
    window.selrotiDone();
    clear();
    stop();
    const from = current().page, to = next.page;
    const oldTab = tabs.indexOf(from), tab = tabs.indexOf(to);
    const same = from===to;
    const overlay = main.querySelector(':scope > .panel');
    const oldChoice = same && enabled() ? main.querySelector('.filters .selected') : null;
    const x = oldChoice?.getBoundingClientRect().left;
    return () => {
      if (!enabled() || overlay || main.querySelector(':scope > .panel') ||
          ['studio','console','drawer'].includes(to) || from==='drawer') return;
      if (same) {
        if (oldChoice) {
          const selected = main.querySelector('.filters .selected');
          if (selected && x!==selected.getBoundingClientRect().left)
            animate(main.querySelector('.library'),[{opacity:.58},{opacity:1}],125);
        }
        return;
      }
      const switchTab = oldTab>=0 && tab>=0;
      if (switchTab) animate(main.querySelector('.destination[aria-current] span'),
        [{transform:'scaleX(.77)'},{transform:'scaleX(1)'}],185);
      // Only use small compositor transforms on visible content. Lists can have hundreds of rows.
      const offset = switchTab ? 'translateX('+Math.sign(tab-oldTab)*12+'px)' :
                     'translateY('+(tab>=0?'-5':'8')+'px)';
      const visible=[];
      for (const el of main.children) {
        if (el.matches('header,.dock-space,.dock,.quick,.ai-compose,.pick-dock,[hidden],.pull-hint,.scrim')) continue;
        const rect = el.getBoundingClientRect();
        if (rect.top>innerHeight || visible.length>=8) break;
        if (rect.bottom<=0 || rect.height>innerHeight*2 || !rect.height) continue;
        visible.push(el);
      }
      for (const el of visible)
        animate(el,[{opacity:.72,transform:offset},{opacity:1,transform:'none'}],switchTab?165:145);
    };
  }};
}
