/* Ava — amorce chargée par Open WebUI (/static/loader.js). Elle charge l'habillage (ava-ui.css + ava-ui.js).
   R12 (audit du 2026-12-16) : la version est l'empreinte du contenu, écrite au déploiement par scripts/deploy-ui.ps1.
   Les fichiers restent donc en cache tant qu'ils ne changent pas, et une mise à jour arrive tout de suite.
   Sans déploiement (valeur de base), un paramètre qui change chaque minute sert de secours. */
(function () {
  var V = '__AVA_UI_VERSION__';
  var v = V.indexOf('__') === 0 ? 'm' + Math.floor(Date.now() / 60000) : V;
  var l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/static/ava-ui.css?v=' + v;
  document.head.appendChild(l);
  var s = document.createElement('script'); s.src = '/static/ava-ui.js?v=' + v; s.defer = true;
  document.head.appendChild(s);
})();
