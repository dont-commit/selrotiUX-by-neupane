"use strict";
const browserTrust = (() => {
  const hex = bytes => Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,"0")).join("");
  async function storage(save) {
    const db = await new Promise((resolve,reject) => {
      const request = indexedDB.open("selrotiUX-connect",1);
      request.onupgradeneeded = () => request.result.createObjectStore("identity");
      request.onsuccess = () => resolve(request.result);
      request.onerror = request.onblocked = () => reject(new Error("Storage unavailable"));
    });
    try {
      return await new Promise((resolve,reject) => {
        const tx = db.transaction("identity",save ? "readwrite" : "readonly");
        const store = tx.objectStore("identity");
        const request = save ? store.put(save,"profile") : store.get("profile");
        tx.oncomplete = () => resolve(request.result);
        tx.onabort = () => reject(new Error("Storage unavailable"));
      });
    } finally { db.close(); }
  }
  async function profile(create=false) {
    let saved = await storage();
    if (!saved && create) {
      const keys = await crypto.subtle.generateKey("Ed25519",false,["sign","verify"]);
      const bytes = await crypto.subtle.exportKey("raw",keys.publicKey);
      saved = {privateKey:keys.privateKey, key:hex(bytes), id:hex(await crypto.subtle.digest("SHA-256",bytes)).slice(0,16)};
      await storage(saved);
    }
    return saved;
  }
  async function sign(saved, message, purpose) {
    if (!message.startsWith("selrotiUX-"+purpose+"-v1 "+location.origin+" ")) throw new Error("Wrong origin");
    return hex(await crypto.subtle.sign("Ed25519",saved.privateKey,new TextEncoder().encode(message)));
  }
  return {profile,sign};
})();
