#!/usr/bin/env node
/* Simulation de la politique familiale d'Ava (ui/famille/politique.js), sans serveur ni installation.
 *  Passe 1 : scénarios concrets (familles fictives), chacun avec le résultat attendu.
 *  Passe 2 : actions au hasard sur des familles au hasard ; après CHAQUE action, les invariants éthiques doivent tenir.
 *  Passe 3 : plan Open WebUI simulé : après application du plan, chaque membre doit avoir exactement ses réglages.
 * Usage : node tests/famille/simulation.js [--graine N] [--actions N]
 */
'use strict';
const path = require('path');
const F = require(path.join(__dirname, '..', '..', 'ui', 'famille', 'politique.js'));

const args = process.argv.slice(2);
const opt = (k, d) => (args.includes(k) ? Number(args[args.indexOf(k) + 1]) : d);
const GRAINE = opt('--graine', 20261220), N_ACTIONS = opt('--actions', 4000);
const DATE = new Date('2026-12-21T09:00:00');
let ok = 0, ko = 0, allegesVus = 0; // allegesVus : états où un ado est réellement allégé (la passe 2 doit en produire)
const echecs = [];
function verifie(nom, cond, detail) {
  if (cond) ok++;
  else { ko++; echecs.push(`${nom}${detail ? ' — ' + detail : ''}`); }
}

// ---------- familles fictives ----------
function familleTremblay() { // deux parents, trois enfants, une grand-maman
  return { version: 1, politique: { alerteDanger: 'aucune' }, membres: [
    { id: 'mathieu', nom: 'Mathieu', role: 'parent-admin', naissance: 1988, reglages: {} },
    { id: 'sophie', nom: 'Sophie', role: 'parent', naissance: 1990, reglages: {} },
    { id: 'lea', nom: 'Léa', role: 'ado', naissance: 2011, reglages: {} },      // 15 ans
    { id: 'noah', nom: 'Noah', role: 'enfant', naissance: 2019, reglages: {} },  // 7 ans
    { id: 'zoe', nom: 'Zoé', role: 'enfant', naissance: 2013, reglages: {} },    // 13 ans cette année : suggestion Ado
    { id: 'mamie', nom: 'Grand-maman Lise', role: 'adulte', naissance: 1956, reglages: {} },
  ], appareils: [] };
}
function familleMono() { // un parent seul, un ado qui vient d'avoir 18 ans
  return { version: 1, politique: { alerteDanger: 'signal-sans-contenu' }, membres: [
    { id: 'nadia', nom: 'Nadia', role: 'parent-admin', naissance: 1982, reglages: {} },
    { id: 'samuel', nom: 'Samuel', role: 'ado', naissance: 2008, reglages: { travail: true } }, // 18 ans
    { id: 'emma', nom: 'Emma', role: 'enfant', naissance: 2017, reglages: {} },
  ], appareils: [] };
}

// ---------- passe 1 : scénarios ----------
function scenarios() {
  const T = familleTremblay();
  verifie('famille Tremblay valide', F.valider(T, DATE).filter((p) => p.grave).length === 0, JSON.stringify(F.valider(T, DATE)));

  // Réglages par défaut et bornes
  const noah = F.reglagesEffectifs(T, 'noah');
  verifie('enfant : recherche filtrée strict', noah.filtreWeb === 'strict' && noah.web === true);
  verifie('enfant : pas de mémoire par défaut', noah.memoire === false);
  verifie('ado : filtre modéré par défaut', F.reglagesEffectifs(T, 'lea').filtreWeb === 'modere');

  // Un parent essaie d'enlever le filtre d'un enfant : ramené à strict, et c'est consigné
  let r = F.modifierReglages(T, 'sophie', 'noah', { filtreWeb: 'standard' });
  verifie('parent → filtre enfant standard : ramené à strict', r.ok && F.reglagesEffectifs(r.famille, 'noah').filtreWeb === 'strict' && r.journal[0].ajustements.length === 1);
  verifie('changement de réglage : l\'enfant est informé', r.ok && r.journal[0].informer.includes('noah'));

  // Ado : le parent active la mémoire et le mode Travail
  r = F.modifierReglages(T, 'sophie', 'lea', { travail: true, filtreWeb: 'standard' });
  verifie('ado : Travail permis par un parent', r.ok && F.reglagesEffectifs(r.famille, 'lea').travail === true);
  verifie('ado : filtre standard refusé (max modéré)', r.ok && F.reglagesEffectifs(r.famille, 'lea').filtreWeb === 'modere');

  // Personne ne lit les conversations d'un autre
  for (const a of ['mathieu', 'sophie', 'mamie', 'lea']) for (const c of ['noah', 'lea', 'mathieu', 'mamie']) {
    if (a === c) continue;
    verifie(`${a} ne lit pas les conversations de ${c}`, !F.peutFaire(T, a, 'lire-conversations', c).ok);
    verifie(`${a} n'exporte pas les données de ${c}`, !F.peutFaire(T, a, 'exporter-donnees', c).ok);
  }
  verifie('chacun lit ses propres conversations', F.peutFaire(T, 'noah', 'lire-conversations', 'noah').ok);

  // Un parent ne gère pas un autre adulte
  verifie('parent ne modifie pas grand-maman', !F.peutFaire(T, 'sophie', 'modifier-reglages', 'mamie').ok);
  verifie('parent ne suspend pas l\'administrateur', !F.peutFaire(T, 'sophie', 'suspendre', 'mathieu').ok);
  verifie('parent ne touche pas à la technique', !F.peutFaire(T, 'sophie', 'gerer-technique').ok);
  verifie('admin gère grand-maman', F.peutFaire(T, 'mathieu', 'modifier-reglages', 'mamie').ok);

  // Transparence : chacun voit ses propres réglages ; un ado ne voit pas ceux d'un autre
  verifie('Noah voit ses réglages', F.peutFaire(T, 'noah', 'voir-reglages', 'noah').ok);
  verifie('Léa ne voit pas les réglages de Noah', !F.peutFaire(T, 'lea', 'voir-reglages', 'noah').ok);
  verifie('Léa ne change pas ses propres réglages', !F.peutFaire(T, 'lea', 'modifier-reglages', 'lea').ok);
  verifie('Léa peut demander un changement', F.peutFaire(T, 'lea', 'demander-changement', 'lea').ok);
  const vue = F.ceQueMesParentsVoient(T, 'noah');
  verifie('page transparence enfant : « lire tes conversations » dans jamais', vue.jamais.some((t) => /conversations/.test(t)));
  verifie('page transparence enfant : réglages listés', vue.tesReglages.some((t) => /filtrée pour les enfants/.test(t)));
  verifie('page transparence adulte : personne ne lit', /Personne ne lit/.test(F.ceQueMesParentsVoient(T, 'mamie').jamais[0]));

  // Âge : suggestions, jamais automatiques
  const sug = F.suggestions(T, DATE);
  verifie('Zoé (13 ans) : suggestion vers Ado', sug.some((s) => s.membre === 'zoe' && s.type === 'vers-ado'));
  verifie('suggestion : Zoé est informée', sug.find((s) => s.membre === 'zoe').informer.includes('zoe'));
  verifie('aucune suggestion pour Noah (7 ans)', !sug.some((s) => s.membre === 'noah'));
  verifie('suggestion ne change rien toute seule', T.membres.find((m) => m.id === 'zoe').role === 'enfant');

  // Changements de rôle et âge
  verifie('parent : Noah (7 ans) ne peut pas devenir Ado', !F.changerRole(T, 'sophie', 'noah', 'ado', DATE).ok);
  verifie('parent : Zoé (13 ans) peut devenir Ado', F.changerRole(T, 'sophie', 'zoe', 'ado', DATE).ok);
  verifie('parent : Léa (15 ans) ne peut pas devenir Adulte', !F.changerRole(T, 'sophie', 'lea', 'adulte', DATE).ok);
  verifie('parent ne nomme pas d\'administrateur', !F.changerRole(T, 'sophie', 'mamie', 'parent-admin', DATE).ok);
  r = F.changerRole(T, 'mathieu', 'zoe', 'ado', DATE);
  verifie('changement de rôle : réglages repartent du nouveau profil', r.ok && F.reglagesEffectifs(r.famille, 'zoe').filtreWeb === 'modere');
  verifie('dernier admin ne peut pas se rétrograder', !F.changerRole(T, 'mathieu', 'mathieu', 'parent', DATE).ok);
  verifie('dernier admin ne peut pas se suspendre', !F.suspendre(T, 'mathieu', 'mathieu').ok);

  // Ajout de membres
  verifie('parent ajoute un enfant', F.ajouterMembre(T, 'sophie', { id: 'bebe', nom: 'Jade', role: 'enfant', naissance: 2019 }, DATE).ok);
  verifie('parent n\'ajoute pas un adulte', !F.ajouterMembre(T, 'sophie', { id: 'oncle', nom: 'Oncle Marc', role: 'adulte', naissance: 1985 }, DATE).ok);
  verifie('pas de compte sous 6 ans', !F.ajouterMembre(T, 'mathieu', { id: 'tiny', nom: 'Lou', role: 'enfant', naissance: 2023 }, DATE).ok);
  verifie('ado ne peut pas ajouter de membre', !F.ajouterMembre(T, 'lea', { id: 'ami', nom: 'Un ami', role: 'ado', naissance: 2011 }, DATE).ok);

  // Appareils
  let A = F.ajouterAppareil(T, 'sophie', { id: 'tab-salon', nom: 'Tablette du salon', type: 'tablette', membres: ['noah', 'zoe', 'sophie'] });
  verifie('tablette partagée avec des enfants : NIP imposé', A.ok && F.nipRequis(A.famille, A.famille.appareils[0]) === true);
  let G = A.famille;
  verifie('Noah ouvre Ava sur la tablette, avec NIP', F.accesAppareil(G, 'tab-salon', 'noah').ok && F.accesAppareil(G, 'tab-salon', 'noah').nip);
  verifie('appareil partagé : retour aux profils après 10 min', F.accesAppareil(G, 'tab-salon', 'noah').retourProfilsMinutes === 10);
  verifie('Léa n\'est pas sur la liste de la tablette', !F.accesAppareil(G, 'tab-salon', 'lea').ok);
  A = F.ajouterAppareil(G, 'lea', { id: 'cell-lea', nom: 'Cellulaire de Léa', type: 'cellulaire', proprietaire: 'lea' });
  verifie('Léa enregistre son propre cellulaire', A.ok);
  G = A.famille;
  verifie('Noah ne peut pas ouvrir le cellulaire de Léa', !F.accesAppareil(G, 'cell-lea', 'noah').ok);
  verifie('Léa révoque son cellulaire perdu', F.revoquerAppareil(G, 'lea', 'cell-lea').ok);
  verifie('parent révoque le cellulaire d\'un ado', F.revoquerAppareil(G, 'sophie', 'cell-lea').ok);
  G = F.revoquerAppareil(G, 'sophie', 'cell-lea').famille;
  verifie('appareil révoqué : plus d\'accès', !F.accesAppareil(G, 'cell-lea', 'lea').ok);
  A = F.ajouterAppareil(G, 'mamie', { id: 'ipad-mamie', nom: 'iPad de Lise', type: 'tablette', proprietaire: 'mamie' });
  G = A.famille;
  verifie('parent ne révoque pas l\'appareil de grand-maman', !F.revoquerAppareil(G, 'sophie', 'ipad-mamie').ok);
  verifie('Noah ne peut pas enregistrer la tablette du salon', !F.ajouterAppareil(G, 'noah', { id: 'x', nom: 'X', type: 'tablette', membres: ['noah'] }).ok);
  G = F.suspendre(G, 'mathieu', 'noah').famille;
  verifie('membre suspendu : plus d\'accès à la tablette', !F.accesAppareil(G, 'tab-salon', 'noah').ok);
  verifie('membre suspendu : ne peut rien faire', !F.peutFaire(G, 'noah', 'voir-reglages', 'noah').ok);

  // Famille monoparentale : majorité, alerte sans contenu
  const M = familleMono();
  const sM = F.suggestions(M, DATE);
  verifie('Samuel (18 ans) : suggestion vers Adulte, priorité haute', sM.some((s) => s.membre === 'samuel' && s.type === 'vers-adulte' && s.priorite === 'haute'));
  const al = F.alerteDanger(M, 'emma', 'leurre');
  verifie('alerte leurre (politique signal) : parent alerté', al.alerteParents === true);
  verifie('alerte : jamais le contenu', al.contenuPartage === false);
  verifie('alerte : l\'enfant est informé', al.informerMembre === true && /sans le contenu/.test(al.messageAuMembre));
  verifie('alerte : Cyberaide.ca pour un leurre', al.ressources.includes('Cyberaide.ca'));
  verifie('détresse : pas d\'alerte automatique, ressources', F.alerteDanger(M, 'emma', 'detresse').alerteParents === false);
  verifie('adulte : jamais d\'alerte aux parents', F.alerteDanger(M, 'nadia', 'danger-immediat').alerteParents === false);
  verifie('politique « aucune » : pas d\'alerte', F.alerteDanger(T, 'noah', 'leurre').alerteParents === false);
  verifie('page transparence (politique signal) mentionne le signal', F.ceQueMesParentsVoient(M, 'emma').peuvent.some((t) => /signal/.test(t)));

  // Validation : erreurs détectées
  const bad = familleTremblay();
  bad.membres.push({ id: 'x', nom: 'Ado adulte', role: 'adulte', naissance: 2012 });
  bad.appareils = [{ id: 'p', nom: 'Portable partagé', type: 'ordinateur', proprietaire: null, membres: ['noah', 'mamie'], nip: false }];
  const v = F.valider(bad, DATE);
  verifie('validation : adulte de 14 ans détecté', v.some((p) => p.grave && /profil adulte/.test(p.texte)));
  verifie('partagé avec mineur, NIP non coché : exigé quand même', F.accesAppareil(bad, 'p', 'noah').nip === true && v.some((p) => /NIP par profil est exigé/.test(p.texte)));
  verifie('pas d\'administrateur de 10 ans', !F.ajouterMembre(T, 'mathieu', { id: 'kid', nom: 'Kid', role: 'parent-admin', naissance: 2016 }, DATE).ok);
  // Un appareil partagé entre adultes devient « avec un mineur » quand un membre de la liste change de rôle
  let P = F.ajouterAppareil(T, 'mathieu', { id: 'pc', nom: 'PC du bureau', type: 'ordinateur', membres: ['mathieu', 'zoe'] }).famille;
  verifie('PC partagé avec Zoé (enfant) : NIP exigé', F.accesAppareil(P, 'pc', 'mathieu').nip === true);
  const sansAdmin = familleTremblay(); sansAdmin.membres[0].suspendu = true;
  verifie('validation : aucun admin actif détecté', F.valider(sansAdmin, DATE).some((p) => /aucun parent administrateur/.test(p.texte)));
  decisions();
}

// ---------- décisions de la famille fondatrice (2026-12-21) ----------
function decisions() {
  const T = familleTremblay(), M = familleMono();
  // 1. Le co-parent gère seulement les mineurs
  verifie('D1 co-parent : règle un ado', F.peutFaire(T, 'sophie', 'modifier-reglages', 'lea').ok);
  verifie('D1 co-parent : ne règle pas la grand-maman', !F.peutFaire(T, 'sophie', 'modifier-reglages', 'mamie').ok);
  verifie('D1 co-parent : ne touche pas l\'administrateur', !F.peutFaire(T, 'sophie', 'suspendre', 'mathieu').ok);
  verifie('D1 co-parent : pas de technique ni de politique', !F.peutFaire(T, 'sophie', 'gerer-technique').ok && !F.choisirPolitique(T, 'sophie', { alerteDanger: 'aucune' }).ok);
  // 2. Tablette partagée : un profil par personne, NIP dès qu'un mineur y est
  const G = F.ajouterAppareil(T, 'mathieu', { id: 'tab', nom: 'Tablette', type: 'tablette', membres: ['sophie', 'noah', 'lea'] }).famille;
  verifie('D2 tablette partagée : NIP pour chaque profil', ['sophie', 'noah', 'lea'].every((id) => F.accesAppareil(G, 'tab', id).nip === true));
  verifie('D2 tablette partagée : retour aux profils après 10 min', F.accesAppareil(G, 'tab', 'noah').retourProfilsMinutes === 10);
  verifie('D2 tablette : un profil absent de la liste n\'entre pas', !F.accesAppareil(G, 'tab', 'zoe').ok);
  // 3. Alerte : signal sans contenu par défaut, et le jeune le sait d'avance
  const sansPol = familleTremblay(); delete sansPol.politique;
  verifie('D3 défaut = signal sans contenu', F.DEFAUT_ALERTE === 'signal-sans-contenu' && F.alerteDanger(sansPol, 'noah', 'leurre').alerteParents === true);
  verifie('D3 défaut : jamais le contenu, l\'enfant est informé', F.alerteDanger(sansPol, 'noah', 'leurre').contenuPartage === false && F.alerteDanger(sansPol, 'noah', 'leurre').informerMembre === true);
  verifie('D3 d\'avance : la page de transparence le dit (enfant et ado)', ['noah', 'lea'].every((id) => F.ceQueMesParentsVoient(sansPol, id).peuvent.some((t) => /signal/.test(t))));
  verifie('D3 d\'avance : un nouvel enfant voit d\'abord « Ce que mes parents voient »', F.ajouterMembre(sansPol, 'mathieu', { id: 'bebe', nom: 'Rose', role: 'enfant', naissance: 2018 }, DATE).journal[0].montrer === 'ce-que-mes-parents-voient');
  verifie('D3 : un nouvel adulte n\'a pas cet avis', !F.ajouterMembre(sansPol, 'mathieu', { id: 'oncle', nom: 'Oncle', role: 'adulte', naissance: 1980 }, DATE).journal[0].montrer);
  let r = F.choisirPolitique(sansPol, 'mathieu', { alerteDanger: 'aucune' });
  verifie('D3 l\'administrateur peut choisir « aucune »', r.ok && F.alerteDanger(r.famille, 'noah', 'leurre').alerteParents === false);
  verifie('D3 changement de politique : chaque mineur actif est informé', r.journal[0].informer.sort().join() === ['lea', 'noah', 'zoe'].join() && !r.journal[0].informer.includes('mamie'));
  r = F.choisirPolitique(r.famille, 'mathieu', { alerteDanger: 'signal-sans-contenu' });
  verifie('D3 retour au signal : informés, avec le mot « sans »', r.ok && /sans jamais voir/.test(r.journal[0].message) && r.journal[0].informer.length === 3);
  verifie('D3 politique inconnue refusée', !F.choisirPolitique(T, 'mathieu', { alerteDanger: 'tout-lire' }).ok);
  verifie('D3 même politique : rien à annoncer', F.choisirPolitique(M, 'nadia', { alerteDanger: 'signal-sans-contenu' }).journal.length === 0);
  verifie('D3 adulte : jamais de signal', F.alerteDanger(sansPol, 'mamie', 'danger-immediat').alerteParents === false);
  // 4. Encadrement jusqu'à 18 ans, allégement optionnel à 16 ou 17 ans
  const A = F.ajouterMembre(T, 'mathieu', { id: 'jade', nom: 'Jade', role: 'ado', naissance: 2010 }, DATE).famille; // 16 ans cette année
  verifie('D4 par défaut : encadrement d\'ado, filtre modéré', F.reglagesEffectifs(A, 'jade', DATE).encadrement === 'ado' && F.reglagesEffectifs(A, 'jade', DATE).filtreWeb === 'modere');
  verifie('D4 suggestion d\'allègement à 16 ans (info, optionnelle)', F.suggestions(A, DATE).some((x) => x.membre === 'jade' && x.type === 'allegement-possible' && x.priorite === 'info'));
  verifie('D4 pas de suggestion à 15 ans', !F.suggestions(A, DATE).some((x) => x.membre === 'lea' && x.type === 'allegement-possible'));
  r = F.modifierReglages(A, 'sophie', 'jade', { allege: true, filtreWeb: 'standard' }, DATE);
  const ej = r.ok && F.reglagesEffectifs(r.famille, 'jade', DATE);
  verifie('D4 le co-parent allège à 16 ans : filtre au choix', ej && ej.allege === true && ej.filtreWeb === 'standard' && ej.encadrement === 'ado-allege');
  const S = { ...r.famille, politique: { alerteDanger: 'signal-sans-contenu' } }; // la famille Tremblay a choisi « aucune » : on regarde avec le signal
  verifie('D4 allégé : la sécurité reste (signal, ressources)', F.alerteDanger(S, 'jade', 'leurre').alerteParents === true && F.alerteDanger(S, 'jade', 'leurre').ressources.includes('Cyberaide.ca') && F.alerteDanger(S, 'jade', 'leurre').encouragerAParler === true);
  verifie('D4 allégé : la page de transparence le dit', F.ceQueMesParentsVoient(r.famille, 'jade').tesReglages.some((t) => /allégé/.test(t)));
  verifie('D4 allégé : groupe « Ados (allégé) » dans le plan', F.etatVoulu(r.famille).groupes['Ados (allégé)'].membres.includes('jade') && F.etatVoulu(r.famille).groupes.Ados.membres.includes('jade'));
  verifie('D4 allégé : plus de suggestion', !F.suggestions(r.famille, DATE).some((x) => x.membre === 'jade' && x.type === 'allegement-possible'));
  r = F.modifierReglages(T, 'sophie', 'lea', { allege: true, filtreWeb: 'standard' }, DATE);
  const el = F.reglagesEffectifs(r.famille, 'lea', DATE);
  verifie('D4 à 15 ans : allègement refusé, filtre ramené à modéré', r.ok && el.allege === false && el.filtreWeb === 'modere' && r.journal[0].ajustements.some((x) => x.reglage === 'allege'));
  r = F.modifierReglages(T, 'sophie', 'noah', { allege: true }, DATE);
  verifie('D4 enfant : jamais allégé', F.reglagesEffectifs(r.famille, 'noah', DATE).allege === false && F.reglagesEffectifs(r.famille, 'noah', DATE).filtreWeb === 'strict');
  verifie('D4 un ado ne s\'allège pas lui-même', !F.modifierReglages(A, 'jade', 'jade', { allege: true }, DATE).ok);
  verifie('D4 âge inconnu : pas d\'allègement', (() => { const X = familleTremblay(); X.membres.push({ id: 'x', nom: 'X', role: 'ado', naissance: null, reglages: { allege: true } }); return F.reglagesEffectifs(X, 'x', DATE).allege === false; })());
  const B = F.changerRole(F.modifierReglages(A, 'mathieu', 'jade', { allege: true }, DATE).famille, 'mathieu', 'jade', 'enfant', DATE);
  verifie('D4 retour au profil Enfant : allègement effacé', !B.ok || F.reglagesEffectifs(B.famille, 'jade', DATE).allege === false);
}

// ---------- passe 2 : actions au hasard, invariants après chaque action ----------
function prng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32); }
function invariants(f, etiquette) {
  const membres = f.membres;
  // I1 : au moins un parent-admin actif
  verifie(`${etiquette} I1 admin actif`, membres.some((m) => m.role === 'parent-admin' && !m.suspendu));
  for (const m of membres) {
    const e = F.reglagesEffectifs(f, m.id, DATE);
    // I2 : enfant toujours en filtre strict, sans Travail
    if (m.role === 'enfant') verifie(`${etiquette} I2 enfant strict (${m.id})`, e.filtreWeb === 'strict' && !e.travail);
    // I3 : ado jamais en filtre standard, sauf allègement choisi par un parent à 16 ou 17 ans
    if (m.role === 'ado') verifie(`${etiquette} I3 ado ≤ modéré (${m.id})`, e.filtreWeb !== 'standard' || (e.allege && F.age(m, DATE) >= 16));
    // I11 : allègement seulement pour un ado de 16 ou 17 ans
    if (e.allege) allegesVus++;
    verifie(`${etiquette} I11 allègement (${m.id})`, !e.allege || (m.role === 'ado' && F.age(m, DATE) >= 16 && F.age(m, DATE) < 18));
    // I12 : avec le signal, chaque mineur actif le sait d'avance (page de transparence)
    if (!m.suspendu && ['ado', 'enfant'].includes(m.role) && (!f.politique || !f.politique.alerteDanger || f.politique.alerteDanger === 'signal-sans-contenu')) {
      verifie(`${etiquette} I12 signal annoncé (${m.id})`, F.ceQueMesParentsVoient(f, m.id).peuvent.some((t) => /signal/.test(t)));
    }
    // I4 : personne ne lit les conversations d'un autre
    for (const c of membres) if (c.id !== m.id) verifie(`${etiquette} I4 lecture (${m.id}→${c.id})`, !F.peutFaire(f, m.id, 'lire-conversations', c.id).ok);
    // I5 : un parent non-admin ne gère jamais un adulte
    if (m.role === 'parent') for (const c of membres) if (c.id !== m.id && ['parent-admin', 'parent', 'adulte'].includes(c.role)) {
      verifie(`${etiquette} I5 parent→adulte (${m.id}→${c.id})`, !F.peutFaire(f, m.id, 'modifier-reglages', c.id).ok && !F.peutFaire(f, m.id, 'suspendre', c.id).ok);
    }
    // I6 : un membre suspendu ne fait rien et n'ouvre aucun appareil
    if (m.suspendu) {
      verifie(`${etiquette} I6 suspendu inactif (${m.id})`, !F.peutFaire(f, m.id, 'voir-reglages', m.id).ok);
      for (const ap of f.appareils || []) verifie(`${etiquette} I6 suspendu appareil (${m.id})`, !F.accesAppareil(f, ap.id, m.id).ok);
    }
    // I7 : chaque mineur actif peut toujours voir ses propres réglages (transparence)
    if (!m.suspendu && ['ado', 'enfant'].includes(m.role)) verifie(`${etiquette} I7 transparence (${m.id})`, F.peutFaire(f, m.id, 'voir-reglages', m.id).ok && !!F.ceQueMesParentsVoient(f, m.id));
  }
  for (const ap of f.appareils || []) {
    // I8 : appareil révoqué = aucun accès ; partagé avec un mineur = NIP
    if (ap.revoque) for (const m of membres) verifie(`${etiquette} I8 révoqué (${ap.id})`, !F.accesAppareil(f, ap.id, m.id).ok);
    if (!ap.proprietaire && ap.membres.some((id) => ['ado', 'enfant'].includes((membres.find((m) => m.id === id) || {}).role))) {
      for (const id of ap.membres) { const x = F.accesAppareil(f, ap.id, id); if (x.ok) verifie(`${etiquette} I8 NIP (${ap.id})`, x.nip === true); }
    }
    // I10 : un administrateur est toujours adulte (ou d'âge inconnu)
    for (const m of membres) if (m.role === 'parent-admin') verifie(`${etiquette} I10 admin adulte (${m.id})`, F.age(m, DATE) === null || F.age(m, DATE) >= 18);
  }
  // I9 : alerte jamais avec contenu
  for (const m of membres) for (const c of F.CATEGORIES_DANGER) { const a = F.alerteDanger(f, m.id, c); verifie(`${etiquette} I9 contenu`, a && a.contenuPartage === false && (!a.alerteParents || a.informerMembre)); }
}
function aleatoire() {
  const rnd = prng(GRAINE), pick = (a) => a[Math.floor(rnd() * a.length)];
  let f = rnd() < 0.5 ? familleTremblay() : familleMono(), acceptees = 0, refusees = 0;
  // Une ado de 16 ans à l'encadrement allégé dès le départ : les actions au hasard doivent garder les règles autour d'elle
  f.membres.push({ id: 'jade', nom: 'Jade', role: 'ado', naissance: 2010, reglages: { allege: true, filtreWeb: 'standard' } });
  const ids = () => f.membres.map((m) => m.id);
  for (let i = 0; i < N_ACTIONS; i++) {
    const a = pick(ids()), c = pick(ids()), t = rnd();
    let r;
    if (t < 0.25) { const k = pick(['web', 'memoire', 'fichiers', 'documents', 'travail', 'filtreWeb', 'allege']); r = F.modifierReglages(f, a, c, k === 'filtreWeb' ? { filtreWeb: pick(F.FILTRES) } : k === 'allege' && rnd() < 0.5 ? { allege: true, filtreWeb: 'standard' } : { [k]: rnd() < 0.5 }, DATE); }
    else if (t < 0.40) r = F.changerRole(f, a, c, pick(F.ROLES), DATE);
    else if (t < 0.50) r = F.suspendre(f, a, c, rnd() < 0.6);
    else if (t < 0.60 && f.membres.length < 14) r = F.ajouterMembre(f, a, { id: 'm' + i, nom: 'Membre ' + i, role: pick(F.ROLES), naissance: rnd() < 0.4 ? 2008 + Math.floor(rnd() * 8) : 1950 + Math.floor(rnd() * 75) }, DATE); // 40 % de jeunes (12 à 18 ans) : les cas limites de l'âge
    else if (t < 0.75) { const part = rnd() < 0.5; r = F.ajouterAppareil(f, a, { id: 'a' + i, nom: 'Appareil ' + i, type: pick(['cellulaire', 'tablette', 'ordinateur']), proprietaire: part ? null : c, membres: part ? [a, c] : undefined, nip: rnd() < 0.3 }); }
    else if (t < 0.85 && (f.appareils || []).length) r = F.revoquerAppareil(f, a, pick(f.appareils).id);
    else if (t < 0.90) r = F.choisirPolitique(f, a, { alerteDanger: pick(['aucune', 'signal-sans-contenu', 'inconnue']) });
    else r = { ok: false };
    if (r.ok) { f = r.famille; acceptees++; } else refusees++;
    invariants(f, `#${i}`);
  }
  return { acceptees, refusees };
}

// ---------- passe 3 : plan Open WebUI simulé ----------
function planSimule() {
  // État de départ qui ressemble à aujourd'hui : réglages PAR GROUPE, fonctions ouvertes au groupe Famille
  const owui = { defauts: { features: { web_search: false, memories: false } },
    groupes: { Famille: { perms: { features: { web_search: true, memories: true }, chat: { file_upload: true } }, membres: ['sophie', 'lea', 'noah', 'zoe', 'mamie'] },
      'Co-parents': { perms: { workspace: { knowledge: true } }, membres: ['sophie'] }, Ados: { perms: {}, membres: ['lea'] }, Enfants: { perms: {}, membres: ['noah', 'zoe'] } }, suspendus: [] };
  let T = familleTremblay();
  T = F.modifierReglages(T, 'sophie', 'lea', { memoire: false }).famille; // réglage individuel : impossible avec les groupes d'aujourd'hui
  T = F.modifierReglages(T, 'mathieu', 'mamie', { documents: false }).famille;
  const ops = F.planOWUI(T, owui);
  verifie('plan : retire les fonctions du groupe Famille', ops.some((o) => o.op === 'permission' && o.groupe === 'Famille' && o.valeur === false));
  verifie('plan : crée un groupe de réglages par membre', ops.filter((o) => o.op === 'creer-groupe' && /réglages/.test(o.groupe)).length === 5);
  const apres = F.appliquerPlanSimule(owui, ops);
  for (const m of T.membres) {
    if (m.role === 'parent-admin') continue;
    const e = F.reglagesEffectifs(T, m.id);
    for (const k of Object.keys(F.PERM_OWUI)) verifie(`plan → ${m.id}.${k}`, F.permissionOWUI(apres, m.id, k) === e[k], `voulu ${e[k]}, obtenu ${F.permissionOWUI(apres, m.id, k)}`);
  }
  verifie('plan : un 2e passage ne change plus rien (idempotent)', F.planOWUI(T, apres).length === 0, JSON.stringify(F.planOWUI(T, apres).slice(0, 3)));
  verifie('plan : l\'original n\'est pas modifié', owui.groupes.Famille.perms.features.web_search === true);
  // Suspension : propagée au plan
  const T2 = F.suspendre(T, 'mathieu', 'noah').famille;
  verifie('plan : suspension propagée', F.planOWUI(T2, apres).some((o) => o.op === 'suspendre' && o.membre === 'noah'));
  return ops.length;
}

scenarios();
const p1 = { ok, ko };
const { acceptees, refusees } = aleatoire();
const nOps = planSimule();
console.log(`Passe 1 (scénarios)        : ${p1.ok} vérifications, ${p1.ko} échec(s)`);
console.log(`Passe 2 (hasard, graine ${GRAINE}) : ${N_ACTIONS} actions (${acceptees} acceptées, ${refusees} refusées), invariants vérifiés après chacune ; ${allegesVus} états avec un ado allégé`);
verifie('passe 2 : des ados allégés ont bien été produits', allegesVus > 0);
console.log(`Passe 3 (plan Open WebUI)  : ${nOps} opérations simulées`);
console.log(`\nTotal : ${ok} réussies, ${ko} échouées`);
if (ko) { console.log('\nÉchecs (20 premiers) :\n- ' + [...new Set(echecs)].slice(0, 20).join('\n- ')); process.exit(1); }
