"use strict";
const $ = name => document.getElementById(name);
const encoder = new TextEncoder();
let socket, term, grant, observer, countdown, current=0;
function finish(message) {
  ++current;
  grant=null;
  clearInterval(countdown);
  observer?.disconnect();
  socket?.close();
  socket=null;
  term?.dispose();
  term=null;
  $("screen").replaceChildren();
  $("time").textContent=$("size").textContent="";
  $("panel").hidden=$("end").hidden=$("tools").hidden=true;
  $("intro").hidden=false;
  $("request").disabled=false;
  $("status").textContent=message;
}
function send(kind,bytes) {
  if (!grant || socket?.readyState!==WebSocket.OPEN) return;
  if(bytes.length>16384 || socket.bufferedAmount>32768) {
    finish("Input limit reached. Terminal closed to prevent partial input.");
    return;
  }
  const data=new Uint8Array(17+bytes.length);
  data.set(grant);
  data[16]=kind.charCodeAt(0);
  data.set(bytes,17);
  socket.send(data);
}
function resize() {
  if (!term || !grant) return;
  const target=$("screen"), grid=target.querySelector(".xterm-screen");
  if (!grid || !grid.offsetWidth || !grid.offsetHeight) return;
  const cols=Math.max(8,Math.min(300,Math.floor((target.clientWidth-20)*term.cols/grid.offsetWidth)));
  const rows=Math.max(2,Math.min(150,Math.floor(target.clientHeight*term.rows/grid.offsetHeight)));
  term.resize(cols,rows);
  $("size").textContent=cols+" × "+rows;
  send("R",new Uint8Array([cols>>8,cols&255,0,rows]));
}
function mount(session,seconds) {
  $("status").textContent="";
  $("panel").hidden=$("tools").hidden=false;
  const until=Date.now()+(seconds||900)*1000;
  const clock=()=>{
    const s=Math.max(0,Math.ceil((until-Date.now())/1000));
    $("time").textContent=Math.floor(s/60)+":"+String(s%60).padStart(2,"0")+" left";
  };
  clock();
  countdown=setInterval(clock,1000);
  term=new Terminal({
    fontFamily:"Consolas, monospace",fontSize:16,lineHeight:1.18,scrollback:1400,cursorBlink:true,
    allowProposedApi:false, allowTransparency:false,
    linkHandler:{activate:()=>{},allowNonHttpProtocols:false},
    theme:{background:"#202326",foreground:"#fffaf0",cursor:"#9af1c6",green:"#a1ecc1",
           red:"#ffa98f",cyan:"#b0f0d9",blue:"#a1cdff",yellow:"#ffdc75",magenta:"#d8c6ff"}
  });
  for(const code of [8,52]) term.parser.registerOscHandler(code,()=>true);
  term.onData(value=>{if(current===session)send("I",encoder.encode(value));});
  term.open($("screen"));
  observer=new ResizeObserver(resize);
  observer.observe($("screen"));
  resize();
  term.focus();
}
async function post(path,csrf="") {
  const response=await fetch(path,{method:"POST",mode:"same-origin",cache:"no-store",
    headers:{"Content-Type":"application/json","X-Connect":"1","X-CSRF":csrf},
    body:"{}",signal:AbortSignal.timeout(5000)});
  if(!response.ok) throw Error();
  return response.json();
}
$("request").disabled=false;
$("request").onclick=async()=>{
  const session=++current;
  $("request").disabled=true;
  $("status").textContent="Checking your browser session…";
  try {
    const view=await post("/view");
    if(session!==current)return;
    const data=await post("/request-terminal",view.csrf);
    if(session!==current)return;
    if(data.error)return finish(data.error);
    $("intro").hidden=true;
    $("end").hidden=false;
    $("end").textContent="Cancel request";
    const ws=socket=new WebSocket("wss://"+location.host+"/terminal");
    ws.binaryType="arraybuffer";
    ws.onopen=()=>{if(session===current)ws.send(encoder.encode(data.ticket));};
    ws.onmessage=event=>{
      if(session!==current)return;
      if(event.data==="waiting"){
        $("status").textContent="On your phone, open Local Connect and hold Allow terminal for five seconds.";
        return;
      }
      const bytes=new Uint8Array(event.data);
      if(bytes[0]===33 && bytes.length===17 && !grant){
        grant=bytes.slice(1);
        $("end").textContent="Stop terminal";
        $("intro").hidden=true;
        try { mount(session,data.seconds); } catch { finish("Terminal unavailable. Check your browser."); }
      } else if(bytes[0]===62 && term) {
        term.write(bytes.subarray(1),()=>{
          if(session!==current)return;
          const ack=new DataView(new ArrayBuffer(4));
          ack.setUint32(0,bytes.length-1);
          send("A",new Uint8Array(ack.buffer));
        });
      }
    };
    ws.onclose=()=>{if(session===current)finish(grant?"Terminal ended. Review Local Connect before starting another shell.":"Request ended. Check Local Connect on your phone.");};
  } catch {
    if(session===current)finish("Pair this browser again from Local Connect.");
  }
};
$("end").onclick=()=>finish("Terminal connection closed.");
$("interrupt").onclick=()=>{send("I",Uint8Array.of(3));term?.focus();};
$("clear").onclick=()=>{term?.clear();term?.focus();};
window.addEventListener("pagehide",()=>finish("Session ended."));
new BroadcastChannel("local-connect-session").onmessage=e=>{if(e.data==="logout")finish("Disconnected.");};
