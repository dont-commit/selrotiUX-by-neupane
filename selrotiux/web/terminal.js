function mountTerminal() {
  const screen = document.getElementById("screen"), live = document.getElementById("live");
  const terminal = new Terminal({
    fontSize:14, fontFamily:"monospace", lineHeight:1.12, scrollback:1800, cursorBlink:true, disableStdin:true,
    linkHandler:{activate:()=>{},allowNonHttpProtocols:false},
    theme:{background:"#201e2c",foreground:"#fff5df",cursor:"#ffd977",selectionBackground:"#645286",
      green:"#90e5af",red:"#ffa389",yellow:"#ffda70",blue:"#90caff",magenta:"#d3b8ff",cyan:"#89dedb"}
  });
  for(const code of [8,52]) terminal.parser.registerOscHandler(code,()=>true);
  const queue = [];
  let waiting=false, ended=false, ctrl=false, alt=false;
  function pump(){
    if (!waiting && queue.length) {
      waiting=true;
      const url=screen.dataset.channel+queue.shift();
      if (typeof window.desktopRoute === "function") window.desktopRoute(url);
      else location.href=url;
    }
  }
  window.ptyAck = failed => {
    waiting=false;
    if(failed){queue.length=0;live.textContent="Input paused";}
    pump();
  };
  window.ptyOutput = (encoded,closed) => {
    if(encoded)terminal.write(Uint8Array.from(atob(encoded),c=>c.charCodeAt(0)));
    if(closed){
      ended=true;live.textContent="Ended";input.disabled=true;input.value="";
      document.body.classList.add("ended");
    }
  };
  function send(text){
    if(ended)return;
    if(ctrl && /^[a-z@\[\\\]^_]$/i.test(text))text=String.fromCharCode(text.toUpperCase().charCodeAt(0)&31);
    if(alt)text="\x1b"+text;
    ctrl=alt=false;
    document.querySelectorAll(".latched").forEach(key=>key.classList.remove("latched"));
    const bytes=new TextEncoder().encode(text);
    if(bytes.length>32768 || queue.length>128){live.textContent="Input too long";return;}
    for(let i=0;i<bytes.length;i+=2048){
      const data=btoa(String.fromCharCode(...bytes.subarray(i,i+2048))).replace(/\+/g,"-").replace(/\//g,"_");
      queue.push("key-"+data);
    }
    pump();
  }
  const input=document.getElementById("ttyinput"),mode=document.getElementById("mode");
  let direct=false;
  function flush(suffix=""){
    const value=input.value;
    input.value="";
    if(value)send(value);
    if(suffix)send(suffix);
  }
  function submit(){flush("\r");input.focus();}
  document.getElementById("send").onclick=submit;
  mode.onclick=()=>{
    direct=!direct;
    mode.textContent=direct?"Keys":"Line";
    mode.classList.toggle("direct",direct);
    input.placeholder=direct?"Direct keystrokes…":"Type a line…";
    input.focus();
  };
  input.oninput=e=>{
    if((direct||ctrl||alt)&&!e.isComposing)flush();
  };
  input.oncompositionend=()=>{if(direct)flush();};
  input.onkeydown=e=>{
    if(e.isComposing)return;
    const seq={ArrowUp:"\x1b[A",ArrowDown:"\x1b[B",ArrowRight:"\x1b[C",ArrowLeft:"\x1b[D",Escape:"\x1b",Backspace:"\x7f",Tab:"\t"};
    if(e.key==="Enter"){e.preventDefault();submit();}
    else if(e.ctrlKey&&e.key.length===1){e.preventDefault();send(String.fromCharCode(e.key.toUpperCase().charCodeAt(0)&31));}
    else if(seq[e.key]&&(direct||!input.value||e.key==="Tab")){e.preventDefault();flush(seq[e.key]);}
  };
  const keys={"Esc":"\x1b","Tab":"\t","Ctrl":null,"Alt":null,"↑":"\x1b[A","↓":"\x1b[B",
    "←":"\x1b[D","→":"\x1b[C","Ctrl+C":"\x03","Ctrl+D":"\x04","Enter":"\r","⌫":"\x7f"};
  for(const [name,sequence] of Object.entries(keys)){
    const key=document.createElement("button");
    key.textContent=name;
    key.onmousedown=e=>e.preventDefault();
    key.onclick=()=>{
      if(sequence===null){
        if(name==="Ctrl")ctrl=!ctrl;else alt=!alt;
        key.classList.toggle("latched",name==="Ctrl"?ctrl:alt);
      }else if(name==="⌫" && input.value)input.value=input.value.slice(0,-1);
      else if(name==="Ctrl+C"){input.value="";send(sequence);}
      else flush(sequence);
      input.focus();
    };
    document.getElementById("keys").append(key);
  }
  document.body.classList.add("interactive");
  terminal.open(screen);
  screen.addEventListener("click",()=>input.focus());
  live.textContent="Live";
  queue.push("ready");
  let last="";
  function fit(){
    const width=screen.clientWidth,height=screen.clientHeight;
    if(!width||!height)return;
    const box=screen.querySelector(".xterm-screen").getBoundingClientRect();
    if(!box.width||!box.height)return;
    const cols=Math.max(8,Math.min(300,Math.floor((width-5)*terminal.cols/box.width)));
    const rows=Math.max(2,Math.min(150,Math.floor((height-2)*terminal.rows/box.height)));
    const size="size-"+cols+"-"+rows;
    if(last!==size){
      last=size;
      terminal.resize(cols,rows);
      queue.push(size);pump();
    }
  }
  const observer = new ResizeObserver(fit);
  observer.observe(screen);
  const paint = requestAnimationFrame(fit);pump();
  return () => {
    cancelAnimationFrame(paint);
    observer.disconnect();
    queue.length=0;
    input.value='';
    terminal.dispose();
    delete window.ptyAck;
    delete window.ptyOutput;
  };
}
if (document.getElementById("screen")) mountTerminal();
