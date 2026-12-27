const version='smeta-sm30-1'
self.oninstall=e=>e.waitUntil((async()=>{
 const cache=await caches.open(version);
 await cache.addAll(["./192.png", "./512.png", "./assets/house-Cu8Sjdm5.svg", "./assets/house-sm30.webp", "./assets/manrope-cyrillic-wght-normal-DfGDO6bq.woff2", "./assets/manrope-greek-wght-normal-DYTlBpHj.woff2", "./assets/manrope-latin-ext-wght-normal-C-cYlMBm.woff2", "./assets/manrope-latin-wght-normal-B6Sd7_ZV.woff2", "./assets/manrope-vietnamese-wght-normal-CYN2vEce.woff2", "./assets/mobile.css", "./assets/mobile.js", "./assets/pdf-font.js", "./assets/pdf.js", "./fonts/DejaVu-LICENSE.txt", "./index.html", "./logo.svg", "./manifest.webmanifest"].map(url=>new Request(url,{cache:'reload'})));
 const page=await cache.match('./index.html');
 const html=await page.text();for(const u of ['./','./index.html'])await cache.put(u,new Response(html,{headers:{'Content-Type':'text/html; charset=utf-8'}}));
 await self.skipWaiting();
})())
self.onactivate=e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('smeta-')&&k!==version).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))
self.onfetch=e=>{if(e.request.method==='GET'&&new URL(e.request.url).origin===location.origin)e.respondWith(caches.open(version).then(c=>c.match(e.request,{ignoreSearch:true})).then(r=>r||fetch(e.request)))}