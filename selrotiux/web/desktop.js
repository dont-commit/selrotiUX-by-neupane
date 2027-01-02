"use strict";
(() => {
  const by = id => document.getElementById("bridge-"+id);
  const main = document.querySelector("main"), consent = document.getElementById("consent");
  const input = by("input"), form = input.querySelector("form"), preview = by("preview"), work = by("work");
  const styles = new Map();
  let jobId, activity, unmount, question;
  const sessions=new BroadcastChannel("local-connect-session");
  sessions.onmessage=e=>{if(e.data==="logout")end("Disconnected in another tab.");};
  const rail=document.getElementById("desk-tools"), filter=by("filter"), links=by("links");
  const wide=matchMedia("(min-width:1120px)");
  function resetMenu() {
    filter.value="";
    filterTools();
    rail.hidden=!current?.tools || !wide.matches;
    by("tools").setAttribute("aria-expanded",String(!rail.hidden));
  }
  function filterTools(){
    let found=false;
    const query=filter.value.trim().toLowerCase();
    for(const section of links.children){
      let any=false;
      for(const link of section.querySelectorAll("a")){
        link.hidden=!(section.firstChild.textContent+" "+link.textContent).toLowerCase().includes(query);
        if(!link.hidden)any=found=true;
      }
      section.hidden=!any;
    }
    by("empty").hidden=found;
  }
  function openMenu(){
    rail.hidden=false;
    by("tools").setAttribute("aria-expanded","true");
    filter.focus();filter.select();
  }
  by("tools").onclick=()=>!wide.matches&&!rail.hidden?resetMenu():openMenu();
  filter.oninput=filterTools;
  filter.onkeydown=e=>{
    if(e.key==="Enter")links.querySelector("a:not([hidden])")?.click();
  };
  wide.addEventListener("change",resetMenu);
  document.addEventListener("keydown",e=>{
    if(!current?.tools||document.querySelector("dialog[open]"))return;
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){
      e.preventDefault();openMenu();
    }else if(e.key==="Escape"&&(!rail.hidden&&(!wide.matches||rail.contains(e.target)))){
      e.preventDefault();resetMenu();by("tools").focus();
    }
  });
  document.addEventListener("pointerdown",e=>{
    if(!wide.matches&&!rail.hidden&&!rail.contains(e.target)&&e.target!==by("tools"))resetMenu();
  });
  function clearJob() {
    work.querySelector("dialog[open]")?.close();
    by("feed").replaceChildren();
    activity = jobId = null;
    work.querySelector("pre").textContent="";
    by("command").hidden=true;
    by("command").onclick=null;
    by("pause").onclick=null;
    work.close();
  }
  let csrf, ticket, current, timer, ended=false, sending=false, polling=false, busy=false;
  let prompt, waitingFile, zip, terminal, notice, lastRequest, watch, pageOut=false, revision=0;
  function post(path,data={},keepalive=false) {
    return fetch("/"+path,{method:"POST",cache:"no-store",mode:"same-origin",keepalive,
      signal:AbortSignal.timeout(9000),headers:{"Content-Type":"application/json","X-Connect":"1","X-CSRF":csrf||""},
      body:JSON.stringify(data)}).then(r=>{
        if(!r.ok)throw new Error("Disconnected");
        return r.json();
      });
  }
  function message(text) {
    by("toast").textContent=text;
    by("toast").hidden=false;
    clearTimeout(notice);
    notice=setTimeout(()=>by("toast").hidden=true,3800);
  }
  function end(reason) {
    if(ended)return;
    ended=true;
    clearTimeout(timer); clearInterval(watch);
    if(ticket)post("app-event",{ticket,op:"stop"},true).catch(()=>{});
    clearJob();
    pendingNav=null;
    ticket=csrf=zip=prompt=current=question=null;
    terminal?.();
    terminal=null;
    unmount?.();
    unmount=null;
    sessions.close();
    links.replaceChildren();resetMenu();by("tools").hidden=true;
    clearTimeout(notice);
    document.title="Full app closed · selrotiUX";
    for(const node of document.querySelectorAll("#bridge-work h2, #bridge-work p, #bridge-work small, #bridge-work button, #bridge-input h2, #bridge-toast"))node.textContent="";
    by("pause").onclick=null;
    for(const d of document.querySelectorAll("dialog[open]"))d.close();
    form.querySelector("div").replaceChildren();
    preview.querySelector("iframe").removeAttribute("srcdoc");
    document.getElementById("underlay")?.remove();
    main.hidden=true; main.replaceChildren();
    by("work").querySelector("pre").textContent="";
    by("toast").hidden=true;
    by("stop").hidden=by("back").hidden=by("start").hidden=true;
    by("number").textContent="";
    by("info").textContent="Disconnected";
    document.body.className="";
    document.getElementById("screen-style").textContent="";
    consent.hidden=false;
    by("title").textContent="Full app closed";
    by("message").textContent=reason;
  }
  const failed=()=>end("The connection ended. Check your phone before repeating any action.");
  window.addEventListener("pagehide",()=>{pageOut=true;end("Reopen Local Connect to request access again.");});
  window.addEventListener("pageshow",e=>{if(e.persisted||pageOut)location.replace("/");});
  by("stop").onclick=()=>end("Browser control has ended. Your trusted viewer is still paired.");
  by("start").onclick=async()=>{
    by("start").hidden=true;
    try{
      const r=await post("request-app");
      if(r.error){by("message").textContent=r.error;by("start").hidden=false;return;}
      ticket=r.ticket;
      if(r.always){
        by("title").textContent="Always Connected";
        by("message").textContent="Opening your workspace…";
        by("stop").hidden=false;
        schedule(5);
        return;
      }
      by("title").textContent="Check your phone";
      by("message").textContent="Match this number, then hold Allow full app for five seconds. Keep Local Connect open on your phone.";
      by("number").textContent=r.match;
      by("stop").hidden=false;
      schedule(250);
    }catch{failed();}
  };
  let quiet=0, refreshing=false, pendingNav=null;
  document.addEventListener("visibilitychange",()=>{
    quiet=0;
    if(ticket&&!ended)schedule(0);
  });
  function schedule(delay) {
    clearTimeout(timer);
    if(!ended)timer=setTimeout(poll,document.hidden?8500:delay);
  }
  async function send(data) {
    if(ended||sending||!ticket)return;
    clearTimeout(timer);
    quiet=0;
    revision++;
    sending=true; busy=true;
    main.setAttribute("aria-busy","true");
    try{
      await post("app-event",{ticket,...data});
      if(ended)return;
      sending=false;
      schedule(5);
    }catch{failed();}
  }
  window.desktopRoute=url=>{
    if(ended||!current||input.open||work.open||!ticket)return;
    if(busy){
      // A statistics refresh can overlap a tap. Only retain a navigation
      // shortcut from this frame, never a command or a confirmation.
      if(refreshing && url.startsWith(current.prefix) &&
          /^(desk-|nav-)/.test(url.slice(current.prefix.length))){
        pendingNav={token:current.token,url};
        return;
      }
      if(!url.endsWith("/pulse"))message("Waiting for the phone. Try again in a moment.");
      return;
    }
    if(url!=="back" && url!=="preview-refresh" && !url.startsWith(current.prefix))return;
    refreshing=url===current.prefix+"pulse";
    lastRequest=performance.now();
    send({op:"event",token:current.token,url});
  };
  document.addEventListener("click",e=>{
    const link=e.target.closest("main a[href],#desk-tools a[href]");
    if(!link||e.defaultPrevented)return;
    e.preventDefault();
    if(rail.contains(link))resetMenu();
    window.desktopRoute(link.getAttribute("href"));
  });
  document.addEventListener("auxclick",e=>{if(e.target.closest("main a,#desk-tools a"))e.preventDefault();});
  function back() {
    if(input.open || work.open || preview.open || document.querySelector("main .panel"))return;
    if(window.closeEditor)return window.closeEditor();
    window.desktopRoute("back");
  }
  by("back").onclick=()=>{
    const close=main.querySelector(".grip a");
    if(close)close.click();else back();
  };
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&!e.defaultPrevented&&current?.page!=="console"&&!document.querySelector("dialog[open],main .panel,details[open]"))back();
  });
  function answer(values) {
    if(ended||!prompt)return;
    const id=prompt.id;
    prompt=null;
    input.close();
    form.querySelector("div").replaceChildren();
    send({op:"input",id,values});
  }
  input.oncancel=e=>{e.preventDefault();answer(null);};
  form.querySelector("button").onclick=()=>answer(null);
  form.onsubmit=e=>{
    e.preventDefault();
    if(waitingFile){
      zip=form.querySelector("input").files[0];
      if(!zip||zip.size>134217728||!zip.size){message("Choose a ZIP up to 128 MiB.");return;}
      input.close();
      streamFile(0);
    }else answer(Object.fromEntries(new FormData(form)));
  };
  async function streamFile(offset) {
    try {
      let chunk="done";
      if(offset<zip.size){
        const bytes=new Uint8Array(await zip.slice(offset,offset+196608).arrayBuffer());
        if(ended)return;
        let raw="";
        for(let n=0;n<bytes.length;n+=8192)raw+=String.fromCharCode(...bytes.subarray(n,n+8192));
        chunk=btoa(raw);
        showJob({job:"Sending ZIP to your phone",status:[zip.name,"",Math.floor(100*offset/zip.size)+"%",""]});
      }else zip=null;
      answer({"zip-chunk":chunk});
    } catch { zip=null;answer(null); }
  }
  function showPrompt(p) {
    if(prompt?.id===p.id)return;
    prompt=p;
    if(question && current?.page==="ai" && p.title==="Ask Selroti AI" && p.fields[0]?.[0]==="content"){
      const content=question;
      question=null;
      answer({content});
      return;
    }
    waitingFile=p.fields[0]?.[0]==="zip-chunk";
    if(waitingFile && zip)return streamFile(Number(p.values.content));
    if(!jobId)work.close();
    form.querySelector("h2").textContent=p.title;
    const box=form.querySelector("div");
    box.replaceChildren();
    const fields=[...p.fields];
    if(p.targets.length)fields.push(["distro","Install in"]);
    for(const [name,label] of fields){
      const node=document.createElement("label");
      node.textContent=label;
      const field=document.createElement(name==="content"?"textarea":name==="distro"?"select":"input");
      field.name=name;
      if(name==="distro"){
        for(const t of ["",...p.targets])field.add(new Option(t||"Termux",t));
      }else if(waitingFile){
        field.type="file";field.accept=".zip";field.required=true;
      }else{
        if(name==="ai-secret")field.setAttribute("type","password");
        field.autocomplete="off";field.spellcheck=false;
        field.maxLength=name==="content"?131072:4096;
        field.value=p.values[name]??"";
      }
      node.append(field);box.append(node);
    }
    input.showModal();
    box.querySelector("textarea,input,select")?.focus();
  }
  async function showJob(r) {
    if(jobId && r.jobId!==jobId)clearJob();
    jobId=r.jobId;
    const [now,earlier,elapsed,pause]=r.status;
    work.querySelector("h2").textContent=r.job;
    const command=by("command");
    command.hidden=!r.command;
    command.onclick=r.command?()=>send({op:"command",job:r.jobId,command:r.command}):null;
    work.querySelector("p").textContent=r.command?"Review this command before running it":r.review?"Waiting for command approval on your phone":now;
    work.querySelector("small").textContent=elapsed;
    const log=work.querySelector("pre");
    log.textContent=r.review || (r.log ? "" : earlier);
    log.hidden=!log.textContent;
    log.scrollTop=log.scrollHeight;
    const stop=by("pause");
    stop.hidden=!pause;stop.textContent=pause;
    stop.onclick=()=>send(r.permission?{op:"deny",request:r.permission}:{op:"pause",job:jobId});
    if(!work.open)work.showModal();
    if(r.log){
      if(!activity){
        const style=await css("activity.css");
        if(ended||r.jobId!==jobId)return;
        activity=document.createElement("a");
        activity.hidden=true;
        activity.setAttribute("href","#pause-job");
        activity.sendHelp=action=>send({op:"help",action,job:jobId});
        by("feed").append(activity);
        mountActivity(activity,style);
      }
      activity.updateActivity([r.log,r.help]);
    }
  }
  work.oncancel=e=>e.preventDefault();
  function watching(on){
    clearInterval(watch);watch=null;
    by("watch").textContent=on?"Pause":"Watch";
    by("watch").setAttribute("aria-pressed",String(on));
    if(on)watch=setInterval(()=>{
      if(!busy&&preview.open&&!document.hidden)window.desktopRoute("preview-refresh");
    },3000);
  }
  by("watch").onclick=()=>watching(!watch);
  by("width").onclick=()=>{
    const phone=preview.classList.toggle("compact");
    by("width").textContent=phone?"Desktop width":"Phone width";
  };
  by("dismiss").onclick=()=>preview.close();
  by("refresh").onclick=()=>window.desktopRoute("preview-refresh");
  preview.onclose=()=>{
    watching(false);
    preview.querySelector("iframe").removeAttribute("srcdoc");
  };
  async function css(name) {
    if(!styles.has(name)){
      if(!/^[a-z-]+\.css$/.test(name))throw new Error("Invalid style");
      styles.set(name,fetch("/"+name).then(r=>{if(!r.ok)throw new Error();return r.text();}));
    }
    return styles.get(name);
  }
  async function paint(frame) {
    const sheets=await Promise.all(frame.styles.map(css));
    if(frame.page==="console"&&!window.Terminal)await new Promise((resolve,reject)=>{
      const s=document.createElement("script");s.src="/xterm.js";s.onload=resolve;s.onerror=reject;document.head.append(s);
    });
    if(ended)return;
    if(frame.system&&matchMedia("(prefers-color-scheme: dark)").matches)frame.theme=frame.theme.replace(/^light/,"dark");
    if(terminal){terminal();terminal=null;}
    frame.css=sheets.join("\n");
    if(!current){
      consent.hidden=true;
      main.hidden=false;
      by("back").hidden=false;
      document.documentElement.className=frame.theme;
      document.body.className="page-"+frame.page;
      document.getElementById("screen-style").textContent=frame.css;
      main.innerHTML=frame.body;
      unmount=startSelroti(frame);
    }else window.selrotiPaint({...frame,from:current.token});
    current=frame;
    const offset=rail.scrollTop;
    links.innerHTML=frame.tools || "";
    by("tools").hidden=!frame.tools;
    resetMenu();
    rail.scrollTop=offset;
    question=null;
    if(frame.page==="ai"){
      const ask=main.querySelector(".ai-compose a");
      if(ask){
        const box=document.createElement("textarea");
        box.setAttribute("aria-label","Message Selroti AI");
        box.placeholder="Ask a question · Enter to review";
        box.maxLength=4000;box.rows=2;box.autocomplete="off";
        ask.before(box);
        ask.textContent="Review";
        ask.onclick=e=>{
          e.preventDefault();
          if(busy||!box.value.trim()){box.focus();return;}
          question=box.value.trim();
          window.desktopRoute(ask.getAttribute("href"));
        };
        box.onkeydown=e=>{
          if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();ask.click();}
        };
        if(main.querySelector(".ai-answer"))box.scrollIntoView({block:"nearest"});
      }
    }
    if(frame.page==="console"){
      busy=false;
      terminal=mountTerminal();
    }
    if(frame.page==="settings"){
      const info=document.getElementById("js");
      if(info)info.textContent="Connected from a browser. Manage Local Connect on Android.";
    }
  }
  async function poll() {
    if(ended)return;
    if(polling||sending){schedule(40);return;}
    const started=revision;
    polling=true;
    try{
      const r=await post("app-event",{ticket,op:"poll",token:current?.token});
      if(ended)return;
      if(sending||started!==revision){
        if(r.tty && current?.page==="console")window.ptyOutput?.(...r.tty);
        return;
      }
      if(r.waiting){schedule(650);return;}
      if(r.prompt){showPrompt(r.prompt);schedule(3500);return;}
      if(r.working){
        if(r.permission){
          await showJob({job:"Waiting for your phone",jobId:r.permission,permission:r.permission,
            status:["Review the "+r.level+" task in Local Connect and hold for "+r.seconds+" seconds.","",
                    r.expires+"s left to respond","Cancel request"]});
        }else if(r.status)await showJob(r);
        else if(performance.now()-lastRequest>500)by("info").textContent="Working on phone…";
        schedule(r.permission?520:r.status?320:65);return;
      }
      clearJob();
      if(r.frame)await paint(r.frame);
      busy=sending;
      main.removeAttribute("aria-busy");
      if(ended)return;
      if(r.home)message("You’re on My space. Use End full app to leave.");
      if(r.dashboard)window.updateDashboard?.(r.dashboard);
      if(r.meters)window.updateServices?.(r.meters);
      if(r.tty)window.ptyOutput?.(...r.tty);
      if(r.ack)window.ptyAck?.();
      if(r.nextDraft)window.nextDraft?.();
      if(r.draftError)window.draftError?.();
      if(r.toast)message(r.toast);
      if(r.previewEnded){
        preview.close();message("Project stopped or changed. Open preview again.");
      }
      if(r.preview && (r.frame || preview.open)){
        const frame=preview.querySelector("iframe");
        if(frame.srcdoc!==r.preview)frame.srcdoc=r.preview;
        if(!preview.open){preview.showModal();watching(!!r.watch);}
        by("preview-label").textContent="Snapshot · "+new Date().toLocaleTimeString();
      }
      by("info").textContent="Full app · "+Math.ceil(r.remaining/60)+" min left";
      refreshing=false;
      const next=pendingNav;
      pendingNav=null;
      if(next && next.token===current?.token && !busy && !document.hidden){
        window.desktopRoute(next.url);
        return;
      }
      if(r.tty?.[0]||r.frame)quiet=0;
      else quiet=Math.min(quiet+1,6);
      const delay=current?.page==="console"&&!r.tty?.[1]
        ? (r.tty?.[0]?35:Math.min(1050,170+quiet*150))
        : (quiet<2?2300:6500);
      if(!sending)schedule(delay);
    }catch(error){console.warn("Full app stopped",error.name);failed();}
    finally{polling=false;}
  }
  post("view").then(data=>{
    if(ended)return;
    csrf=data.csrf;
    if(data.level!=="Full"||!data.device||data.background){
      by("message").textContent="Choose Full under Trusted browsers on your phone, then connect in the foreground.";
    }else{
      if(data.always){
        by("start").textContent="Open full app";
        by("message").textContent="Always Connected · "+Math.ceil(data.always/60)+" min left. You can run commands and change files while the phone is locked.";
      }
      by("start").hidden=false;
    }
  }).catch(failed);
})();
