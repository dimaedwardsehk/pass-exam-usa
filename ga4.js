/* Pass Exam USA — GA4 (G-27J01L6DMC)
   - Owner filter: open the site with ?me=1 once -> flag in localStorage -> counter never loads on this device.
   - UTM: saved in sessionStorage and attached to demo links and to every tracked event.
   - Events: demo_start, demo_complete, checkout_click (product). */
(function () {
  var MEASUREMENT_ID = 'G-27J01L6DMC';
  var OWNER_KEY = 'pe_owner';
  var UTM_KEY = 'pe_utm';
  var UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'gclid', 'fbclid'];

  var qs;
  try { qs = new URLSearchParams(window.location.search); } catch (e) { qs = null; }

  try {
    if (qs && qs.get('me') === '1') localStorage.setItem(OWNER_KEY, '1');
    if (qs && qs.get('me') === '0') localStorage.removeItem(OWNER_KEY);
    if (localStorage.getItem(OWNER_KEY) === '1') {
      window.peTrack = function () {};
      return;
    }
  } catch (e) {}

  function readUtm() {
    try { return JSON.parse(sessionStorage.getItem(UTM_KEY) || '{}') || {}; } catch (e) { return {}; }
  }

  try {
    var saved = readUtm();
    var changed = false;
    if (qs) {
      UTM_KEYS.forEach(function (k) {
        var v = qs.get(k);
        if (v) { saved[k] = v; changed = true; }
      });
    }
    if (changed) {
      try { sessionStorage.setItem(UTM_KEY, JSON.stringify(saved)); } catch (e) {}
    }
    if (Object.keys(saved).length) {
      document.addEventListener('DOMContentLoaded', function () {
        document.querySelectorAll('a[href]').forEach(function (a) {
          var href = a.getAttribute('href');
          if (!href || href.charAt(0) === '#' || /^(https?:)?\/\//.test(href)) return;
          if (!/(dmv|cdl|re)-demo\.html/.test(href)) return;
          try {
            var u = new URL(href, window.location.href);
            UTM_KEYS.forEach(function (k) {
              if (saved[k] && !u.searchParams.get(k)) u.searchParams.set(k, saved[k]);
            });
            a.setAttribute('href', u.pathname + u.search + u.hash);
          } catch (e) {}
        });
      });
    }
  } catch (e) {}

  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { window.dataLayer.push(arguments); };
  gtag('js', new Date());
  gtag('config', MEASUREMENT_ID);

  var s = document.createElement('script');
  s.async = true;
  s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(MEASUREMENT_ID);
  document.head.appendChild(s);

  window.peTrack = function (name, params) {
    try {
      var utm = readUtm();
      var payload = {};
      var k;
      for (k in utm) { if (Object.prototype.hasOwnProperty.call(utm, k)) payload[k] = utm[k]; }
      if (params) { for (k in params) { if (Object.prototype.hasOwnProperty.call(params, k)) payload[k] = params[k]; } }
      gtag('event', name, payload);
    } catch (e) {}
  };

  var PRODUCT_BY_ID = {
    prod_7Aqov6YePh4KBNWV2EO3tE: 'dmv',
    prod_3HAW5YJ6dfZtixIzPMgpQ: 'cdl',
    prod_2N87cyrOVVtnKzPIDW8IYl: 'real_estate',
    prod_15RoJGxXjePLJuM5TnCyas: 'smetamaster'
  };

  document.addEventListener('click', function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest('a') : null;
    if (!a) return;
    var href = a.getAttribute('href') || '';
    var product = a.getAttribute('data-product') || '';
    if (!product) {
      for (var id in PRODUCT_BY_ID) {
        if (href.indexOf(id) !== -1) { product = PRODUCT_BY_ID[id]; break; }
      }
    }
    if (!product && a.classList && a.classList.contains('cta-pay-primary')) product = 'unknown';
    if (product) window.peTrack('checkout_click', { product: product });
  }, true);
})();
