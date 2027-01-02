"use strict";
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value ?? "Unavailable"; };
const trustedOnly = !!document.querySelector("main[data-trusted]");
if (trustedOnly) {
  el("form").hidden = true;
  document.querySelector(".intro h1").textContent = "Trusted browsers only";
}
let signedOut = false;
const tabs = new BroadcastChannel("local-connect-session");
tabs.onmessage = event => {
  if (event.data === "logout") { signedOut = true; clearView("Disconnected in another tab."); }
};
let known = false, attempts = 0, csrf = "", timer, generation = 0, lastTouch = 0;
async function post(path, payload = {}) {
  const response = await fetch("/" + path, {
    method: "POST", cache: "no-store", mode: "same-origin", signal: AbortSignal.timeout(4500),
    headers: {"Content-Type": "application/json", "X-Connect": "1", "X-CSRF": csrf},
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error("Unavailable");
  return response.json();
}
function clearView(message) {
  remote.clear();
  generation++;
  clearTimeout(timer);
  csrf = "";
  el("identity").hidden = true;
  text("identity","");
  el("resume").hidden = !known;
  el("viewer").hidden = true;
  el("full-app").hidden = document.querySelector(".shell-link").hidden = true;
  el("pair").hidden = false;
  el("form").hidden = trustedOnly;
  el("code").value = "";
  text("message", message || (trustedOnly ? "Use your paired browser profile or choose Pair a browser on your phone." : ""));
  for (const id of ["running","battery","memory","storage","memDetail","diskDetail","updated"]) text(id, "");
  document.querySelector(".blocks").replaceChildren();
  document.querySelector(".cell i").style.width = "0%";
  el("free").setAttribute("stroke-dasharray","0 100");
}
function draw(d) {
  const [used, detail] = d.memory;
  const [free, total] = d.storage;
  text("running", d.running);
  text("battery", d.battery == null ? null : d.battery + "%");
  text("memory", used);
  text("memDetail", detail);
  text("storage", free);
  text("diskDetail", total.replace("Of ", "Free of "));
  document.querySelector(".cell i").style.width = (d.battery ?? 0) + "%";
  const n = Math.round(20 * parseFloat(used) / parseFloat(detail.split(" ")[2]));
  const blocks = document.querySelector(".blocks");
  blocks.replaceChildren();
  for(let i=0; i<20; i++) blocks.appendChild(document.createElement("i")).classList.toggle("used", i<n);
  const percent = 100 * parseFloat(free) / parseFloat(total.split(" ")[1]);
  el("free").setAttribute("stroke-dasharray", (percent || 0) + " 100");
  text("updated", "Last checked " + new Date().toLocaleTimeString());
}
async function reconnect() {
  const id = ++generation;
  clearTimeout(timer);
  try {
    const saved = await browserTrust.profile();
    if (id !== generation) return;
    if (!saved) { known = false; el("resume").hidden = true; return; }
    known = true;
    text("message","Checking trusted browser…");
    const {challenge} = await post("challenge",{key:saved.key});
    const signature = await browserTrust.sign(saved,challenge,"connect");
    if (id !== generation) return;
    await post("resume",{key:saved.key,challenge,signature});
    if (id === generation) return view();
  } catch (error) {
    if (id !== generation) return;
    clearView("Could not reconnect. Start trusted sharing on your phone or pair again.");
    if (known && error.message !== "Unavailable" && attempts < 6) {
      timer = setTimeout(reconnect, Math.min(15000,1000*2**attempts++));
      text("message","Connection lost. Retrying…");
    }
  }
}
el("resume").onclick = () => { signedOut = false; attempts = 0; reconnect(); };
async function view(initial=false) {
  const id = ++generation;
  clearTimeout(timer);
  try {
    const answer = await post("view");
    if (id !== generation) return;
    signedOut = false;
    csrf = answer.csrf;
    attempts = 0;
    known = !!answer.device;
    el("identity").hidden = !known;
    text("identity", known ? (answer.always ? "Always Connected · "+Math.ceil(answer.always/60)+" min left" : answer.background ? "Background viewing" : "Trusted · " + answer.level) +
      "  ·  " + answer.device + "  ·  Manage on your phone" : "");
    el("full-app").hidden = !known || answer.level !== "Full" || answer.background || !!answer.desktop;
    document.querySelector(".shell-link").hidden = answer.level !== "Full" || !!answer.desktop;
    if (answer.desktop) text("identity", "Full app " + (answer.desktop==="live" ? "active" : "requested") + " · Manage on your phone");
    else if (known && answer.level !== "Full" && !answer.background)
      el("identity").textContent += " · For the full app, choose Full in Trusted browsers on Android.";
    remote.sync(answer.workspace);
    if (!answer.workspace) {
      el("viewer").querySelector(".live").textContent = answer.terminal === "live"
        ? "Connected · Terminal active" : answer.terminal ? "Connected · Terminal requested" : "Connected · Read only";
    }
    el("pair").hidden = true;
    el("viewer").hidden = false;
    if (answer.data) draw(answer.data);
    else text("updated", "Reading phone statistics…");
    timer = setTimeout(() => view(), remote.pending() ? 1100 : (answer.data ? 5000 : 700));
  } catch {
    if (id !== generation) return;
    clearView(initial ? "" : "Disconnected. Start sharing on your phone to pair again.");
    if ((initial || known) && !document.hidden && !signedOut) reconnect();
  }
}
el("form").onsubmit = async event => {
  event.preventDefault();
  const id = ++generation;
  clearTimeout(timer);
  el("resume").hidden = true;
  const code = el("code").value;
  el("form").hidden = true;
  el("code").value = "";
  text("message", "Checking code…");
  try {
    const saved = el("remember").checked ? await browserTrust.profile(true) : null;
    if (id !== generation) return;
    const reply = await post("pair", saved ? {code,key:saved.key} : {code});
    if (id !== generation) return;
    const proof = saved ? {signature:await browserTrust.sign(saved,reply.proof,"enroll")} : {};
    if (id !== generation) return;
    text("message", "Check this number on your phone\n" + reply.match + (saved ?
      "\nBrowser "+saved.id+"\nHold Trust viewer on the phone for 5 seconds." : "\nChoose what to allow on the phone. Viewer shares only statistics."));
    while (id === generation) {
      await new Promise(resolve => setTimeout(resolve, 850));
      if (id !== generation) return;
      const state = await post("claim",proof);
      if (!state.waiting && id === generation) return view();
    }
  } catch {
    if (id === generation) clearView(el("remember").checked
      ? "Could not save trust. Check your code, storage and browser support, or try one-time access."
      : "Pairing failed. Check the code or restart sharing on your phone.");
  }
};
el("leave").onclick = async () => {
  signedOut = true;
  clearTimeout(timer);
  const request = post("logout");
  tabs.postMessage("logout");
  clearView("Disconnecting…");
  try { await request; text("message","Disconnected."); }
  catch { text("message","Check that sharing has stopped on your phone."); }
};
el("refresh").onclick = () => view();
function interaction(event) {
  if (event.isTrusted && csrf && Date.now()-lastTouch > 30000 && event.target !== el("leave")) {
    lastTouch = Date.now();
    const id = generation;
    post("active").catch(() => { if (id === generation && !signedOut) view(); });
  }
}
for (const event of ["keydown","pointerdown"]) document.addEventListener(event, interaction);
document.addEventListener("visibilitychange", () => {
  if (document.hidden && csrf) {
    ++generation;
    clearTimeout(timer);
    el("viewer").hidden = true;
  }
  else if (!document.hidden && (!el("form").hidden || trustedOnly || csrf) && !signedOut) view(true);
});
window.addEventListener("pagehide", () => clearView(""));
window.addEventListener("pageshow", () => { if (!signedOut) view(true); });
