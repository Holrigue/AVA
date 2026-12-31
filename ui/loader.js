/* Ava — amorce chargée par Open WebUI (/static/loader.js). Elle charge l'habillage (ava-ui.css + ava-ui.js).
   R12 (audit du 2026-12-16) : la version est l'empreinte du contenu, écrite au déploiement par scripts/deploy-ui.ps1.
   Les fichiers restent donc en cache tant qu'ils ne changent pas, et une mise à jour arrive tout de suite.
   Sans déploiement (valeur de base), un paramètre qui change chaque minute sert de secours. */
(function () {
  // Réglages d'interface par défaut d'Ava, pour toute la famille. Le choix fait par une personne dans ses réglages passe avant.
  // insertFollowUpPrompt : toucher une suggestion sous une réponse met la phrase au complet dans la zone de texte, sans
  // l'envoyer (Open WebUI l'enverrait tout de suite). Ici et non dans ava-ui.js : l'application lit ces réglages très tôt.
  var DEFAUT = { insertFollowUpPrompt: true };
  var natif = window.fetch;
  window.fetch = function (input, init) {
    var rep = natif.apply(this, arguments), config, reglages;
    try {
      var u = new URL(typeof input === 'string' ? input : (input && (input.url || input.href)) || '', location.href);
      var get = String((init && init.method) || (input && input.method) || 'GET').toUpperCase() === 'GET' && u.origin === location.origin;
      config = get && u.pathname === '/api/config';
      reglages = get && u.pathname === '/api/v1/users/user/settings' && !u.search; // « ?raw=true » : les choix de la personne, tels quels
    } catch (e) {}
    if (!config && !reglages) return rep;
    return rep.then(function (r) {
      if (!r.ok) return r;
      return r.clone().json().then(function (d) {
        if (config) { d.ui = d.ui || {}; d.ui.default_interface_settings = Object.assign({}, DEFAUT, d.ui.default_interface_settings); }
        else { d = d || {}; d.ui = Object.assign({}, DEFAUT, d.ui); }
        var h = new Headers(r.headers); h.delete('content-length'); h.delete('content-encoding');
        return new Response(JSON.stringify(d), { status: r.status, statusText: r.statusText, headers: h });
      }).catch(function () { return r; });
    });
  };
})();
(function () {
  var V = '__AVA_UI_VERSION__';
  var v = V.indexOf('__') === 0 ? 'm' + Math.floor(Date.now() / 60000) : V;
  var l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/static/ava-ui.css?v=' + v;
  document.head.appendChild(l);
  var s = document.createElement('script'); s.src = '/static/ava-ui.js?v=' + v; s.defer = true;
  document.head.appendChild(s);
})();
// Ouverture lente (2026-12-31) : après 3 s sur l'écran de démarrage, on dit pourquoi. La toute première fois, l'appareil
// télécharge environ 2,5 Mo d'interface, puis la garde. Ici et non dans ava-ui.js, qui n'est pas encore arrivé à ce moment-là.
(function () {
  var ecran = document.getElementById('splash-screen'); if (!ecran) return;
  var deja = true, en = false;
  try { deja = !!(localStorage.getItem('ava-ouverte') || localStorage.getItem('token')); en = /^en/i.test(localStorage.getItem('locale') || navigator.language || ''); } catch (e) {}
  var t0 = Date.now(), mot = null;
  var suivi = setInterval(function () {
    if (!ecran.isConnected) { clearInterval(suivi); try { localStorage.setItem('ava-ouverte', '1'); } catch (e) {} return; }
    if (mot || Date.now() - t0 < 3000) return;
    mot = document.createElement('p'); mot.id = 'ava-ouverture'; mot.setAttribute('role', 'status');
    mot.style.cssText = 'position:absolute;left:24px;right:24px;bottom:16%;max-width:420px;margin:0 auto;text-align:center;font:500 16px/1.5 system-ui,sans-serif;color:' + (document.documentElement.classList.contains('dark') ? '#ECEFE4' : '#2B3024');
    mot.textContent = deja ? (en ? 'Ava is opening. Your connection seems a bit slow.' : 'Ava s\u2019ouvre. La connexion semble un peu lente.')
      : (en ? 'First time on this device: Ava is downloading her interface. Next time will be faster.' : 'Première ouverture sur cet appareil : Ava télécharge son interface. La prochaine fois, ce sera plus rapide.');
    ecran.appendChild(mot);
  }, 300);
})();
