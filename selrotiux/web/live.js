// Only appended to explicitly requested live HTML responses.
(() => {
  const files = new Set([location.href]);
  for (const node of document.querySelectorAll('link[rel~=stylesheet],script[src],img[src]')) {
    const url = new URL(node.href || node.currentSrc || node.src, document.baseURI);
    if (url.origin === location.origin) files.add(url.href);
    if (files.size >= 24) break;
  }
  const versions = new Map();
  let busy = false;
  async function check() {
    if (document.hidden || busy) return;
    busy = true;
    try {
      const values = await Promise.all([...files].map(async url => {
        const response = await fetch(url, {method:'HEAD', cache:'no-store', redirect:'error',
          signal:AbortSignal.timeout(3500)});
        return [url, response.headers.get('etag') || response.status];
      }));
      for (const [url, version] of values) {
        if (versions.has(url) && versions.get(url) !== version) {
          location.reload();
          return;
        }
        versions.set(url, version);
      }
    } catch {
      // A stopped project may come back on the same port.
    } finally {
      busy = false;
    }
  }
  check();
  setInterval(check, 2000);
  document.addEventListener('visibilitychange', check);
})();
