

// Caches only static files; pages with private data are never cached.
const C="erp-static-v1";
self.addEventListener("install",e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(["/static/style.css"])));self.skipWaiting()});
self.addEventListener("activate",e=>e.waitUntil(clients.claim()));
self.addEventListener("fetch",e=>{const u=new URL(e.request.url);
 if(e.request.method==="GET"&&u.pathname.startsWith("/static/"))e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)))});