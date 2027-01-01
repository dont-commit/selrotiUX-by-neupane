function mountEditor(cleanup, state) {
  const el = id => document.getElementById(id);
  const input = el("source");
  if (!input) return;
  const pad = el("codepad"), paint = el("paint"), lines = el("numbers");
  const start = input.value, writable = !!el("review");
  const dirty = () => pad.dataset.changed === "1" || input.value !== start;
  const escape = s => s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  let pending = false, chunks = [], index = 0, timeout;
  cleanup.push(() => {
    clearTimeout(timeout);
    document.removeEventListener("selectionchange",position);
    delete window.closeEditor;
    delete window.nextDraft;
    delete window.draftError;
  });
  function align() {
    paint.scrollTop = lines.scrollTop = input.scrollTop;
    paint.scrollLeft = input.scrollLeft;
  }
  function position(){
    const at = input.selectionStart, before = input.value.slice(0,at);
    el("position").textContent = (dirty() ? "Unsaved · " : writable ? "" : "Read only · ") +
      "Ln " + before.split("\n").length + "   Col " + (at-before.lastIndexOf("\n"));
  }
  function draw() {
    const src = input.value;
    lines.textContent = src.split("\n").map((_,i)=>i+1).join("\n");
    const token = /(#[^\n]*|\/\/[^\n]*)|("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|(\b(?:def|class|return|import|from|as|if|elif|else|for|while|with|try|except|raise|in|and|or|not|async|await|function|let|const|var|true|false|null|True|False|None|print|new|export|switch|case|break|yield)\b)|(\b\d+(?:\.\d+)?\b)/g;
    let html = "", offset = 0;
    for (const m of src.matchAll(token)) {
      html += escape(src.slice(offset,m.index))+'<span class="t'+(m[1]?1:m[2]?2:m[3]?3:4)+'">'+escape(m[0])+'</span>';
      offset = m.index + m[0].length;
    }
    paint.innerHTML = html + escape(src.slice(offset)) + "\n";
    position(); align();
  }
  const back = document.querySelector("header a");
  let destination = back.href;
  window.closeEditor = (url=back.href) => {
    if (pending) return;
    if (!el("leave").hidden) {
      el("leave").hidden = true;
      return;
    }
    if (url === back.href && !el("lookup").hidden) {
      el("lookup").hidden = true;
      return;
    }
    destination=url;
    if (dirty()) el("leave").hidden = false;
    else location.href = url;
  };
  document.querySelectorAll("a").forEach(link=>{
    link.onclick = e => {e.preventDefault(); window.closeEditor(link.href);};
  });
  el("stay").onclick = () => el("leave").hidden = true;
  el("discard").onclick = () => location.href = destination;
  el("jump").onclick = () => {
    const lines = input.value.split("\n");
    const n = Math.min(lines.length,Math.max(1,parseInt(el("line").value,10)||1));
    const at = lines.slice(0,n-1).reduce((sum,line)=>sum+line.length+1,0);
    input.focus(); input.setSelectionRange(at,at+lines[n-1].length);
    input.scrollTop = Math.max(0,(n-3)*22); input.scrollLeft=0;
  };
  el("find").onclick = () => {
    el("lookup").hidden = !el("lookup").hidden;
    if(!el("lookup").hidden) el("term").focus();
  };
  el("next").onclick = () => {
    const q = el("term").value;
    if (!q) return;
    let at = input.value.indexOf(q,input.selectionEnd);
    if (at < 0) at = input.value.indexOf(q);
    if (at < 0) { el("position").textContent = "No matches"; return; }
    input.focus(); input.setSelectionRange(at,at+q.length);
    input.scrollTop = (input.value.slice(0,at).split("\n").length-2)*22;
    input.scrollLeft = Math.max(0,(at-input.value.lastIndexOf("\n",at)-6)*8);
  };
  input.addEventListener("scroll",align);
  input.addEventListener("input",draw);
  document.addEventListener("selectionchange",position);
  if (writable) {
    function edit(cmd,value) {
      input.focus();
      document.execCommand(cmd,false,value);
      draw();
    }
    el("undo").onclick = () => edit("undo");
    el("redo").onclick = () => edit("redo");
    el("indent").onclick = () => edit("insertText","    ");
    el("replace").onclick = () => {
      if (el("term").value && input.value.slice(input.selectionStart,input.selectionEnd) === el("term").value)
        edit("insertText",el("sub").value);
      else el("next").click();
    };
    input.addEventListener("beforeinput",e=>{
      if (e.inputType !== "insertLineBreak" || !e.cancelable) return;
      const line = input.value.slice(0,input.selectionStart).split("\n").pop();
      const indent = line.match(/^[ \t]*/)[0] + (/[:{]\s*$/.test(line)?"    ":"");
      if(indent){ e.preventDefault(); edit("insertText","\n"+indent); }
    });
    window.draftError = () => {
      pending=false; input.readOnly=false;
      el("position").textContent="Could not transfer draft. Check size and retry.";
    };
    window.nextDraft = () => {
      if(!pending || index>=chunks.length)return;
      const i = index++;
      location.href = pad.dataset.prefix+"draft-"+i+"-"+Number(index===chunks.length)+"-"+chunks[i];
    };
    el("review").onclick = () => {
      if(pending)return;
      const bytes = new TextEncoder().encode(input.value);
      if(bytes.length>131072) {el("position").textContent="Limit is 128 KiB";return;}
      let raw="";
      for(const byte of bytes)raw+=String.fromCharCode(byte);
      chunks=btoa(raw).replace(/\+/g,"-").replace(/\//g,"_").match(/.{1,4096}/g)||[""];
      pending=true;index=0;input.readOnly=true;
      window.nextDraft();
      timeout = setTimeout(()=>{if(pending)window.draftError();},15000);
    };
    input.readOnly=false;
  }
  draw();
  pad.classList.add("ready");
  if (state.editor) {
    const [a,b,x,y] = state.editor;
    input.setSelectionRange(a,b);
    input.scrollLeft=x;
    input.scrollTop=y;
    position();
    align();
  }
  console.log("selrotiux:editing");
}
