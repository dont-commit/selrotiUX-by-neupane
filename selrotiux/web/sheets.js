// Only launcher documents load this file. Keep copy/paste in real inputs and logs.
for (const type of ['dragstart','contextmenu']) {
  document.addEventListener(type,event => {
    if (event.target.closest('a,button,summary,[data-select]')) event.preventDefault();
  },true);
}

function addGrip(panel,listen,close) {
  let grip = panel.querySelector('.grip');
  if (!grip) {
    grip = document.createElement('div');
    grip.className = 'grip';
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Close';
    button.onclick = close;
    grip.append(button);
    panel.prepend(grip);
  }
  let start;
  listen(grip,'touchstart',e => {start = gestureStart(e);},{passive:true});
  listen(grip,'touchcancel',() => {start = null;});
  listen(grip,'touchend',e => {
    if (!start || e.touches.length) return;
    const t = e.changedTouches[0];
    if (t.clientY-start.clientY>56 && Math.abs(t.clientX-start.clientX)<48) {
      e.preventDefault();
      close();
    }
    start = null;
  },{passive:false});
}

// On a short decision, keep the previous browsing view as an inert backdrop.
// Its links are revoked and isolated from queries, events and the next screen.
function sheetBackground(main,fresh,previous,page) {
  const old = document.getElementById('underlay');
  if (!fresh.querySelector('.panel')) { old?.remove(); return; }
  if (old && main.querySelector('.panel') && (previous===page || previous==='project-actions' && page==='delete-project')) return;
  old?.remove();
  if (main.querySelector('.panel') || !['home','dashboard','settings','files','ai-setup','ai-settings',
      'ai-tasks','manage','ai-builder','drawer','folders','ai'].includes(previous)) return;
  const holder = document.createElement('div');
  holder.id = 'underlay';
  holder.inert = true;
  holder.setAttribute('aria-hidden','true');
  const root = holder.attachShadow({mode:'closed'});
  const frame = document.createElement('body');
  frame.className = document.body.className;
  const view = document.createElement('main');
  const y = scrollY;
  const style = document.createElement('style');
  style.textContent = ['base-style','screen-style'].map(id => document.getElementById(id).textContent).join('\n')
    + '\nmain{padding-top:0!important} *{animation:none!important;transition:none!important}';
  for (const a of main.querySelectorAll('a')) a.removeAttribute('href');
  view.append(...main.childNodes);
  frame.append(view);
  root.append(style,frame);
  document.body.prepend(holder);
  holder.scrollTop = y;
}

function mountSheets(cleanup,active) {
  function listen(node,type,handler,options) {
    node.addEventListener(type,handler,options);
    cleanup.push(() => node.removeEventListener(type,handler,options));
  }
  const panel = document.querySelector('main>.panel');
  if (panel) {
    const close = () => panel.querySelector('.grip a').click();
    addGrip(panel,listen,close);
    listen(document,'click',e => {
      if (e.target===panel.parentElement && !document.querySelector('dialog[open]')) close();
    });
    listen(document,'keydown',e => {if (e.key==='Escape' && !document.querySelector('dialog[open]')) close();});
    panel.querySelector('.grip a').focus({preventScroll:true});
  }
  const more = document.querySelector('.pick-more');
  if (more) addGrip(more.querySelector('.pick-sheet'),listen,() => {more.open = false;});
  if (!window.HTMLDialogElement || !HTMLDialogElement.prototype.showModal) return;
  const node = (tag,text) => {
    const n = document.createElement(tag);
    if (text!==undefined) n.textContent = text;
    return n;
  };
  let dialog,send;
  function fit() {
    if (!dialog || !window.visualViewport) return;
    const v = window.visualViewport;
    dialog.style.bottom = Math.max(0,innerHeight-v.offsetTop-v.height)+'px';
    dialog.style.setProperty('--available',Math.max(120,Math.floor(v.height)-6)+'px');
  }
  if (window.visualViewport) {
    listen(window.visualViewport,'resize',fit);
    listen(window.visualViewport,'scroll',fit);
  }
  function dismiss() {
    if (!dialog) return;
    dialog.close();
    dialog.remove();
    dialog = null;
  }
  cleanup.push(() => {
    dismiss();
    delete window.inputSheet;
    delete window.sheetAck;
    delete window.cancelSheet;
  });
  window.cancelSheet = () => { if (dialog) dialog.querySelector('.grip button').click(); };
  window.sheetAck = () => send?.();
  window.inputSheet = (token,route,title,fields,values,targets) => {
    if (active.token!==token || dialog) return;
    dialog = node('dialog');
    dialog.className = 'input-sheet';
    dialog.setAttribute('aria-label',title);
    const form = node('form');
    form.autocomplete = 'off';
    const content = node('div');
    content.className = 'panel-content';
    content.append(node('h1',title));
    const controls = {};
    let sent = false;
    const cancel = () => {
      if (sent) return;
      sent = true;
      dismiss();
      location.href = route+'cancel';
    };
    addGrip(form,listen,cancel);
    if (targets.length) {
      const group = node('fieldset');
      group.append(node('legend','Install in'));
      for (const target of ['',...targets]) {
        const label = node('label'),radio = node('input');
        radio.type='radio'; radio.name='target'; radio.value=target; radio.checked=!target;
        label.append(radio,target || 'Termux');
        group.append(label);
      }
      content.append(group);
    }
    for (const [key,label] of fields) {
      const row = node('label',label);
      const input = node(key==='content'?'textarea':'input');
      input.value = values[key] || '';
      input.spellcheck = false;
      input.setAttribute('autocapitalize','none');
      input.setAttribute('autocorrect','off');
      input.inputMode = key==='port'?'numeric':['url','server','repo'].includes(key)?'url':'text';
      input.enterKeyHint = key==='query'?'search':key==='content'?'enter':key===fields[fields.length-1][0]?'done':'next';
      if (key!=='content' && key!==fields[fields.length-1][0]) {
        input.onkeydown = event => {
          if (event.key!=='Enter' || event.isComposing) return;
          event.preventDefault();
          const order = Object.values(controls);
          order[order.indexOf(input)+1]?.focus();
        };
      }
      input.maxLength = key==='content'?65536:2048;
      row.append(input);
      content.append(row);
      controls[key] = input;
    }
    const actions = node('div'),back = node('button','Cancel');
    actions.className = 'sheet-actions';
    back.type = 'button'; back.onclick = cancel;
    const submit = node('button',controls.query?'Search':controls.args?'Review':'Continue');
    actions.append(back,submit);
    form.append(content,actions);
    dialog.append(form);
    document.body.append(dialog);
    dialog.oncancel = e => {e.preventDefault();cancel();};
    dialog.onclick = e => {if(e.target===dialog) cancel();};
    form.onsubmit = e => {
      e.preventDefault();
      if (sent) return;
      sent = true;
      submit.disabled = true;
      const result = {};
      for (const [key,input] of Object.entries(controls)) result[key]=input.value;
      if (targets.length) result.distro = form.querySelector('input[type=radio]:checked').value;
      const bytes = new TextEncoder().encode(JSON.stringify(result));
      let data = '';
      for (let i=0;i<bytes.length;i+=8192) data+=String.fromCharCode(...bytes.subarray(i,i+8192));
      const payload = btoa(data).replaceAll('+','-').replaceAll('/','_');
      let offset = 0;
      send = () => {
        const chunk = payload.slice(offset,offset+1400);
        const last = offset+chunk.length===payload.length;
        location.href = route+offset+'-'+Number(last)+'-'+chunk;
        offset += chunk.length;
        if (last) {send = null; dismiss();}
      };
      send();
    };
    dialog.showModal();
    fit();
    if (fields.length===1 && !targets.length) controls[fields[0][0]].focus();
  };
  console.log('selrotiux:sheets:'+active.token);
}
