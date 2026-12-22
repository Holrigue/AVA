// Génère des cas au hasard avec ui/famille/politique.js (la référence) et les écrit en JSON sur la sortie standard.
// tests/famille/test_parite.py les rejoue avec la traduction Python du gardien (scripts/fonctions/ava_famille.py)
// et exige exactement les mêmes réponses (mêmes décisions, mêmes messages, mêmes plans).
// Usage : node tests/famille/parite.js [--graine N] [--familles N]
'use strict';
const P = require('../../ui/famille/politique.js');

const arg = (n, d) => { const i = process.argv.indexOf(n); return i > 0 ? Number(process.argv[i + 1]) : d; };
let s = arg('--graine', 20261221) >>> 0;
const rnd = () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const pick = (a) => a[Math.floor(rnd() * a.length)];
const ANNEE = 2026, DATE = new Date(ANNEE, 5, 15);
const FAMILLES = arg('--familles', 400);

function famille() {
  const n = 2 + Math.floor(rnd() * 6), membres = [];
  for (let i = 0; i < n; i++) {
    const role = i === 0 ? 'parent-admin' : pick(P.ROLES);
    const naissance = rnd() < 0.3 ? null : role === 'enfant' ? ANNEE - 5 - Math.floor(rnd() * 10) : role === 'ado' ? ANNEE - 11 - Math.floor(rnd() * 9) : ANNEE - 15 - Math.floor(rnd() * 50);
    const reglages = {};
    for (const k of ['allege', 'web', 'memoire', 'fichiers', 'documents', 'travail']) if (rnd() < 0.4) reglages[k] = rnd() < 0.5;
    if (rnd() < 0.4) reglages.filtreWeb = pick(['strict', 'modere', 'standard', 'nimporte']);
    membres.push({ id: 'm' + i, nom: 'Membre ' + i, role, naissance, reglages, suspendu: i > 0 && rnd() < 0.1 });
  }
  const appareils = [];
  for (let i = 0, k = Math.floor(rnd() * 3); i < k; i++) {
    const perso = rnd() < 0.5;
    appareils.push({ id: 'a' + i, nom: 'Appareil ' + i, type: pick(['cellulaire', 'tablette', 'ordinateur']), proprietaire: perso ? pick(membres).id : null,
      membres: perso ? [] : membres.filter(() => rnd() < 0.6).map((m) => m.id), nip: rnd() < 0.3, revoque: rnd() < 0.15 });
    if (perso) appareils[i].membres = [appareils[i].proprietaire];
  }
  const f = { membres, appareils, politique: rnd() < 0.3 ? { alerteDanger: pick(['aucune', 'signal-sans-contenu']) } : {} };
  return f;
}
function owui(f) {
  const noms = ['Famille', 'Co-parents', 'Ados', 'Enfants', 'Travail (ados)', ...f.membres.slice(0, 2).map((m) => 'Ava · réglages · ' + m.id), 'Ava · réglages · ancien'];
  const groupes = {};
  for (const n of noms) if (rnd() < 0.7) {
    const perms = {}; for (const [s, p] of Object.values(P.PERM_OWUI)) if (rnd() < 0.5) (perms[s] = perms[s] || {})[p] = rnd() < 0.7;
    groupes[n] = { perms, membres: f.membres.filter(() => rnd() < 0.4).map((m) => m.id) };
  }
  const defauts = {}; for (const [s, p] of Object.values(P.PERM_OWUI)) if (rnd() < 0.6) (defauts[s] = defauts[s] || {})[p] = rnd() < 0.6;
  return { defauts, groupes, suspendus: f.membres.filter(() => rnd() < 0.1).map((m) => m.id) };
}

const cas = [];
for (let i = 0; i < FAMILLES; i++) {
  const f = famille(), o = owui(f), ids = f.membres.map((m) => m.id), apps = (f.appareils || []).map((a) => a.id);
  const c = { f, o, effectifs: {}, peut: [], ops: {} };
  for (const id of ids) c.effectifs[id] = P.reglagesEffectifs(f, id, DATE);
  for (let k = 0; k < 25; k++) {
    const action = pick([...P.ACTIONS, 'inconnue']), acteur = pick([...ids, 'x']);
    const cible = action.includes('appareil') ? pick([...apps, 'zz']) : pick([...ids, 'x', null]);
    const extra = action === 'ajouter-membre' ? { role: pick(P.ROLES) } : undefined;
    c.peut.push({ acteur, action, cible, extra: extra || null, r: P.peutFaire(f, acteur, action, cible, extra) });
  }
  const a = pick(ids), b = pick(ids);
  c.ops.role = { a, b, role: pick([...P.ROLES, 'roi']), r: null };
  c.ops.role.r = P.changerRole(f, a, b, c.ops.role.role, DATE);
  const ch = {}; for (const k of ['web', 'allege', 'filtreWeb', 'travail', 'documents', 'memoire']) if (rnd() < 0.5) ch[k] = k === 'filtreWeb' ? pick(['strict', 'modere', 'standard']) : rnd() < 0.5;
  if (rnd() < 0.05) ch.pirate = true;
  c.ops.reglages = { a, b, ch, r: P.modifierReglages(f, a, b, ch, DATE) };
  const oui = rnd() < 0.7; c.ops.suspendre = { a, b, oui, r: P.suspendre(f, a, b, oui) };
  const nv = { id: rnd() < 0.1 ? ids[0] : 'n1', nom: 'Nouveau', role: pick([...P.ROLES, 'roi']), naissance: rnd() < 0.3 ? null : ANNEE - Math.floor(rnd() * 60) };
  c.ops.ajouter = { a, nv, r: P.ajouterMembre(f, a, nv, DATE) };
  const pol = pick(['aucune', 'signal-sans-contenu', 'tout']); c.ops.politique = { a, pol, r: P.choisirPolitique(f, a, { alerteDanger: pol }) };
  const ap = { id: rnd() < 0.1 && apps.length ? apps[0] : 'nouvel', nom: 'Tablette', type: pick(['tablette', 'cellulaire', 'grille-pain']), proprietaire: rnd() < 0.5 ? pick([...ids, 'x']) : null, membres: ids.filter(() => rnd() < 0.5), nip: rnd() < 0.3 };
  c.ops.appareil = { a, ap, r: P.ajouterAppareil(f, a, ap) };
  const ra = pick([...apps, 'zz']); c.ops.revoquer = { a, ap: ra, r: P.revoquerAppareil(f, a, ra) };
  c.acces = []; for (const x of [...apps, 'zz']) for (const id of [...ids, 'x']) c.acces.push({ ap: x, id, r: P.accesAppareil(f, x, id) });
  c.nip = (f.appareils || []).map((x) => P.nipRequis(f, x));
  c.alerte = []; for (const id of [...ids, 'x']) for (const cat of [...P.CATEGORIES_DANGER, 'autre']) c.alerte.push({ id, cat, r: P.alerteDanger(f, id, cat) });
  c.valider = P.valider(f, DATE);
  c.voulu = P.etatVoulu(f, DATE);
  c.plan = P.planOWUI(f, o, DATE);
  c.apres = P.appliquerPlanSimule(o, c.plan);
  c.permissions = {}; for (const id of ids) for (const k of Object.keys(P.PERM_OWUI)) c.permissions[id + '/' + k] = P.permissionOWUI(c.apres, id, k);
  cas.push(c);
}
process.stdout.write(JSON.stringify({ annee: ANNEE, cas }));
