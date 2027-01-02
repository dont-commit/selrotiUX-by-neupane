// Loaded only after ten seconds. This document may be a standalone busy page.
function mountActivity(pause,css) {
  const prefix = pause.getAttribute('href').slice(0,-'pause-job'.length);
  console.log('selrotiux:activity:'+prefix);
  if (pause.updateActivity) return;
  const main = pause.parentNode, top = main.getBoundingClientRect().top;
  document.getElementById('work-basic')?.remove();
  const style = document.createElement('style');
  style.textContent = css;
  const pane = document.createElement('section');
  pane.id = 'activity';
  pane.innerHTML = `
    <h2>This is what’s happening</h2>
    <div class="monitor">
      <header><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M4 5l7 7-7 7m9-1h7" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
        <b id="channel">Terminal</b><span class="led"></span><span id="feed-state">Live</span></header>
      <div id="output" tabindex="0" role="log" aria-live="off" aria-label="Recent activity"></div>
      <footer><span id="quiet"></span><button id="latest" hidden>Latest ↓</button></footer>
    </div>
    <button id="summon"><svg width="21" height="21" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M3 5Q3 3 5 3H19Q21 3 21 5V15Q21 17 19 17H11L6 21V17H5Q3 17 3 15Z M8 9v.5M16 9v.5M10 12q2 2 4 0" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>Summon AI</button>
    <dialog aria-labelledby="ask-title">
      <header><h2 id="ask-title">Summon AI</h2><button id="leave">Close</button></header>
      <div id="review">
        <p id="provider"></p>
        <div class="row"><b>Terminal snippet</b><button id="refresh">Update snippet</button></div>
        <pre></pre>
        <button id="connect">Add session key</button>
        <details id="more-context"><summary>Add context or paste an error</summary>
          <textarea id="context" aria-label="Additional context" rows="3" maxlength="1000" autocomplete="off"
            placeholder="What were you trying to do? What changed?"></textarea>
          <small>Leave out passwords, keys and private details. This note is included until you clear it.</small>
          <button id="clear-context">Clear note</button>
        </details>
        <p id="prompt"></p><div id="response" role="status"></div>
      </div>
      <div id="composer"><input type="text" maxlength="240" placeholder="Is this stuck?" aria-label="Ask about this snippet" enterkeyhint="send" autocomplete="off">
      <button id="send">Ask</button></div>
    </dialog>`;
  main.append(style,pane);
  main.classList.add('expanded');
  const get = s => pane.querySelector(s), log = get('#output'), latest = get('#latest');
  const dialog = get('dialog'), input = get('input'), send = get('#send'), review = get('#review');
  const note = get('#context'), more = get('#more-context');
  function labelNote(){
    more.querySelector('summary').textContent = note.value.trim() ? 'Context attached · '+note.value.length+'/1000' : 'Add context or paste an error';
  }
  note.oninput = labelNote;
  get('#clear-context').onclick = () => {note.value=''; labelNote(); more.open=false;};
  const route = action => {
    if (typeof pause.sendHelp === "function") pause.sendHelp(action);
    else location.href = prefix+'work-'+action;
  };
  let first = true, previous = [], nonce = '', waiting = false;
  function follow(){log.scrollTop = log.scrollHeight; latest.hidden = true;}
  latest.onclick = follow;
  log.onscroll = () => {latest.hidden = log.scrollHeight-log.clientHeight-log.scrollTop < 12;};
  get('#summon').onclick = () => route('open');
  get('#leave').onclick = () => route('close');
  get('#refresh').onclick = () => route('refresh');
  get('#connect').onclick = () => route('connect');
  dialog.oncancel = e => {e.preventDefault();route('close');};
  dialog.onclick = e => {if(e.target===dialog) route('close');};
  function ask(){
    if (!nonce || waiting || send.disabled) return;
    const text = input.value.trim() || input.placeholder;
    const payload = btoa(String.fromCharCode(...new TextEncoder().encode(text+'\0'+note.value.trim()))).replaceAll('+','-').replaceAll('/','_');
    note.blur();
    send.disabled = true;
    input.blur();
    route(nonce+'-'+payload);
  }
  input.onkeydown = e => {if (e.key==='Enter' && !e.isComposing) {e.preventDefault(); ask();}};
  send.onclick = ask;
  function showHelp(h,done){
    if (!h) {if(dialog.open) dialog.close(); return;}
    get('#leave').textContent = done ? 'View result' : 'Close';
    if (dialog.open && nonce===h.nonce && waiting===h.waiting && (waiting || get('#response').textContent===(h.error||h.answer||''))) return;
    nonce = h.nonce;
    waiting = h.waiting;
    get('#provider').textContent = 'Ask sends the snippet, your note and question to '+h.provider+'. This chat can’t run commands.';
    get('pre').textContent = h.snippet;
    get('#connect').hidden = h.ready;
    get('#composer').hidden = !h.ready;
    get('#refresh').disabled = waiting;
    note.disabled = get('#clear-context').disabled = waiting;
    if(waiting) more.open = false;
    send.disabled = input.disabled = waiting || !h.ready;
    get('#prompt').textContent = h.question;
    get('#response').textContent = waiting ? 'Waiting for '+h.provider+'…' : h.error||h.answer;
    if (!dialog.open) dialog.showModal();
    if (h.question && !h.error) input.value = '';
    if (h.question || h.error) review.scrollTop = Math.max(0,get('#prompt').offsetTop-review.offsetTop-8);
    else review.scrollTop = 0;
  }
  pause.updateActivity = ([t,h]) => {
    get('#channel').textContent = t.stream ? 'Terminal' : 'Task log';
    get('#feed-state').textContent = t.done?'Finished':'Live';
    get('#quiet').textContent = t.done?'Task finished':t.idle<2?'Just updated':t.idle+'s since last update';
    if (t.done) main.classList.add('finished');
    if (previous.length!==t.lines.length || previous.some((line,i)=>line!==t.lines[i])) {
      const stick = latest.hidden;
      let drop = previous.findIndex((s,i)=>s===t.lines[0] && previous.slice(i).every((v,k)=>v===t.lines[k]));
      if (drop<0) drop = previous.length;
      for (let i=0;i<drop;i++) log.firstChild.remove();
      for (const line of t.lines.slice(previous.length-drop)) {
        const row = document.createElement('div'), time = document.createElement('span');
        const at = line.indexOf('  ');
        time.textContent = line.slice(0,at);
        const detail = line.slice(at+2).replace(/^Plan · Conf /,'Would configure ').replace(/^Plan · Inst /,'Would install ');
        row.append(time,document.createTextNode(detail));
        log.append(row);
      }
      previous = t.lines;
      if (stick) follow();
    }
    if (first && document.documentElement.classList.contains('automatic') &&
        !matchMedia('(prefers-reduced-motion: reduce)').matches && main.animate) {
      const dy = top-main.getBoundingClientRect().top;
      const ease = 'cubic-bezier(.2,0,0,1)';
      main.animate([{transform:'translateY('+dy+'px)'},{transform:'none'}],{duration:340,easing:ease});
      pane.animate([{opacity:0,transform:'translateY(26px)'},{opacity:1,transform:'none'}],
                   {duration:260,delay:100,easing:ease,fill:'backwards'});
    }
    first = false;
    showHelp(h,t.done);
  };
}
