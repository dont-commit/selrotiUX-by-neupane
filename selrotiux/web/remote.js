"use strict";
const remote = (() => {
  let share, folder="", file="", version="", original="", editable=false, pending="", seq=0;
  const input = () => el("source");
  const dirty = () => !!file && original !== input().value;
  function notify(message="") {
    text("notice", message);
    el("notice").hidden = !message;
  }
  function mode(files) {
    el("overview").setAttribute("aria-pressed",String(!files));
    el("browse").setAttribute("aria-pressed",String(files));
    el("stats").hidden = files;
    el("workbench").hidden = !files;
    el("viewer").querySelector("h1").textContent = files ? "Files" : "My space";
  }
  function controls() {
    const canWrite = !!share?.editing && editable;
    input().readOnly = !canWrite || !!pending;
    el("save").hidden = !canWrite || !!pending;
    el("save").disabled = !dirty();
    el("cancelSave").hidden = !pending || pending==="sending";
    el("reloadDoc").hidden = !file || !!pending;
    text("fileInfo", !file ? "" : pending ? "Awaiting phone review" :
      (dirty() ? "Unsaved · " : "") + (canWrite ? "UTF-8 · Ctrl+S" : "Read only"));
  }
  function clear() {
    ++seq;
    share = null;
    folder=file=version=original=pending="";
    editable=false;
    input().value="";
    el("tree").replaceChildren();
    el("buffer").hidden=true;
    el("blank").hidden=false;
    el("remoteTabs").hidden=true;
    for(const id of ["scope","dir","numbers"]) text(id,"");
    text("filename","Choose a file");
    el("viewer").querySelector(".live").textContent="Connected · Read only";
    controls();
    mode(false);
    notify();
  }
  async function request(op,args={}) {
    const key=share.key;
    const result=await post(op,{key,...args});
    if (share?.key !== key) throw new Error();
    return result;
  }
  function highlight() {
    for(const b of el("tree").children) b.setAttribute("aria-current", String(b.dataset.path===file));
  }
  function lines() {
    const count=input().value.split("\n").length;
    text("numbers",Array.from({length:count},(_,i)=>i+1).join("\n"));
    el("numbers").scrollTop=input().scrollTop;
    controls();
  }
  async function open(path, directory=false) {
    if(!share || pending) return;
    if(!directory && dirty() && !confirm("Discard unsaved changes and open this file?")) return;
    const id=++seq;
    try {
      const result=await request(directory?"list":"read",{path});
      if(id!==seq) return;
      if(result.error) return notify(result.error);
      notify();
      if(directory) {
        folder=path;
        text("dir", [share.name,folder].filter(Boolean).join("/"));
        el("up").disabled=!folder;
        const nodes=result.items.map(row=>{
          const b=document.createElement("button");
          b.textContent=row.name;
          b.dataset.path=[folder,row.name].filter(Boolean).join("/");
          if(row.folder) b.className="folder";
          b.onclick=()=>open(b.dataset.path,row.folder);
          return b;
        });
        el("tree").replaceChildren(...nodes);
        if(!nodes.length) text("tree","No supported files here.");
      } else {
        file=path;
        text("filename",file);
        input().value=result.text;
        original=input().value;
        editable=result.editable;
        version=result.version;
        el("blank").hidden=true;
        el("buffer").hidden=false;
        lines();
      }
      highlight();
    } catch {
      if(id===seq) notify("Cannot open this item. Check sharing on your phone.");
    }
  }
  async function save() {
    if(!dirty() || input().readOnly || pending) return;
    ++seq;
    const key=share.key;
    pending="sending";
    controls();
    try {
      const result=await request("propose",{path:file,version,text:input().value});
      pending=result.id || "";
      notify(result.error || "Review this change in Local Connect on your phone.");
      if(pending) view();
    } catch {
      if(share?.key!==key) return;
      pending="";
      notify("Check your phone for a pending change before retrying.");
    }
    controls();
  }
  function sync(next) {
    if(!next) {
      if(share) { clear(); notify("Folder sharing ended on the phone."); }
      return;
    }
    const fresh=next.key!==share?.key;
    if(fresh) clear();
    share=next;
    el("remoteTabs").hidden=false;
    text("scope",next.name+" · "+(next.editing?"Phone approves saves":"Read only"));
    el("viewer").querySelector(".live").textContent=next.editing?"Connected · Edit requests":"Connected · Read only";
    if(fresh) { mode(true); open("",true); }
    const result=next.result;
    if(pending && result.id===pending && result.status!=="waiting") {
      pending="";
      if(result.status==="saved") {
        version=result.version;
        original=input().value;
        notify("Saved on your phone.");
      } else notify(({declined:"Change declined. Your draft is still here.",expired:"Review expired.",
        undone:"Undone on phone. Reopen the file."})[result.status] || "The file or access changed. Reopen before saving.");
    }
    if(result.status==="undone" && version===result.version) {
      editable=false;
      notify("Save undone on your phone. Reopen for the current version.");
    }
    controls();
  }
  document.addEventListener("DOMContentLoaded",()=>{
    el("overview").onclick=()=>mode(false);
    el("browse").onclick=()=>mode(true);
    el("up").onclick=()=>open(folder.split("/").slice(0,-1).join("/"),true);
    el("rescan").onclick=()=>open(folder,true);
    el("reloadDoc").onclick=()=>open(file);
    el("save").onclick=save;
    el("cancelSave").onclick=async()=>{
      try { await request("cancel",{id:pending}); view(); }
      catch { notify("Check the request on your phone."); }
    };
    input().oninput=lines;
    input().onscroll=()=>{el("numbers").scrollTop=input().scrollTop;};
    input().onkeydown=e=>{
      if((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==="s") { e.preventDefault(); save(); }
    };
    window.addEventListener("beforeunload",e=>{if(dirty()){e.preventDefault();e.returnValue=true;}});
  });
  return {sync,clear,pending:()=>!!pending};
})();
