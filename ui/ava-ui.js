/* Ava — chargé par loader.js (ava-ui.js?t=…, jamais servi depuis le cache). Rail de gauche, fond « liquide » et fenêtre Apparence, repris du dashboard média.
   Chargé par Open WebUI via /static/loader.js (monté par docker-compose.yml : ui/loader.js → /app/build/static/loader.js).
   Ne touche à aucune donnée : uniquement l'affichage, et des préférences d'affichage dans localStorage.
   Exception en lecture seule : « Ava t'explique » envoie une demande d'explication au modèle (rien n'est enregistré dans la conversation).
   Autre exception, pour l'administrateur seulement : l'installation automatique de « Mes sources » fournie par le kit (voir ce bloc). */
/* <ava-famille> copie de ui/famille/politique.js, mise à jour par scripts/sync_famille.py : ne pas modifier ici */
/* Ava : politique familiale (membres, rôles, réglages par personne, appareils, transparence).
 *
 * Module autonome, SANS effet de bord : il ne parle à aucun serveur et n'écrit rien. Il décide seulement
 * « qui peut faire quoi », calcule les réglages effectifs, propose les changements liés à l'âge et produit
 * un plan pour Open WebUI que l'interface pourra appliquer plus tard (voir docs/FAMILLE-MEMBRES-APPAREILS.md).
 * Fonctionne dans le navigateur (window.AvaFamille) et dans Node (require), pour la simulation :
 *   node tests/famille/simulation.js
 *
 * Principes (devise d'Ava : on encadre et on accompagne) :
 *  1. Personne ne lit les conversations d'un autre membre, pas même l'administrateur.
 *  2. Tout ce qui encadre une personne lui est expliqué, avec des mots adaptés à son âge.
 *  3. L'autonomie grandit avec l'âge : Ava PROPOSE les changements, un parent décide, la personne est informée.
 *  4. Un parent gère les enfants et les ados, jamais un autre adulte.
 *  5. Une alerte de sécurité ne transmet jamais le contenu, et la personne sait qu'elle a été envoyée.
 *
 * Décisions de la famille fondatrice (2026-12-21), appliquées par défaut :
 *  - un co-parent (rôle « parent ») gère seulement les enfants et les ados ;
 *  - appareil partagé : un profil par personne, avec NIP dès qu'un mineur y a un profil ;
 *  - alerte de danger : signal SANS contenu aux parents, et le jeune le sait d'avance (page « Ce que mes parents voient »,
 *    avis à l'arrivée et à chaque changement de politique) ; l'administrateur peut choisir « aucune » ;
 *  - l'encadrement selon l'âge dure jusqu'à 18 ans ; un parent peut l'ALLÉGER à partir de l'année des 16 ans (filtre web
 *    au choix). Les protections de sécurité (leurre, détresse, ressources, alerte) ne sont jamais allégées.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AvaFamille = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const VERSION = 2;
  const ROLES = ['parent-admin', 'parent', 'adulte', 'ado', 'enfant'];
  const ADULTES = new Set(['parent-admin', 'parent', 'adulte']);
  const MINEURS = new Set(['ado', 'enfant']);
  const FILTRES = ['strict', 'modere', 'standard'];
  const TYPES_APPAREIL = ['cellulaire', 'tablette', 'ordinateur', 'tele', 'autre'];
  const ALERTES = ['aucune', 'signal-sans-contenu'];
  const CATEGORIES_DANGER = ['danger-immediat', 'detresse', 'leurre', 'intimidation'];
  const AGE_ADO = 13, AGE_ADULTE = 18, AGE_MIN_COMPTE = 6, AGE_ALLEGEMENT = 16;
  const DEFAUT_ALERTE = 'signal-sans-contenu'; // décision du 2026-12-21 ; l'administrateur peut choisir « aucune »
  const politiqueAlerte = (f) => (f && f.politique && f.politique.alerteDanger) || DEFAUT_ALERTE;

  // Réglages par défaut selon le rôle, et bornes que personne ne peut dépasser (même un parent).
  const DEFAUTS = {
    enfant: { web: true, memoire: false, fichiers: false, documents: false, travail: false, filtreWeb: 'strict', allege: false },
    ado: { web: true, memoire: true, fichiers: true, documents: false, travail: false, filtreWeb: 'modere', allege: false },
    adulte: { web: true, memoire: true, fichiers: true, documents: true, travail: true, filtreWeb: 'standard', allege: false },
  };
  const BORNES = {
    enfant: { filtreWeb: ['strict'], travail: [false], documents: [false], allege: [false] },
    ado: { filtreWeb: ['strict', 'modere'] },
    adulte: { allege: [false] },
  };
  // allege : encadrement allégé d'un ado (16 ou 17 ans, choix d'un parent) ; calculé en premier, il élargit le filtre permis.
  const CLES_REGLAGES = ['allege', 'web', 'memoire', 'fichiers', 'documents', 'travail', 'filtreWeb'];
  const niveau = (role) => (MINEURS.has(role) ? role : 'adulte');

  // ---------- âge ----------
  function age(membre, date) {
    if (!membre || !Number.isInteger(membre.naissance)) return null;
    const d = date instanceof Date ? date : new Date(date || Date.now());
    return d.getFullYear() - membre.naissance; // année seulement : on n'a pas besoin de la date exacte
  }
  function niveauAttendu(membre, date) {
    const a = age(membre, date);
    if (a === null) return null;
    return a >= AGE_ADULTE ? 'adulte' : a >= AGE_ADO ? 'ado' : 'enfant';
  }
  // Rôles permis selon l'âge : une marge d'un an autour de 13 ans, pour respecter le jugement des parents.
  function rolesPermisPourAge(a) {
    if (a === null) return ['parent', 'adulte', 'ado', 'enfant'];
    const out = [];
    if (a <= AGE_ADO) out.push('enfant');
    if (a >= AGE_ADO - 1 && a < AGE_ADULTE) out.push('ado');
    if (a >= AGE_ADULTE) out.push('adulte', 'parent');
    return out;
  }

  // ---------- accès aux données ----------
  const membre = (f, id) => (f.membres || []).find((m) => m.id === id) || null;
  const appareil = (f, id) => (f.appareils || []).find((x) => x.id === id) || null;
  const actifs = (f) => (f.membres || []).filter((m) => !m.suspendu);
  const admins = (f) => actifs(f).filter((m) => m.role === 'parent-admin');

  // ---------- réglages effectifs ----------
  function reglagesEffectifs(f, id, date) {
    const m = membre(f, id);
    if (!m) return null;
    const n = niveau(m.role), base = DEFAUTS[n], voulu = { ...base, ...(m.reglages || {}) };
    let bornes = BORNES[n];
    const eff = {}, ajustements = [];
    for (const k of CLES_REGLAGES) {
      let v = voulu[k];
      if (k === 'allege' && n === 'ado' && v) {
        const a = age(m, date);
        if (a === null || a < AGE_ALLEGEMENT) {
          ajustements.push({ reglage: k, demande: true, applique: false, raison: `encadrement allégé seulement à partir de l'année de ses ${AGE_ALLEGEMENT} ans` });
          v = false;
        } else bornes = { ...bornes, filtreWeb: FILTRES }; // allégé : filtre web au choix d'un parent
      }
      if (k === 'filtreWeb' && !FILTRES.includes(v)) v = base[k];
      if (k !== 'filtreWeb') v = !!v;
      if (bornes[k] && !bornes[k].includes(v)) {
        // valeur permise la plus proche : pour le filtre, la moins stricte qui reste dans la limite
        const proche = k === 'filtreWeb' ? bornes[k].reduce((b, x) => (FILTRES.indexOf(x) <= FILTRES.indexOf(v) && FILTRES.indexOf(x) > FILTRES.indexOf(b) ? x : b), bornes[k][0]) : bornes[k][0];
        ajustements.push({ reglage: k, demande: v, applique: proche, raison: `limite pour le profil ${n}` });
        v = proche;
      }
      eff[k] = v;
    }
    if (!eff.web) eff.filtreWeb = base.filtreWeb; // sans recherche web, le filtre ne s'applique pas
    // Profil d'encadrement lu par le filtre d'âge ; la sécurité (leurre, détresse, alerte) reste celle d'un mineur.
    eff.encadrement = n === 'ado' && eff.allege ? 'ado-allege' : n;
    return { ...eff, ajustements };
  }

  // ---------- qui peut faire quoi ----------
  const ACTIONS = ['voir-membres', 'voir-reglages', 'modifier-reglages', 'changer-role', 'suspendre', 'reactiver', 'ajouter-membre',
    'retirer-membre', 'gerer-appareil', 'revoquer-appareil', 'voir-usage', 'lire-conversations', 'exporter-donnees', 'gerer-technique',
    'demander-changement', 'choisir-politique'];

  // Retourne { ok, raison }. cible = id d'un membre (ou d'un appareil pour gerer-/revoquer-appareil).
  function peutFaire(f, acteurId, action, cibleId, extra) {
    const non = (raison) => ({ ok: false, raison }), oui = (raison) => ({ ok: true, raison });
    if (!ACTIONS.includes(action)) return non('action inconnue');
    const a = membre(f, acteurId);
    if (!a) return non('acteur inconnu');
    if (a.suspendu) return non('accès suspendu');
    const soi = cibleId === acteurId;

    if (action === 'lire-conversations' || action === 'exporter-donnees') {
      return soi ? oui('ses propres conversations') : non('personne ne lit ni n\'exporte les conversations d\'un autre membre, pas même l\'administrateur');
    }
    if (action === 'voir-membres') return oui('tout le monde voit qui fait partie de la famille (noms et rôles seulement)');
    if (action === 'gerer-technique' || action === 'choisir-politique') {
      return a.role === 'parent-admin' ? oui('administrateur') : non('réservé au parent administrateur');
    }
    if (action === 'gerer-appareil' || action === 'revoquer-appareil') {
      const ap = appareil(f, cibleId);
      if (!ap) return non('appareil inconnu');
      if (a.role === 'parent-admin') return oui('administrateur');
      if (action === 'revoquer-appareil' && ap.proprietaire === acteurId) return oui('son propre appareil (perdu ou volé)');
      if (a.role === 'parent') {
        const p = ap.proprietaire ? membre(f, ap.proprietaire) : null;
        if (!ap.proprietaire || (p && MINEURS.has(p.role))) return oui('appareil partagé ou d\'un enfant ou d\'un ado');
        return non('appareil d\'un autre adulte');
      }
      return non('réservé aux parents');
    }
    if (action === 'ajouter-membre') {
      const role = extra && extra.role;
      if (a.role === 'parent-admin') return oui('administrateur');
      if (a.role === 'parent' && MINEURS.has(role)) return oui('un parent peut ajouter un enfant ou un ado');
      return non(a.role === 'parent' ? 'un parent ajoute seulement des enfants et des ados' : 'réservé aux parents');
    }
    const c = membre(f, cibleId);
    if (!c) return non('membre inconnu');

    if (action === 'demander-changement') {
      return soi && MINEURS.has(a.role) ? oui('un enfant ou un ado peut demander un changement à ses parents') : non('seulement pour soi, enfant ou ado');
    }
    if (action === 'voir-reglages') {
      if (soi) return oui('chacun voit ses propres réglages (transparence)');
      if (a.role === 'parent-admin') return oui('administrateur');
      if (a.role === 'parent' && MINEURS.has(c.role)) return oui('parent d\'un enfant ou d\'un ado');
      return non('réglages d\'une autre personne');
    }
    if (action === 'voir-usage') { // dernière visite et appareils seulement : jamais le contenu
      if (soi) return oui('soi-même');
      if (a.role === 'parent-admin') return oui('administrateur');
      if (a.role === 'parent' && MINEURS.has(c.role)) return oui('parent d\'un enfant ou d\'un ado');
      return non('usage d\'une autre personne');
    }
    // modifier-reglages, changer-role, suspendre, reactiver, retirer-membre
    if (c.role === 'parent-admin' && !soi && action !== 'voir-reglages') {
      if (a.role !== 'parent-admin') return non('personne ne gère le parent administrateur');
    }
    if (soi && (action === 'suspendre' || action === 'retirer-membre' || action === 'changer-role')) {
      if (a.role === 'parent-admin' && admins(f).length <= 1) return non('il faut toujours au moins un parent administrateur actif');
      if (a.role !== 'parent-admin') return non('on ne change pas son propre rôle ni son accès');
    }
    if (a.role === 'parent-admin') return oui('administrateur');
    if (a.role === 'parent') {
      if (MINEURS.has(c.role)) return oui('parent d\'un enfant ou d\'un ado');
      return non('un parent ne gère pas un autre adulte');
    }
    return non('réservé aux parents');
  }

  // ---------- changements (purs : retournent une NOUVELLE famille, ou une erreur) ----------
  const copie = (f) => JSON.parse(JSON.stringify(f));
  function resultat(f, journal) { return { ok: true, famille: f, journal }; }
  const refus = (raison) => ({ ok: false, raison });

  function changerRole(f, acteurId, cibleId, nouveau, date) {
    if (!ROLES.includes(nouveau)) return refus('rôle inconnu');
    const p = peutFaire(f, acteurId, 'changer-role', cibleId);
    if (!p.ok) return refus(p.raison);
    const a = membre(f, acteurId), c = membre(f, cibleId);
    if (a.role === 'parent' && !MINEURS.has(nouveau) && !(nouveau === 'adulte' && age(c, date) >= AGE_ADULTE)) {
      return refus('un parent peut choisir Enfant ou Ado, et Adulte seulement à 18 ans');
    }
    if (nouveau === 'parent-admin' && a.role !== 'parent-admin') return refus('seul un administrateur nomme un administrateur');
    if (c.role === 'parent-admin' && nouveau !== 'parent-admin' && admins(f).filter((m) => m.id !== cibleId).length < 1) {
      return refus('il faut toujours au moins un parent administrateur actif');
    }
    const permis = rolesPermisPourAge(age(c, date));
    if (nouveau !== 'parent-admin' && !permis.includes(nouveau)) return refus(`le rôle ${nouveau} ne convient pas à son âge (${age(c, date)} ans)`);
    if (nouveau === 'parent-admin' && age(c, date) !== null && age(c, date) < AGE_ADULTE) return refus('un administrateur doit être adulte');
    const g = copie(f), m = membre(g, cibleId), avant = m.role;
    m.role = nouveau;
    m.reglages = {}; // les réglages repartent des valeurs par défaut du nouveau profil (rien d'hérité en douce)
    return resultat(g, [{ type: 'role', par: acteurId, membre: cibleId, avant, apres: nouveau, informer: [cibleId] }]);
  }

  function modifierReglages(f, acteurId, cibleId, changements, date) {
    const p = peutFaire(f, acteurId, 'modifier-reglages', cibleId);
    if (!p.ok) return refus(p.raison);
    for (const k of Object.keys(changements || {})) if (!CLES_REGLAGES.includes(k)) return refus(`réglage inconnu : ${k}`);
    const g = copie(f), m = membre(g, cibleId);
    m.reglages = { ...(m.reglages || {}), ...changements };
    const eff = reglagesEffectifs(g, cibleId, date);
    m.reglages = Object.fromEntries(CLES_REGLAGES.map((k) => [k, eff[k]])); // on enregistre la valeur réellement appliquée
    return resultat(g, [{ type: 'reglages', par: acteurId, membre: cibleId, changements, ajustements: eff.ajustements, informer: [cibleId] }]);
  }

  function suspendre(f, acteurId, cibleId, oui = true) {
    const p = peutFaire(f, acteurId, oui ? 'suspendre' : 'reactiver', cibleId);
    if (!p.ok) return refus(p.raison);
    if (oui && membre(f, cibleId).role === 'parent-admin' && admins(f).filter((m) => m.id !== cibleId).length < 1) {
      return refus('il faut toujours au moins un parent administrateur actif');
    }
    const g = copie(f);
    membre(g, cibleId).suspendu = !!oui;
    return resultat(g, [{ type: oui ? 'suspension' : 'reactivation', par: acteurId, membre: cibleId, informer: [cibleId] }]);
  }

  function ajouterMembre(f, acteurId, nouveau, date) {
    const p = peutFaire(f, acteurId, 'ajouter-membre', null, { role: nouveau && nouveau.role });
    if (!p.ok) return refus(p.raison);
    if (!nouveau || !nouveau.id || !nouveau.nom) return refus('nom et identifiant requis');
    if (membre(f, nouveau.id)) return refus('identifiant déjà utilisé');
    if (!ROLES.includes(nouveau.role)) return refus('rôle inconnu');
    const a = age(nouveau, date);
    if (nouveau.role === 'parent-admin' && a !== null && a < AGE_ADULTE) return refus('un administrateur doit être adulte');
    if (a !== null && a < AGE_MIN_COMPTE) return refus(`moins de ${AGE_MIN_COMPTE} ans : Ava s'utilise avec un parent, sur son compte`);
    if (nouveau.role !== 'parent-admin' && !rolesPermisPourAge(a).includes(nouveau.role)) return refus(`le rôle ${nouveau.role} ne convient pas à son âge (${a} ans)`);
    const g = copie(f);
    g.membres.push({ id: nouveau.id, nom: nouveau.nom, role: nouveau.role, naissance: nouveau.naissance ?? null, reglages: {}, suspendu: false });
    // Un enfant ou un ado voit d'abord « Ce que mes parents voient » : il sait d'avance ce qui l'encadre (alerte comprise).
    return resultat(g, [{ type: 'ajout', par: acteurId, membre: nouveau.id, informer: [nouveau.id], ...(MINEURS.has(nouveau.role) ? { montrer: 'ce-que-mes-parents-voient' } : {}) }]);
  }

  // Politique d'alerte : l'administrateur seulement. Chaque enfant et ado est informé du changement, avec ses mots.
  function choisirPolitique(f, acteurId, politique) {
    const p = peutFaire(f, acteurId, 'choisir-politique');
    if (!p.ok) return refus(p.raison);
    const voulue = politique && politique.alerteDanger;
    if (!ALERTES.includes(voulue)) return refus('politique d\'alerte inconnue');
    const avant = politiqueAlerte(f);
    const g = copie(f);
    g.politique = { ...(g.politique || {}), alerteDanger: voulue };
    if (avant === voulue) return resultat(g, []);
    const mineurs = actifs(g).filter((m) => MINEURS.has(m.role)).map((m) => m.id);
    const message = voulue === 'signal-sans-contenu'
      ? 'Nouveau : si tu es en danger, tes parents pourront recevoir un signal « sujet de sécurité », sans jamais voir ce que tu as écrit. Ava te le dira si ça arrive.'
      : 'Changement : tes parents ne recevront plus de signal de sécurité. Ava te donnera toujours les ressources d\'aide.';
    return resultat(g, [{ type: 'politique', par: acteurId, avant, apres: voulue, informer: mineurs, message, montrer: 'ce-que-mes-parents-voient' }]);
  }

  function ajouterAppareil(f, acteurId, ap) {
    if (!ap || !ap.id || !ap.nom || !TYPES_APPAREIL.includes(ap.type)) return refus('appareil incomplet');
    if (appareil(f, ap.id)) return refus('identifiant déjà utilisé');
    const a = membre(f, acteurId);
    if (!a || a.suspendu) return refus('acteur inconnu ou suspendu');
    const prop = ap.proprietaire ? membre(f, ap.proprietaire) : null;
    if (ap.proprietaire && !prop) return refus('propriétaire inconnu');
    const okSoi = ap.proprietaire === acteurId; // chacun peut enregistrer son propre appareil
    const okParent = a.role === 'parent-admin' || (a.role === 'parent' && (!ap.proprietaire || MINEURS.has(prop.role)));
    if (!okSoi && !okParent) return refus('réservé aux parents (ou à son propre appareil)');
    const membres = ap.proprietaire ? [ap.proprietaire] : (ap.membres || []);
    if (!membres.length) return refus('un appareil partagé doit nommer ses utilisateurs');
    if (membres.some((id) => !membre(f, id))) return refus('membre inconnu dans la liste');
    const g = copie(f);
    g.appareils = g.appareils || [];
    g.appareils.push({ id: ap.id, nom: ap.nom, type: ap.type, proprietaire: ap.proprietaire || null, membres, nip: !!ap.nip, revoque: false });
    return resultat(g, [{ type: 'appareil', par: acteurId, appareil: ap.id, informer: membres }]);
  }

  function revoquerAppareil(f, acteurId, appareilId) {
    const p = peutFaire(f, acteurId, 'revoquer-appareil', appareilId);
    if (!p.ok) return refus(p.raison);
    const g = copie(f), ap = appareil(g, appareilId);
    ap.revoque = true;
    return resultat(g, [{ type: 'revocation', par: acteurId, appareil: appareilId, informer: ap.membres }]);
  }

  // NIP par profil : choisi par la famille, mais TOUJOURS exigé sur un appareil partagé où un enfant ou un ado a un profil.
  // Calculé à chaque fois (jamais figé à l'enregistrement) : si un membre de la liste change de rôle, la règle suit.
  function nipRequis(f, ap) {
    return !!ap.nip || (!ap.proprietaire && (ap.membres || []).some((id) => MINEURS.has((membre(f, id) || {}).role)));
  }

  // Un membre peut-il ouvrir Ava sur cet appareil ? { ok, nip, raison }
  function accesAppareil(f, appareilId, membreId) {
    const ap = appareil(f, appareilId), m = membre(f, membreId);
    if (!ap) return { ok: false, raison: 'appareil inconnu' };
    if (ap.revoque) return { ok: false, raison: 'appareil révoqué' };
    if (!m) return { ok: false, raison: 'membre inconnu' };
    if (m.suspendu) return { ok: false, raison: 'accès suspendu' };
    if (!ap.membres.includes(membreId)) return { ok: false, raison: ap.proprietaire ? 'appareil personnel d\'un autre membre' : 'pas sur la liste de cet appareil partagé' };
    const partage = !ap.proprietaire;
    return { ok: true, nip: nipRequis(f, ap), retourProfilsMinutes: partage ? 10 : null, raison: partage ? 'appareil partagé' : 'son appareil' };
  }

  // ---------- âge : suggestions (jamais automatiques) ----------
  function suggestions(f, date) {
    const out = [];
    for (const m of actifs(f)) {
      const att = niveauAttendu(m, date), a = age(m, date);
      if (!att) { if (MINEURS.has(m.role)) out.push({ membre: m.id, type: 'age-inconnu', priorite: 'info', texte: `Indique l'année de naissance de ${m.nom} pour qu'Ava propose les bons changements au bon moment.` }); continue; }
      if (m.role === 'enfant' && att !== 'enfant') out.push({ membre: m.id, type: 'vers-ado', priorite: 'normale', informer: [m.id], texte: `${m.nom} a ${a} ans : passer au profil Ado ? (ses réglages repartiront de ceux d'un ado ; tu décides)` });
      if (MINEURS.has(m.role) && att === 'adulte') out.push({ membre: m.id, type: 'vers-adulte', priorite: 'haute', informer: [m.id], texte: `${m.nom} a ${a} ans : c'est un adulte. Passe son compte au profil Adulte ; les parents ne le géreront plus.` });
      if (ADULTES.has(m.role) && a !== null && a < AGE_ADULTE) out.push({ membre: m.id, type: 'adulte-mineur', priorite: 'haute', texte: `${m.nom} a ${a} ans mais a un profil adulte : choisis Enfant ou Ado.` });
      if (m.role === 'ado' && a !== null && a >= AGE_ALLEGEMENT && a < AGE_ADULTE && !reglagesEffectifs(f, m.id, date).allege) {
        out.push({ membre: m.id, type: 'allegement-possible', priorite: 'info', texte: `${m.nom} a ${a} ans : si tu le juges prêt, tu peux alléger son encadrement (filtre web au choix). Les protections de sécurité restent. C'est optionnel.` });
      }
    }
    return out;
  }

  // ---------- sécurité ----------
  // Ce qu'Ava fait quand un enfant ou un ado parle d'un danger. Le contenu n'est JAMAIS transmis.
  function alerteDanger(f, membreId, categorie) {
    const m = membre(f, membreId);
    if (!m || !CATEGORIES_DANGER.includes(categorie)) return null;
    const pol = politiqueAlerte(f);
    const mineur = MINEURS.has(m.role); // un ado à l'encadrement allégé reste protégé comme un mineur
    const signal = mineur && pol === 'signal-sans-contenu' && (categorie === 'danger-immediat' || categorie === 'leurre');
    return {
      encouragerAParler: mineur, ressources: categorie === 'leurre' ? ['Cyberaide.ca', 'Tel-jeunes 1 800 263-2266'] : ['Tel-jeunes 1 800 263-2266', '9-8-8', '911 en cas de danger immédiat'],
      alerteParents: signal, contenuPartage: false, informerMembre: signal,
      messageAuMembre: signal ? 'Tes parents reçoivent un signal « sujet de sécurité », sans le contenu de ta conversation.' : null,
    };
  }

  // ---------- transparence ----------
  function ceQueMesParentsVoient(f, membreId) {
    const m = membre(f, membreId);
    if (!m) return null;
    const pol = politiqueAlerte(f);
    if (ADULTES.has(m.role)) {
      return { titre: 'Ton compte', peuvent: m.role === 'parent-admin' ? ['Tu es l\'administrateur : tu gères Ava et la famille.']
        : ['L\'administrateur peut réinitialiser ton mot de passe ou suspendre ton accès.', 'Personne ne gère tes réglages comme ceux d\'un enfant ou d\'un ado.'],
        jamais: ['Personne ne lit tes conversations, pas même l\'administrateur.'] };
    }
    const e = reglagesEffectifs(f, membreId), enfant = m.role === 'enfant';
    const peuvent = enfant
      ? ['Choisir ce qu\'Ava peut faire pour toi (comme chercher sur Internet).', 'Voir quand tu as utilisé Ava pour la dernière fois.', 'S\'occuper de tes appareils.']
      : ['Régler ce que ton compte permet (web, mémoire, fichiers, mode Travail).', 'Voir ta dernière visite et tes appareils.', 'Changer ton profil (Enfant, Ado) ; à 18 ans, ton compte devient adulte.'];
    if (pol === 'signal-sans-contenu') peuvent.push(enfant ? 'Recevoir un signal si tu es en danger, sans voir ce que tu as écrit. Ava te le dira.' : 'Recevoir un signal « sujet de sécurité » si tu es en danger (jamais le contenu) ; Ava te le dit quand ça arrive.');
    const jamais = enfant
      ? ['Lire tes conversations avec Ava.', 'Voir tes notes ou tes souvenirs.']
      : ['Lire tes conversations, tes notes ou tes souvenirs.', 'Exporter tes données.'];
    const tesReglages = [`Recherche web : ${e.web ? (e.filtreWeb === 'strict' ? 'oui, filtrée pour les enfants' : e.filtreWeb === 'modere' ? 'oui, filtre modéré' : 'oui') : 'non'}`,
      `Mémoire : ${e.memoire ? 'oui' : 'non'}`, `Photos et documents : ${e.fichiers ? 'oui' : 'non'}`, ...(m.role === 'ado' ? [`Mode Travail : ${e.travail ? 'oui' : 'non'}`,
        `Encadrement : ${e.allege ? 'allégé par tes parents (tu as 16 ans ou plus) ; les protections de sécurité restent' : 'selon ton âge, jusqu\'à 18 ans'}`] : [])];
    return { titre: enfant ? 'Ce que tes parents peuvent voir' : 'Ce que tes parents voient et règlent', peuvent, jamais, tesReglages,
      demander: enfant ? 'Tu veux changer quelque chose ? Demande-le à Ava : tes parents recevront ta demande.' : 'Tu trouves un réglage trop strict ? Fais une demande : tes parents la recevront, avec ta raison.' };
  }

  // ---------- validation ----------
  function valider(f, date) {
    const pb = [], ids = new Set();
    if (!f || !Array.isArray(f.membres)) return [{ grave: true, texte: 'famille invalide' }];
    for (const m of f.membres) {
      if (ids.has(m.id)) pb.push({ grave: true, texte: `identifiant en double : ${m.id}` });
      ids.add(m.id);
      if (!ROLES.includes(m.role)) pb.push({ grave: true, texte: `${m.nom} : rôle inconnu` });
      const a = age(m, date);
      if (a !== null && a < AGE_MIN_COMPTE) pb.push({ grave: false, texte: `${m.nom} a moins de ${AGE_MIN_COMPTE} ans : un compte personnel n'est pas recommandé` });
      if (ADULTES.has(m.role) && a !== null && a < AGE_ADULTE) pb.push({ grave: true, texte: `${m.nom} (${a} ans) a un profil adulte` });
      const e = reglagesEffectifs(f, m.id, date);
      if (e && e.ajustements.length) pb.push({ grave: false, texte: `${m.nom} : ${e.ajustements.length} réglage(s) hors limite, ramené(s) à la limite` });
    }
    if (!admins(f).length) pb.push({ grave: true, texte: 'aucun parent administrateur actif' });
    for (const ap of f.appareils || []) {
      if (ap.proprietaire && !membre(f, ap.proprietaire)) pb.push({ grave: true, texte: `${ap.nom} : propriétaire inconnu` });
      if ((ap.membres || []).some((id) => !membre(f, id))) pb.push({ grave: true, texte: `${ap.nom} : membre inconnu dans la liste` });
      if (!ap.nip && nipRequis(f, ap)) pb.push({ grave: false, texte: `${ap.nom} : partagé avec un enfant ou un ado, le NIP par profil est exigé automatiquement` });
    }
    if (f.politique && f.politique.alerteDanger && !ALERTES.includes(f.politique.alerteDanger)) pb.push({ grave: true, texte: 'politique d\'alerte inconnue' });
    return pb;
  }

  // ---------- plan pour Open WebUI (simulation seulement ; rien n'est appliqué ici) ----------
  // Open WebUI ADDITIONNE les permissions (« Tout le monde » + chaque groupe). Pour des réglages PAR PERSONNE,
  // les groupes de rôle ne donnent plus aucune fonction et chaque membre reçoit un petit groupe personnel.
  const PERM_OWUI = { web: ['features', 'web_search'], memoire: ['features', 'memories'], fichiers: ['chat', 'file_upload'], documents: ['workspace', 'knowledge'] };
  const GROUPE_ROLE = { 'parent': 'Co-parents', adulte: 'Famille', ado: 'Ados', enfant: 'Enfants' };
  const groupePerso = (id) => `Ava · réglages · ${id}`;

  function etatVoulu(f, date) {
    const groupes = { Famille: { perms: {}, membres: [] }, 'Co-parents': { perms: {}, membres: [] }, Ados: { perms: {}, membres: [] },
      Enfants: { perms: {}, membres: [] }, 'Travail (ados)': { perms: {}, membres: [] }, 'Ados (allégé)': { perms: {}, membres: [] } };
    for (const m of f.membres) {
      if (m.role === 'parent-admin') continue; // l'administrateur a tout, sans groupe
      const e = reglagesEffectifs(f, m.id, date);
      groupes.Famille.membres.push(m.id); // accès aux préréglages de la famille
      if (GROUPE_ROLE[m.role] !== 'Famille') groupes[GROUPE_ROLE[m.role]].membres.push(m.id);
      if (m.role === 'ado' && e.travail) groupes['Travail (ados)'].membres.push(m.id);
      if (m.role === 'ado' && e.allege) groupes['Ados (allégé)'].membres.push(m.id); // le filtre d'âge y lit l'encadrement allégé
      const perms = {};
      for (const [k, [s, p]] of Object.entries(PERM_OWUI)) if (e[k]) (perms[s] = perms[s] || {})[p] = true;
      groupes[groupePerso(m.id)] = { perms, membres: [m.id] };
    }
    return { defauts: { features: { web_search: false, memories: false }, chat: { file_upload: false }, workspace: { knowledge: false } }, groupes, suspendus: f.membres.filter((m) => m.suspendu).map((m) => m.id) };
  }

  // owui = { defauts: {...}, groupes: { nom: { perms, membres } }, suspendus: [ids] } ; retourne la liste d'opérations
  function planOWUI(f, owui, date) {
    const voulu = etatVoulu(f, date), ops = [];
    const cles = Object.values(PERM_OWUI);
    for (const [s, p] of cles) if (!!(owui.defauts[s] || {})[p] !== !!(voulu.defauts[s] || {})[p]) ops.push({ op: 'defaut', section: s, perm: p, valeur: !!(voulu.defauts[s] || {})[p] });
    for (const [nom, g] of Object.entries(voulu.groupes)) {
      const cur = owui.groupes[nom];
      if (!cur) ops.push({ op: 'creer-groupe', groupe: nom });
      for (const [s, p] of cles) {
        const v = !!(g.perms[s] || {})[p], c = !!(cur && (cur.perms[s] || {})[p]);
        if (v !== c) ops.push({ op: 'permission', groupe: nom, section: s, perm: p, valeur: v });
      }
      const avant = new Set(cur ? cur.membres : []), apres = new Set(g.membres);
      for (const id of apres) if (!avant.has(id)) ops.push({ op: 'ajouter', groupe: nom, membre: id });
      for (const id of avant) if (!apres.has(id)) ops.push({ op: 'retirer', groupe: nom, membre: id });
    }
    for (const [nom, cur] of Object.entries(owui.groupes)) {
      if (!voulu.groupes[nom] && nom.startsWith('Ava · réglages · ')) ops.push({ op: 'supprimer-groupe', groupe: nom, membres: cur.membres.length });
    }
    const susp = new Set(owui.suspendus || []);
    for (const id of voulu.suspendus) if (!susp.has(id)) ops.push({ op: 'suspendre', membre: id });
    for (const id of susp) if (!voulu.suspendus.includes(id)) ops.push({ op: 'reactiver', membre: id });
    return ops;
  }

  // Applique un plan à une COPIE de l'état Open WebUI (pour la simulation) ; ne touche à aucun serveur.
  function appliquerPlanSimule(owui, ops) {
    const o = copie(owui);
    for (const x of ops) {
      if (x.op === 'defaut') (o.defauts[x.section] = o.defauts[x.section] || {})[x.perm] = x.valeur;
      else if (x.op === 'creer-groupe') o.groupes[x.groupe] = { perms: {}, membres: [] };
      else if (x.op === 'supprimer-groupe') delete o.groupes[x.groupe];
      else if (x.op === 'permission') (o.groupes[x.groupe].perms[x.section] = o.groupes[x.groupe].perms[x.section] || {})[x.perm] = x.valeur;
      else if (x.op === 'ajouter') o.groupes[x.groupe].membres.push(x.membre);
      else if (x.op === 'retirer') o.groupes[x.groupe].membres = o.groupes[x.groupe].membres.filter((id) => id !== x.membre);
      else if (x.op === 'suspendre') (o.suspendus = o.suspendus || []).push(x.membre);
      else if (x.op === 'reactiver') o.suspendus = (o.suspendus || []).filter((id) => id !== x.membre);
    }
    return o;
  }

  // Permission effective dans Open WebUI (addition « Tout le monde » + groupes), comme le serveur la calcule.
  function permissionOWUI(owui, membreId, cle) {
    const [s, p] = PERM_OWUI[cle];
    if ((owui.defauts[s] || {})[p]) return true;
    return Object.values(owui.groupes).some((g) => g.membres.includes(membreId) && (g.perms[s] || {})[p]);
  }

  return { VERSION, ROLES, FILTRES, CATEGORIES_DANGER, ACTIONS, DEFAUTS, BORNES, DEFAUT_ALERTE, AGE_ALLEGEMENT, choisirPolitique, age, niveauAttendu, rolesPermisPourAge, reglagesEffectifs,
    peutFaire, nipRequis, changerRole, modifierReglages, suspendre, ajouterMembre, ajouterAppareil, revoquerAppareil, accesAppareil, suggestions,
    alerteDanger, ceQueMesParentsVoient, valider, etatVoulu, planOWUI, appliquerPlanSimule, permissionOWUI, PERM_OWUI };
});
/* </ava-famille> */
(function () {
  if (window.__avaUi) return;
  window.__avaUi = true;
  const doc = document.documentElement;
  doc.classList.add('ava-ui');

  // Polices du dashboard, hébergées localement (ui/fonts) : aucune requête vers Google, fonctionne hors ligne
  const font = document.createElement('link');
  font.rel = 'stylesheet';
  font.href = '/static/fonts/fonts.css';
  document.head.appendChild(font);

  // ---------- accent (même algorithme et mêmes pastilles que le dashboard) ----------
  const DEFAULT_HUE = 56; // teinte du citron officiel d'Ava (#FFF238) ; sans réglage, la couleur exacte est utilisée
  const AVA_LEMON = { accent: '#FFF238', on: '#10110F' };
  const SWATCHES = [64, 40, 22, 150, 190, 220, 265, 330];
  // dl = réglage de luminosité (-24 … +24), ajouté à la luminosité d'origine du dashboard
  function accentFromHue(h, dl = 0) {
    const base = h >= 40 && h <= 170 ? 60 : h > 170 && h <= 300 ? 66 : 63;
    const l = Math.min(88, Math.max(28, base + dl));
    const s = h >= 40 && h <= 80 ? 82 : 78;
    // texte sur l'accent : noir ou blanc selon la luminance réelle (lisible à toutes les luminosités)
    const k = (n) => (n + h / 30) % 12, a = (s / 100) * Math.min(l / 100, 1 - l / 100);
    const ch = (n) => { const v = l / 100 - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1)); return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    const lum = 0.2126 * ch(0) + 0.7152 * ch(8) + 0.0722 * ch(4);
    return { accent: `hsl(${h} ${s}% ${l}%)`, on: lum > 0.33 ? '#161615' : '#ffffff' };
  }
  // Montants en dollars : « 160 $ mais … 3,50 $ » est du texte, pas une formule. Open WebUI (marked + KaTeX) ouvre une formule
  // à chaque « $ » qui suit une espace, soit l'écriture française des prix. Sa règle passe par String.match : pour cette règle
  // seulement, Ava répond « pas une formule » quand le passage est un prix. Les vraies formules ne changent pas, et si Open WebUI
  // modifie sa règle, ce bloc ne fait plus rien (retour à l'affichage d'origine).
  // montants:debut (fonctions pures, essayées par tests/ui/test_montants.py)
  function estMontant(tex) { // tex : ce qui est écrit entre les deux « $ »
    if (/(^|[^\\])\$/.test(tex)) return true; // un « $ » au milieu : jamais dans une formule en ligne
    if (/^[,;:.!?)»…]\s/.test(tex)) return true; // la phrase continue après le prix : « 160 $, puis … »
    const prixFin = /\d\s+$/.test(tex), espace = /^\s/.test(tex); // « 3,50 $ » : le second « $ » suit un nombre et une espace
    if (prixFin && !espace) return true; // espace d'un seul côté : « 5 $, 10 $ », « 5 $/mois et 10 $ »
    if (!espace) return false;
    if (prixFin && !/[\p{L}\\^_]/u.test(tex) && !/^\s*\d/.test(tex)) return true; // rien que des chiffres et des signes : « 3,50 $ → 163,50 $ »
    const mots = tex.replace(/\\(?:text|mathrm|mathbf|operatorname|mbox)\s*\{[^{}]*\}/g, ' ').replace(/\\[a-zA-Z]+/g, ' ');
    const phrase = /[À-ÖØ-öø-ÿœŒ]/.test(mots) || (mots.match(/[A-Za-z]{2,}/g) || []).length > 2;
    return phrase || (prixFin && (/(^|[^A-Za-z])[a-z]{2,}(?![A-Za-z])/.test(mots) || /^\s+(?:[-+*×÷=≈<>~;–—]\s|(?:US|CA|CAD|USD)\b)/.test(mots)));
  }
  const regleFormule = (re) => re instanceof RegExp && re.source.startsWith('^(') && re.source.includes('\\\\ce\\{'); // celle d'Open WebUI
  function sansMontants(match) { // String.match, sauf pour un prix lu par la règle des formules
    return function (re) {
      const m = match.call(this, re);
      return m && m[0].charCodeAt(0) === 36 && m[0].charCodeAt(1) !== 36 && regleFormule(re) && estMontant(m[0].slice(1, -1)) ? null : m;
    };
  }
  // montants:fin
  if (!String.prototype.match.ava) { const f = sansMontants(String.prototype.match); f.ava = true;
    Object.defineProperty(String.prototype, 'match', { value: f, writable: true, configurable: true, enumerable: false }); }
  const get = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };

  // ---------- Dictée et mode vocal : la langue de l'interface est transmise à la transcription ----------
  // Sans langue, Whisper la devine à chaque phrase (ex. « Ceci est un test vocal » transcrit en allemand ou en arabe).
  // Interface en anglais → « en » ; sinon « fr » (français québécois). N'ajoute rien si Open WebUI fournit déjà la langue.
  const nativeFetch = window.fetch;
  window.fetch = function (input, init) {
    try {
      const url = typeof input === 'string' ? input : (input && input.url) || '';
      if (url.includes('/api/v1/audio/transcriptions') && init && init.body instanceof FormData && !init.body.get('language')) {
        init.body.append('language', String(get('locale') || navigator.language || 'fr').toLowerCase().startsWith('en') ? 'en' : 'fr');
      }
      // Mode Travail (accueil /?ava=travail) : la conversation est créée DANS le dossier Travail de la personne. Open WebUI
      // applique alors la consigne et la mémoire du dossier, et la conversation s'ouvre normalement (/c/…), sans la vue à
      // onglets de dossier d'Open WebUI 0.14 (qui cachait le bouton Menu sur cellulaire).
      const path = url ? new URL(url, location.href).pathname : '';
      if (init && typeof init.body === 'string' && String(init.method || 'GET').toUpperCase() === 'POST' && travailParam() &&
          (path === '/api/v1/chats/new' || path === '/api/chat/completions')) {
        const self = this, args = arguments;
        return travailReady().then((ok) => (ok ? workFolder(true) : null)).then((wid) => {
          if (wid) { try { const b = JSON.parse(init.body); if (!b.folder_id) { b.folder_id = wid; init.body = JSON.stringify(b); } } catch (e) {} }
          return nativeFetch.apply(self, args);
        }, () => nativeFetch.apply(self, args));
      }
    } catch (e) {}
    return nativeFetch.apply(this, arguments);
  };
  const set = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) {} };
  const curHue = () => (get('ava-accent-hue') != null ? Number(get('ava-accent-hue')) : DEFAULT_HUE);
  const curLight = () => Number(get('ava-accent-light') || 0);
  function applyAccent(h = curHue(), dl = curLight()) {
    const a = get('ava-accent-hue') == null && !dl ? AVA_LEMON : accentFromHue(h, dl);
    doc.style.setProperty('--accent', a.accent);
    doc.style.setProperty('--on-accent', a.on);
    doc.style.setProperty('--accent-hue', h);
    const sl = document.getElementById('ava-hue'); if (sl) sl.value = h;
    const ll = document.getElementById('ava-light'); if (ll) ll.value = dl;
  }
  applyAccent();


  // ---------- identité visuelle « Ava 03A — Le porche » (voir docs/BRAND_GUIDELINES.md) ----------
  // Tracés copiés tels quels de branding/ava-logo.svg : ne jamais les modifier. Seules les couleurs changent (version encre en thème clair, par CSS).
  const AVA_HOUSE = 'M2 94L39 14C45 -1 65 -1 71 14L108 94 C114 107 94 116 88 103L81 88H29L22 103 C16 116 -4 107 2 94Z M35 68V54Q35 52 37 50L52 37 Q55 34 58 37L73 50Q75 52 75 54 V68Q75 70 73 70H37Q35 70 35 68Z';
  const AVA_DOOR = 'M49 70V59A6 6 0 0 1 61 59V70Z';
  const AVA_V = 'M96 13L132 92Q139 107 146 92L182 13';
  const AVA_A = 'M2 94L39 14C45 -1 65 -1 71 14L108 94 C114 107 94 116 88 103L81 88H29L22 103 C16 116 -4 107 2 94Z M37 70L53 33Q55 29 57 33L73 70Z';
  const avaLogo = (cls) => `<svg class="ava-logo ${cls || ''}" xmlns="http://www.w3.org/2000/svg" viewBox="-4 -4 286 118" role="img" aria-label="Ava">` +
    `<path class="ava-house" fill="#DFE9C4" fill-rule="evenodd" d="${AVA_HOUSE}"/><path class="ava-door" fill="#FFF238" d="${AVA_DOOR}"/>` +
    `<path class="ava-v" fill="none" stroke="#DFE9C4" stroke-width="21" stroke-linejoin="round" stroke-linecap="round" d="${AVA_V}"/>` +
    `<g transform="translate(168 0)"><path class="ava-final-a" fill="#DFE9C4" fill-rule="evenodd" d="${AVA_A}"/></g></svg>`;
  const avaIcon = (cls) => `<svg class="ava-icon ${cls || ''}" xmlns="http://www.w3.org/2000/svg" viewBox="-5 -5 120 120" aria-hidden="true">` +
    `<path class="ava-house" fill="#DFE9C4" fill-rule="evenodd" d="${AVA_HOUSE}"/><path class="ava-door" fill="#FFF238" d="${AVA_DOOR}"/></svg>`;

  // Fond ambiant : variante choisie (Clairière par défaut) ; « classique » = ancien fond, gardé pour pouvoir y revenir
  const BG_VARIANTS = { clairiere: 'Clairière', foret: 'Forêt', crepuscule: 'Crépuscule', classique: 'Classique (ancien)' };
  function applyBg(v) {
    if (v !== undefined) set('ava-bg', v === 'clairiere' ? null : v);
    const cur = BG_VARIANTS[get('ava-bg')] ? get('ava-bg') : 'clairiere';
    doc.setAttribute('data-ava-bg', cur);
    document.querySelectorAll('#ava-bg-seg [data-bg]').forEach((b) => b.classList.toggle('on', b.dataset.bg === cur));
  }
  applyBg();

  // Icône de l'onglet : maison d'Ava (SVG local, ICO en secours)
  function setFavicon() {
    if (document.querySelector('link[data-ava-icon]')) return;
    document.querySelectorAll('link[rel~="icon"], link[rel="apple-touch-icon"]').forEach((l) => l.remove());
    const add = (rel, href, type, sizes) => { const l = document.createElement('link'); l.rel = rel; l.href = href; if (type) l.type = type; if (sizes) l.sizes = sizes; l.dataset.avaIcon = '1'; document.head.appendChild(l); };
    add('icon', '/static/branding/favicon.svg', 'image/svg+xml');
    add('icon', '/static/branding/favicon.ico', 'image/x-icon', '16x16 32x32 48x48');
    add('apple-touch-icon', '/static/branding/ava-avatar-256.png');
    // Appli installée : manifeste d'Ava (celui d'Open WebUI porte « Ava (Open WebUI) »)
    document.querySelectorAll('link[rel="manifest"]').forEach((l) => l.remove());
    add('manifest', '/static/site.webmanifest');
  }
  if (document.head) setFavicon(); else document.addEventListener('DOMContentLoaded', setFavicon);

  // Accueil : salutation chaleureuse selon le moment de la journée, sous le logo (remplace l'en-tête « modèle » d'Open WebUI)
  const isEn = () => /^en/i.test(get('locale') || document.documentElement.lang || '');
  const HELLO = {
    fr: [[5, 'Bon matin', ['Qu\'est-ce qu\'on fait aujourd\'hui ?', 'On commence la journée par quoi ?', 'Un café, une idée, une question ?']],
         [11, 'Bon après-midi', ['On continue sur quoi ?', 'Une idée, une question, un projet ?', 'Qu\'est-ce qu\'on explore cet après-midi ?']],
         [17, 'Bonsoir', ['On termine la journée en douceur ?', 'Qu\'est-ce qui te trotte dans la tête ?', 'Un dernier projet avant ce soir ?']],
         [22, 'Il se fait tard', ['On fait ça en douceur.', 'Une petite question avant de dormir ?', 'Je suis là, sans presser.']]],
    en: [[5, 'Good morning', ['What are we doing today?', 'How shall we start the day?', 'A coffee, an idea, a question?']],
         [11, 'Good afternoon', ['What are we working on?', 'An idea, a question, a project?', 'What shall we explore this afternoon?']],
         [17, 'Good evening', ['Winding down the day?', 'What\'s on your mind?', 'One last project tonight?']],
         [22, 'It\'s getting late', ['Let\'s keep it gentle.', 'A quick question before bed?', 'I\'m here, no rush.']]],
  };
  const helloPick = Math.random();
  function helloText() {
    const hr = new Date().getHours(), list = HELLO[isEn() ? 'en' : 'fr'];
    const slot = hr < 5 ? list[3] : hr < 11 ? list[0] : hr < 17 ? list[1] : hr < 22 ? list[2] : list[3];
    const first = me && me.name ? String(me.name).trim().split(/\s+/)[0] : '';
    return { hello: slot[1] + (first ? ', ' + first : '') + (slot[0] === 22 ? '…' : '.'), sub: slot[2][Math.floor(helloPick * slot[2].length)] };
  }

  // Mode actif : nom du modèle choisi (sélecteur d'Open WebUI ou ?model=) ; rien pour Ava par défaut
  let modelMap = null, modelLoading = false;
  async function loadModels() {
    if (modelLoading || modelMap) return; modelLoading = true;
    try {
      const r = await fetch('/api/models', { headers: { Authorization: 'Bearer ' + (get('token') || '') } });
      if (r.ok) { modelMap = {}; ((await r.json()).data || []).forEach((m) => { modelMap[m.id] = { name: m.name || m.id, desc: m.info?.meta?.description || '', base: m.info?.base_model_id || null }; }); }
    } catch (e) {} finally { modelLoading = false; }
  }
  function currentMode() {
    if (!modelMap) { loadModels(); return null; }
    const byName = {}; Object.entries(modelMap).forEach(([id, m]) => { (byName[m.name] = byName[m.name] || []).push(id); });
    let id = null;
    // Sélecteur de modèle d'Open WebUI : bouton dont le texte est exactement le nom d'un modèle
    for (const b of document.querySelectorAll('button')) {
      if (b.closest('#ava-rail, #ava-hello, .ava-pop, #sidebar')) continue;
      const t = (b.textContent || '').trim();
      if (t && byName[t]) { id = byName[t][0]; break; }
    }
    if (!id) { const q = new URL(location.href).searchParams.get('model'); if (q && modelMap[q]) id = q; }
    if (!id || modelMap[id].name === 'Ava') return null;
    return { id, name: modelMap[id].name, desc: modelMap[id].desc, web: /web/i.test(id + ' ' + modelMap[id].name) };
  }
  const MODE_INTRO = {
    code: 'Mode Code : colle ton code ou un message d\'erreur, ou décris ce que tu veux créer.',
    web: 'Mode Web : Ava cherche sur Internet et cite ses sources.',
    travail: 'Courriels, plans, synthèses, réunions : ce que tu me confies ici reste dans ton espace Travail.',
  };
  // Façons de discuter (Ava, Web, Code, Travail) : le même menu sur l'accueil et sur la page de recherche web
  const modesNav = (modes, actif) => (modes.length > 1 ? `<nav class="ava-modes" aria-label="Façon de discuter">${modes.map((m) => { const on = m.href === actif;
    return `<a href="${m.href}" class="${on ? 'on' : ''}"${on ? ' aria-current="true"' : ''} aria-label="${esc(m.label)}">${svg(m.icon)}<span class="l">${esc(m.label)}</span><span class="s" aria-hidden="true">${esc(m.label)}</span></a>`; }).join('')}</nav>` : '');
  const modesClic = (box) => box.querySelectorAll('.ava-modes a').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); location.assign(a.getAttribute('href')); }));
  function homeHello() {
    const onHome = location.pathname === '/';
    doc.classList.toggle('ava-hello-on', false);
    if (!onHome) return;
    const host = [...document.querySelectorAll('div.text-3xl > div')].find((d) => d.querySelector('h2') && (d.parentElement.classList.contains('text-center') || d.parentElement.classList.contains('text-start')));
    if (!host) return;
    host.classList.add('ava-hero-host');
    let box = document.getElementById('ava-hello');
    if (!box || box.parentElement !== host) {
      if (box) box.remove();
      box = document.createElement('div'); box.id = 'ava-hello';
      host.prepend(box);
    }
    const t = helloText(), md = currentMode(), modes = DR_MODES.filter(visibleFor), tr = inTravail();
    const curId = md ? md.id : '', isCode = /code/i.test(curId), isWeb = !!(md && md.web);
    const sub = tr ? MODE_INTRO.travail : isCode ? MODE_INTRO.code : isWeb ? MODE_INTRO.web : t.sub;
    const title = tr ? 'Travail' : isCode ? 'Programmation' : isWeb ? 'Recherche web' : t.hello;
    const key = [title, sub, curId, tr, modes.map((m) => m.href).join(',')].join('|');
    if (box.dataset.key !== key) { box.dataset.key = key;
      const known = !curId || modes.some((m) => m.href.endsWith('model=' + curId));
      box.innerHTML = avaLogo('ava-logo-home') + `<h2 class="ava-hello-t">${esc(title)}</h2><p class="ava-hello-s">${esc(sub)}</p>` +
        modesNav(modes, tr ? '/?ava=travail' : isWeb ? '/?ava=recherche' : curId ? '/?model=' + curId : '/') +
        (md && !known ? `<p class="ava-hello-mode" role="status">${svg(md.web ? 'globe' : 'sparkle')}${esc(md.name)}${md.desc ? ' <span>· ' + esc(md.desc) + '</span>' : ''}</p>` : '');
      modesClic(box);
    }
    doc.classList.add('ava-hello-on');
  }
  // Page de connexion : logo officiel au-dessus du formulaire
  function authLogo() {
    if (!location.pathname.startsWith('/auth')) return;
    const h = document.querySelector('form h1, h1'); if (!h || document.getElementById('ava-auth-logo')) return;
    const d = document.createElement('div'); d.id = 'ava-auth-logo'; d.innerHTML = avaLogo('ava-logo-auth');
    h.parentElement.insertBefore(d, h);
  }

  // ---------- thème clair / sombre, synchronisé avec le réglage d'Open WebUI (localStorage.theme) ----------
  const isDark = () => doc.classList.contains('dark');
  function applyTheme(mode) { // 'light' | 'dark' | 'system'
    set('theme', mode);
    const dark = mode === 'system' ? matchMedia('(prefers-color-scheme: dark)').matches : mode === 'dark';
    doc.classList.toggle('dark', dark);
    doc.classList.toggle('light', !dark);
    const m = document.querySelector('meta[name="theme-color"]'); if (m) m.setAttribute('content', dark ? '#10110F' : '#E7E9E0');
    renderPop();
  }

  // ---------- icônes (même trait que le dashboard) ----------
  const I = {
    plus: '<path d="M12 5v14M5 12h14"/>',
    chat: '<path d="M20.5 11.5a8.5 8.5 0 0 1-12.3 7.6L3.5 20.5l1.4-4.5a8.5 8.5 0 1 1 15.6-4.5z"/><path d="M12 8v7M8.5 11.5h7"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
    pin: '<path d="M12 17v5M8 3h8l-1 6 3 4H6l3-4z"/>',
    briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
    download: '<path d="M12 3v12m0 0-4.5-4.5M12 15l4.5-4.5M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    note: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    chev: '<path d="m9 6 6 6-6 6"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    code: '<path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M8 7h7"/>',
    sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    power: '<path d="M12 3v8"/><path d="M6.4 7.2a8 8 0 1 0 11.2 0"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5"/>',
    moon: '<path d="M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    flag: '<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>',
    shield: '<path d="M12 3 5 6v5c0 4.5 3 8.3 7 9.5 4-1.2 7-5 7-9.5V6z"/><path d="m9 12 2 2 4-4"/>',
    clone: '<rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4.5A1.5 1.5 0 0 1 3 13.5v-9A1.5 1.5 0 0 1 4.5 3h9A1.5 1.5 0 0 1 15 4.5V5"/><path d="M15 12.5v5M12.5 15h5"/>',
    family: '<circle cx="9" cy="7.5" r="3"/><path d="M3 20v-1a6 6 0 0 1 12 0v1"/><circle cx="17.5" cy="10" r="2.3"/><path d="M15.5 15.2a4.5 4.5 0 0 1 6.5 4v.8"/>',
    alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5"/><path d="M12 16.6v.01"/>',
    resume: '<path d="M5 12h12"/><path d="M13 7l5 5-5 5"/>',
    archive: '<rect x="3.5" y="4.5" width="17" height="4" rx="1"/><path d="M5.5 8.5v10a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1v-10"/><path d="M10 12.5h4"/>',
    trash: '<path d="M4.5 7h15"/><path d="M9.5 7V4.5h5V7"/><path d="M6.5 7l1 12.5h9l1-12.5"/>',
    compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  };
  const svg = (n) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${I[n]}</svg>`;

  const WEB_CHAT_MODELS = ['ava-famille-web']; // modèles du mode Web en conversation (l'onglet Web reste allumé)
  // « Ava – Code » de la famille : pour tout le monde dans une Ava installée par la trousse, administrateur compris ;
  let CODE_FAMILLE_SEULE = false;
  // Raccourcis : chaque entrée ouvre une nouvelle conversation avec le bon assistant, ou une page d'Open WebUI
  const ITEMS = [
    { href: '/', icon: 'chat', tip: 'Nouvelle conversation (Ava)', match: (u) => u.pathname === '/' && !u.searchParams.get('model') && !u.searchParams.get('ava') || u.pathname.startsWith('/c/') },
    { href: '/?ava=recherche', icon: 'globe', tip: 'Web', match: (u) => isSearchUrl(u) || WEB_CHAT_MODELS.includes(u.searchParams.get('model') || '') },
    { href: '/?model=ava-famille-code', icon: 'code', user: CODE_FAMILLE_SEULE, tip: 'Ava – Code', match: (u) => u.searchParams.get('model') === 'ava-famille-code' },
    { href: '/?ava=travail', icon: 'briefcase', work: true, tip: 'Travail', match: isTravailUrl },
    { href: '/?ava=notes', icon: 'note', tip: 'Notes', match: (u) => u.pathname.startsWith('/notes') || isNotesUrl(u) },
  ];

  function buildRail() {
    if (document.getElementById('ava-rail') || !document.body) return;
    const amb = document.createElement('div');
    amb.className = 'ava-ambient'; amb.setAttribute('aria-hidden', 'true');
    amb.innerHTML = '<span class="b1"></span><span class="b2"></span><span class="b3"></span><span class="b4"></span>';
    document.body.prepend(amb);

    const nav = document.createElement('nav');
    nav.id = 'ava-rail'; nav.setAttribute('aria-label', 'Ava');
    nav.innerHTML =
      `<a class="rail-logo" href="/" aria-label="Ava — accueil">${avaIcon()}</a>` +
      '<span class="spacer"></span>' +
      ITEMS.map((it, i) => `<a class="item${it.admin ? ' ava-admin-only' : ''}${it.user ? ' ava-user-only' : ''}${it.kb ? ' ava-kb-only' : ''}${it.work ? ' ava-work-only' : ''}" data-i="${i}" href="${it.href}"${it.ext ? ' target="_blank" rel="noopener"' : ''} aria-label="${it.tip}">${svg(it.icon)}<span class="tip">${it.tip}</span></a>`).join('') +
      `<button class="item" id="ava-recent-btn" aria-label="Conversations récentes" aria-expanded="false">${svg('history')}<span class="tip">Conversations récentes</span></button>` +
      `<button class="item" id="ava-search-btn" aria-label="Retrouver une conversation">${svg('search')}<span class="tip">Retrouver une conversation</span></button>` +
      '<div class="ava-pins" id="ava-pins"></div>' +
      `<a class="item" id="ava-family-btn" href="#famille" aria-label="Ma famille">${svg('family')}<span class="tip">Ma famille</span></a>` + // admin seulement
      `<button class="item" id="ava-tools-btn" aria-label="Boîte à outils : autodéfense numérique">${svg('shield')}<span class="tip">Boîte à outils : autodéfense numérique</span></button>` +
      '<span class="spacer" style="order:20"></span>' + // menu centré entre le logo et l'avatar (les boutons sont ordonnés par « order »)
      '<button class="item" id="ava-user-btn" aria-label="Mon compte"><span class="avatar"></span><span class="tip">Mon compte</span></button>' +
      `<button class="item" id="ava-theme-btn" aria-label="Changer de thème">${svg('sun')}<span class="tip">Thème clair / sombre</span></button>` +
      `<button class="item" id="ava-accent-btn" aria-label="Paramètres" aria-expanded="false">${svg('gear')}<span class="tip">Paramètres</span></button>` +
      `<button class="item" id="ava-report-rail" aria-label="Signaler ou suggérer">${svg('flag')}<span class="tip">Signaler ou suggérer</span></button>`; // visible seulement quand le coin est pris (coinPris)
    document.body.appendChild(nav);
    // Panneau cellulaire : trois sections et des libellés courts (le rail d'ordinateur garde ses infobulles)
    [['Discuter', 0], ['Outils', 10], ['Mon espace', 20]].forEach(([t, o]) => { const h = document.createElement('div'); h.className = 'ava-msec'; h.style.order = o; h.textContent = t; nav.appendChild(h); });
    // Même ordre que les onglets de l'accueil et le tiroir : Ava, Web, Code, Travail
    const M = [
      ['a.item[href="/"]', 'Nouvelle conversation', 1],
      ['a.item[href="/?ava=recherche"]', 'Web', 2],
      ['a.item[href="/?model=ava-famille-code"]', 'Code', 3],
      ['a.item[href="/?ava=travail"]', 'Travail', 4],
      ['#ava-recent-btn', 'Récentes', 5], ['#ava-search-btn', 'Recherche', 6], ['a.item[href="/?ava=notes"]', 'Notes', 7],
      ['#ava-tools-btn', 'Autodéfense numérique', 11], ['#ava-family-btn', 'Famille', 15],
      ['#ava-user-btn', 'Mon compte', 21], ['#ava-theme-btn', 'Thème', 22], ['#ava-accent-btn', 'Paramètres', 23], ['#ava-report-rail', 'Signaler', 24]];
    M.forEach(([sel, label, o]) => { const el = nav.querySelector(sel); if (!el) return; el.style.order = o; const m = document.createElement('span'); m.className = 'mtip'; m.textContent = label; el.appendChild(m); });
    // Ordinateur (2026-12-31) : un mot sous chaque icône quand la hauteur le permet (railMots) ; le globe et la loupe se confondaient
    [['a.item[href="/"]', 'Ava'], ['a.item[href="/?ava=recherche"]', 'Web'], ['a.item[href="/?model=ava-famille-code"]', 'Code'],
      ['a.item[href="/?ava=travail"]', 'Travail'], ['#ava-recent-btn', 'Récentes'], ['#ava-search-btn', 'Retrouver'], ['a.item[href="/?ava=notes"]', 'Notes'],
      ['#ava-tools-btn', 'Autodéfense'], ['#ava-family-btn', 'Famille'],
      ['#ava-user-btn', 'Compte'], ['#ava-theme-btn', 'Thème'], ['#ava-accent-btn', 'Paramètres'], ['#ava-report-rail', 'Signaler']]
      .forEach(([sel, mot]) => { const el = nav.querySelector(sel); if (!el) return; const m = document.createElement('span'); m.className = 'rmot'; m.setAttribute('aria-hidden', 'true'); m.textContent = mot; el.appendChild(m); });
    // Cellulaire : le rail devient un panneau ouvert par la pastille « Menu » en haut au centre
    const mnav = document.createElement('button');
    mnav.id = 'ava-mnav'; mnav.type = 'button'; mnav.setAttribute('aria-label', 'Menu d\'Ava'); mnav.setAttribute('aria-expanded', 'false');
    document.body.appendChild(mnav);
    mnav.innerHTML = svg('menu') + '<span>Menu</span>';
    mnav.addEventListener('click', (e) => { e.stopPropagation(); openDrawer(); });
    nav.querySelector('#ava-search-btn').addEventListener('click', (e) => { e.stopPropagation(); openSearch(); });
    const mark = document.createElement('div'); mark.id = 'ava-chat-mark'; mark.setAttribute('aria-hidden', 'true'); mark.innerHTML = avaLogo();
    document.body.appendChild(mark);
    document.addEventListener('scroll', (e) => { const el = e.target; if (el && el.id === 'messages-container') document.documentElement.classList.toggle('ava-scrolled', el.scrollTop > 24); }, true);

    const pop = document.createElement('div');
    pop.className = 'ava-pop'; pop.id = 'ava-pop'; pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Paramètres');
    document.body.appendChild(pop);

    nav.querySelector('#ava-theme-btn').addEventListener('click', () => applyTheme(isDark() ? 'light' : 'dark'));
    nav.querySelector('#ava-user-btn').addEventListener('click', (e) => { e.stopPropagation(); openUserMenu(); });
    nav.querySelector('#ava-report-rail').addEventListener('click', (e) => { e.stopPropagation(); buildReport(); document.getElementById('ava-report-btn')?.click(); });
    const btn = nav.querySelector('#ava-accent-btn');
    btn.addEventListener('click', (e) => { e.stopPropagation(); openSettings(); }); // l'engrenage ouvre Réglages (plein écran, onglet Préférences)
    document.addEventListener('click', (e) => { if (!pop.contains(e.target) && !btn.contains(e.target)) { pop.classList.remove('show'); btn.setAttribute('aria-expanded', 'false'); } });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') pop.classList.remove('show'); });
    const rec = document.createElement('div');
    rec.className = 'ava-recent'; rec.id = 'ava-recent'; rec.setAttribute('role', 'dialog'); rec.setAttribute('aria-label', 'Conversations récentes');
    document.body.appendChild(rec);
    const rbtn = nav.querySelector('#ava-recent-btn');
    rbtn.addEventListener('click', (e) => { e.stopPropagation(); if (!isMobile() && toggleSidebar()) return; const open = rec.classList.toggle('show'); rbtn.setAttribute('aria-expanded', open); if (open) loadChats(); });
    document.addEventListener('click', (e) => { if (!rec.contains(e.target) && !rbtn.contains(e.target)) { rec.classList.remove('show'); rbtn.setAttribute('aria-expanded', 'false'); } });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') rec.classList.remove('show'); });
    nav.querySelector('#ava-tools-btn').addEventListener('click', (e) => { e.stopPropagation(); openTools(); });
    nav.querySelector('#ava-family-btn').addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); openFamily(); });
    if (location.hash.startsWith('#outils')) openTools();
    markActive(); renderPop(); loadChats();
  }


  // ---------- « Signaler / suggérer » : bouton discret dans le coin, pour tous les comptes ----------
  // Enregistré dans Open WebUI (Administration → Évaluations → Retours), type « ava-report ».
  // Aucune conversation n'est jointe : seulement le texte écrit, la page et l'affichage. Export : scripts/ava_retours.py
  const REPORT_KINDS = { probleme: 'Problème', suggestion: 'Suggestion', observation: 'Observation' };
  // Dépôt GitHub d'Ava : un adulte peut AUSSI y publier son signalement (sujet public, rempli d'avance, sans conversation
  // ni nom de compte ; il faut un compte GitHub). Jamais proposé aux enfants ni aux ados. Modèle : .github/ISSUE_TEMPLATE/signalement.yml
  const AVA_DEPOT = 'https://github.com/Holrigue/AVA';
  const AVA_VERSION = '0.1.10';
  function reportGithubUrl(kind, text, ctx) {
    const q = new URLSearchParams({ template: 'signalement.yml', title: `[${REPORT_KINDS[kind] || 'Observation'}] ${text.replace(/\s+/g, ' ').slice(0, 70)}`,
      description: text, contexte: `Version d'Ava : ${AVA_VERSION}\nType : ${REPORT_KINDS[kind] || kind}\nPage : ${ctx.page}\nÉcran : ${ctx.screen}, thème ${ctx.theme}\nLangue : ${ctx.lang}` });
    return AVA_DEPOT + '/issues/new?' + q.toString();
  }
  // Mention discrète de la version (2026-12-20) : ordinateur, coin inférieur droit ; cellulaire, au bas du Menu
  // Pour l'administrateur, la mention signale aussi une nouvelle version publiée (voir « Mises à jour d'Ava » plus bas)
  const AVA_VERSION_TXT = () => { const i = majDispo(); return `Version préliminaire · v${AVA_VERSION}` + (i ? ` · v${i.v} disponible` : ''); };
  const AVA_VERSION_TIP = 'Ava est encore en développement : signale un problème ou une idée avec le drapeau.';
  function buildVersion() {
    if (document.getElementById('ava-version') || !document.body) return;
    const v = document.createElement('div'); v.id = 'ava-version'; v.textContent = AVA_VERSION_TXT();
    v.title = AVA_VERSION_TIP;
    const ouvrir = (e) => { if (!majDispo() || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return; e.preventDefault(); majCarte('maj'); };
    v.addEventListener('click', ouvrir); v.addEventListener('keydown', ouvrir);
    document.body.appendChild(v);
  }

  // ---------- Mises à jour d'Ava (2026-12-21) : un avis dans l'appli quand une nouvelle version est publiée ----------
  // Pour l'administrateur seulement : c'est lui qui installe. Vie privée : rien ne sort sans son accord. Ava lui demande
  // d'abord la permission ; ensuite, au plus une fois par jour, le navigateur lit le numéro de la dernière version sur la
  // page publique du projet (GitHub), sans témoin, sans référent, sans aucune information sur la famille.
  // Hors ligne ou réponse inattendue : rien ne s'affiche, nouvel essai 6 h plus tard. « Plus tard » : rappel dans 7 jours.
  // Changer d'avis : Réglages → Ava → Mises à jour (/?ava=maj). Mémoire de ce navigateur : ava-maj, ava-maj-info, ava-maj-tard.
  // Publier une version : AVA_VERSION (ci-dessus) doit égaler l'étiquette de la release (ex. v0.1.2 → '0.1.2').
  const MAJ_API = AVA_DEPOT.replace('https://github.com/', 'https://api.github.com/repos/') + '/releases/latest';
  const MAJ_JOUR = 864e5, MAJ_RAPPEL = 7 * MAJ_JOUR, MAJ_REESSAI = 6 * 36e5;
  const versionNum = (s) => { const m = /^v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})$/.exec(String(s || '').trim()); return m ? m.slice(1).map(Number) : null; };
  function plusRecente(a, b) { const x = versionNum(a), y = versionNum(b); if (!x || !y) return false; for (let k = 0; k < 3; k++) if (x[k] !== y[k]) return x[k] > y[k]; return false; }
  const majLire = (k) => { try { const o = JSON.parse(get(k) || 'null'); return o && typeof o === 'object' ? o : null; } catch (e) { return null; } };
  const majAdmin = () => !!(me && me.role === 'admin') && !doc.classList.contains('ava-auth');
  function majDispo() { // la nouvelle version connue (pour l'administrateur qui a accepté), sinon null
    if (!majAdmin() || get('ava-maj') !== 'oui') return null;
    const i = majLire('ava-maj-info'); return i && plusRecente(i.v, AVA_VERSION) ? i : null;
  }
  const majPlusTard = (i) => { if (i) set('ava-maj-tard', JSON.stringify({ v: i.v, t: Date.now() })); };
  let majEnCours = false;
  async function majVerifier(force) {
    const avant = majLire('ava-maj-info'), age = avant ? Date.now() - (Number(avant.t) || 0) : Infinity;
    if (majEnCours || get('ava-maj') !== 'oui' || (!force && age >= 0 && age < (avant && avant.err ? MAJ_REESSAI : MAJ_JOUR))) return;
    majEnCours = true;
    const ac = new AbortController(), minuterie = setTimeout(() => ac.abort(), 8000);
    try {
      const r = await fetch(MAJ_API, { credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', headers: { Accept: 'application/vnd.github+json' }, signal: ac.signal });
      if (!r.ok) throw new Error(String(r.status));
      const j = await r.json(), v = String((j && j.tag_name) || '').trim().replace(/^v/, '');
      if (!versionNum(v)) throw new Error('version');
      const url = typeof j.html_url === 'string' && j.html_url.startsWith(AVA_DEPOT + '/releases/') ? j.html_url : AVA_DEPOT + '/releases/latest';
      set('ava-maj-info', JSON.stringify({ t: Date.now(), v, url }));
    } catch (e) { // on garde ce qu'on savait déjà
      set('ava-maj-info', JSON.stringify({ ...(avant && versionNum(avant.v) ? { v: avant.v, url: avant.url } : {}), t: Date.now(), err: 1 }));
    } finally { clearTimeout(minuterie); majEnCours = false; }
    const c = document.getElementById('ava-maj'); if (c && c.dataset.mode === 'reglage') majCarte('reglage');
    majTick();
  }
  function majFermer() { document.getElementById('ava-maj')?.remove(); }
  function majCarte(mode) {
    let c = document.getElementById('ava-maj');
    if (!c) {
      c = document.createElement('div'); c.id = 'ava-maj'; c.className = 'ava-pop show';
      c.setAttribute('role', 'dialog'); c.setAttribute('aria-labelledby', 'ava-maj-t');
      c.addEventListener('click', majClic); document.body.appendChild(c);
    }
    c.dataset.mode = mode;
    const i = majDispo(), info = majLire('ava-maj-info'), oui = get('ava-maj') === 'oui';
    const x = '<button type="button" class="ava-maj-x" data-maj="fermer" aria-label="Fermer">×</button>';
    const comment = 'Pour mettre à jour : télécharge le nouveau kit, extrais-le, puis relance «\u00a0Installer Ava\u00a0». Tes comptes et tes conversations sont gardés.';
    const voir = (lbl) => `<a class="prim" data-maj="voir" href="${esc(i.url || AVA_DEPOT + '/releases/latest')}" target="_blank" rel="noopener noreferrer">${lbl}</a>`;
    if (mode === 'accord') {
      c.innerHTML = '<h4 id="ava-maj-t">Nouvelles versions d\'Ava</h4>' +
        '<p>Veux-tu qu\'Ava t\'avertisse quand une nouvelle version est publiée ? Une fois par jour, elle regardera la page publique du projet sur GitHub. Rien sur toi ni sur ta famille n\'est envoyé.</p>' +
        '<div class="ava-maj-row"><button type="button" class="prim" data-maj="oui">Oui, avertis-moi</button><button type="button" data-maj="non">Non merci</button></div>' +
        '<small>Tu pourras changer d\'avis dans Réglages, section Ava, «\u00a0Mises à jour\u00a0».</small>';
    } else if (mode === 'maj' && i) {
      c.innerHTML = x + `<h4 id="ava-maj-t">Nouvelle version d'Ava : v${esc(i.v)}</h4><p>Tu as la v${AVA_VERSION}. ${comment}</p>` +
        `<div class="ava-maj-row">${voir('Voir les nouveautés')}<button type="button" data-maj="tard">Plus tard</button></div>`;
    } else if (mode === 'reglage') {
      const quand = info && info.t ? `<small>Dernière vérification : ${esc(new Date(info.t).toLocaleString('fr-CA', { dateStyle: 'medium', timeStyle: 'short' }))}</small>` : '';
      const etat = !oui ? '<p>Vérification désactivée : Ava ne contacte pas GitHub.</p>'
        : i ? `<p><b>Nouvelle version disponible : v${esc(i.v)}.</b> ${comment}</p>`
        : info && info.err ? '<p>Ava vérifie une fois par jour. La dernière vérification n\'a pas pu joindre GitHub (hors ligne ?) : nouvel essai dans quelques heures.</p>'
        : info && info.v ? '<p>Ava vérifie une fois par jour. Tu as la dernière version.</p>' : '<p>Ava vérifie une fois par jour. Vérification en cours…</p>';
      c.innerHTML = x + `<h4 id="ava-maj-t">Mises à jour d'Ava</h4><p>Ta version : v${AVA_VERSION}.</p>${etat}` +
        `<div class="ava-maj-row">${oui ? (i ? voir('Voir les nouveautés') : '<button type="button" class="prim" data-maj="verifier">Vérifier maintenant</button>') + '<button type="button" data-maj="non">Ne plus vérifier</button>'
          : '<button type="button" class="prim" data-maj="oui">Activer la vérification</button>'}</div>` + (oui ? quand : '');
    } else { majFermer(); return; }
    majVersion();
  }
  function majClic(e) {
    const b = e.target.closest('[data-maj]'); if (!b) return;
    const a = b.dataset.maj, mode = document.getElementById('ava-maj')?.dataset.mode;
    if (a === 'voir') { majPlusTard(majDispo()); setTimeout(majFermer, 300); return; } // le lien s'ouvre dans un nouvel onglet
    e.preventDefault();
    if (a === 'oui') { set('ava-maj', 'oui'); if (mode === 'reglage') majCarte('reglage'); else majFermer(); majVerifier(true); }
    else if (a === 'non') { set('ava-maj', 'non'); set('ava-maj-info', null); set('ava-maj-tard', null); if (mode === 'reglage') majCarte('reglage'); else majFermer(); }
    else if (a === 'verifier') { b.disabled = true; b.textContent = 'Vérification…'; majVerifier(true); }
    else if (a === 'tard' || a === 'fermer') { if (mode === 'maj') majPlusTard(majDispo()); majFermer(); }
    majVersion();
  }
  function majVersion() { // la mention discrète du coin (ordinateur) devient un bouton quand une nouvelle version existe
    const v = document.getElementById('ava-version'); if (!v) return;
    const i = majDispo(), txt = AVA_VERSION_TXT();
    if (v.textContent !== txt) v.textContent = txt; // seulement si le texte change : sinon l'observateur relancerait l'habillage
    if (v.classList.contains('maj') === !!i) return;
    v.classList.toggle('maj', !!i);
    if (i) { v.setAttribute('role', 'button'); v.tabIndex = 0; v.title = 'Nouvelle version d\'Ava : voir comment mettre à jour'; }
    else { v.removeAttribute('role'); v.removeAttribute('tabindex'); v.title = AVA_VERSION_TIP; }
  }
  function majTick() {
    if (!majAdmin()) { majFermer(); majVersion(); return; }
    if (/[?&]ava=maj\b/.test(location.search)) { history.replaceState(history.state, '', '/'); majCarte('reglage'); majVerifier(false); return; }
    const choix = get('ava-maj');
    if (choix === 'oui') majVerifier(false);
    majVersion();
    // Jamais par-dessus une autre fenêtre (visite guidée, mot d'accueil, « Quoi de neuf » d'Open WebUI…) : l'avis attend
    if (document.getElementById('ava-maj') || document.getElementById('ava-tour') || document.getElementById('ava-welcome') || document.querySelector('[aria-modal="true"]')) return;
    if (!choix) { majCarte('accord'); return; }
    const i = majDispo(), tard = majLire('ava-maj-tard');
    if (i && !(tard && tard.v === i.v && Date.now() - tard.t < MAJ_RAPPEL)) majCarte('maj');
  }

  // ---------- « Mes sources » : installé tout seul par le navigateur de l'administrateur (kit) ----------
  // Le kit n'a aucune clé d'API. À la première visite de l'administrateur, son navigateur installe, avec sa propre
  // session, la fonction « Mes sources » fournie par le kit (/static/kit/ava_sources.py), l'active et lui donne sa fiche :
  // web, images et code coupés ; visible pour les mêmes personnes que l'Ava de la famille (sinon l'administrateur seul).
  // Une fois par version d'Ava (mémoire de ce navigateur : ava-sources). Une version plus récente dans le kit remplace
  // l'ancienne ; déjà installée et à jour, désactivée par l'administrateur, ou absente du kit : on n'y touche pas.
  const SRC_FID = 'ava_sources', SRC_NOM = 'Ava – Mes sources', SRC_FAMILLE = ['ava-famille', 'ava:latest'];
  const SRC_DESC = 'Répond seulement à partir de tes documents (tape « # » pour les choisir), avec une source pour chaque affirmation. Rien ne sort de la maison.';
  const SRC_CAP = { file_upload: true, citations: true, web_search: false, image_generation: false, code_interpreter: false, vision: false, usage: false, file_context: false };
  const fnVersion = (code) => ((/^\s*version:\s*([\d.]+)\s*$/m.exec(code || '') || [])[1] || '0').split('.').map(Number);
  const fnPlusRecente = (a, b) => { for (let k = 0; k < Math.max(a.length, b.length); k++) { const x = a[k] || 0, y = b[k] || 0; if (x !== y) return x > y; } return false; };
  let srcTente = false; // un essai par chargement de page au plus (un échec passager se reprend à la prochaine visite)
  // La page « Ce que mes parents voient » : montrée une fois à chaque jeune, puis de nouveau quand les règles ou son rôle changent
  const parentsCle = (g, m) => [g.politiqueVersion, (g.politique || {}).alerteDanger || 'signal-sans-contenu', m.role].join('|');
  let parentsTente = false;
  async function parentsAuto() {
    if (parentsTente || !me || me.role === 'admin' || doc.classList.contains('ava-auth') || get('ava-visite-off') || location.pathname !== '/') return;
    if (!get(TOUR_SEEN()) || document.getElementById('ava-tour') || document.querySelector('#ava-parents.show, #ava-profils.show')) return; // la visite guidée d'abord
    parentsTente = true;
    try { const g = await famG('etat'), m = g && g.ok && g.migre && (g.membres || []).find((x) => x.id === me.id);
      if (m && ['enfant', 'ado'].includes(m.role) && get('ava-parents-vu:' + me.id) !== parentsCle(g, m)) openParents(); } catch (e) {}
  }
  // Gardien de la famille (ava_famille) : installé comme « Mes sources », à la visite de l'administrateur, depuis le kit
  const FG_NOM = 'Ava – Famille', FG_DESC = 'Gardien de « Ma famille » : réglages par personne, co-parents, appareils, signal sans contenu.';
  let fgTente = false;
  async function gardienInstaller() {
    if (fgTente || !me || !majAdmin() || get('ava-famille-gardien') === AVA_VERSION) return;
    fgTente = true;
    const api = (p, o = {}) => nativeFetch(p, { ...o, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' } });
    const fait = () => set('ava-famille-gardien', AVA_VERSION);
    try {
      const f = await nativeFetch('/static/kit/ava_famille.py', { cache: 'no-store' });
      if (f.status === 404) return fait();
      const code = f.ok ? await f.text() : '';
      if (!/^class Pipe\b/m.test(code)) return;
      const liste = await api('/api/v1/functions/'); if (!liste.ok) return;
      const existe = (await liste.json()).some((x) => x.id === FG);
      if (existe) { const c = await api(`/api/v1/functions/id/${FG}`); if (!c.ok) return; const cur = await c.json();
        if (fnPlusRecente(fnVersion(code), fnVersion(cur.content))) {
          const r = await api(`/api/v1/functions/id/${FG}/update`, { method: 'POST', body: JSON.stringify({ id: FG, name: cur.name || FG_NOM, content: code, meta: cur.meta || { description: FG_DESC } }) });
          if (!r.ok) return; }
      } else { const r = await api('/api/v1/functions/create', { method: 'POST', body: JSON.stringify({ id: FG, name: FG_NOM, content: code, meta: { description: FG_DESC } }) });
        if (!r.ok) return; if (!(await r.json().catch(() => ({}))).is_active) await api(`/api/v1/functions/id/${FG}/toggle`, { method: 'POST' }); }
      // fiche cachée, lisible par tout compte connecté : chacun demande SES informations ; le gardien vérifie qui demande
      const grants = [{ principal_type: 'user', principal_id: '*', permission: 'read' }];
      const ok = (await api('/api/v1/models/model?id=' + FG)).ok;
      const fr = await api('/api/v1/models/' + (ok ? 'model/update?id=' + FG : 'create'), { method: 'POST', body: JSON.stringify({ id: FG, base_model_id: null, name: FG_NOM, params: {}, meta: { hidden: true, description: 'Gardien de « Ma famille » (caché).' }, access_grants: grants }) });
      if (!fr.ok) return;
      await api('/api/models');
      fait();
    } catch (e) {}
  }
  async function sourcesInstaller() {
    if (srcTente || !me || !majAdmin() || get('ava-sources') === AVA_VERSION) return;
    srcTente = true;
    const api = (p, o = {}) => nativeFetch(p, { ...o, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' } });
    const fait = () => set('ava-sources', AVA_VERSION);
    try {
      const f = await nativeFetch('/static/kit/ava_sources.py', { cache: 'no-store' });
      if (f.status === 404) return fait(); // cette installation ne fournit pas le fichier : rien à faire pour cette version
      const code = f.ok ? await f.text() : '';
      if (!/^class Pipe\b/m.test(code)) return;
      const liste = await api('/api/v1/functions/'); if (!liste.ok) return;
      if ((await liste.json()).some((x) => x.id === SRC_FID)) {
        const c = await api(`/api/v1/functions/id/${SRC_FID}`); if (!c.ok) return;
        const cur = await c.json();
        if (fnPlusRecente(fnVersion(code), fnVersion(cur.content))) {
          const r = await api(`/api/v1/functions/id/${SRC_FID}/update`, { method: 'POST', body: JSON.stringify({ id: SRC_FID, name: cur.name || SRC_NOM, content: code, meta: cur.meta || { description: SRC_DESC } }) });
          if (!r.ok) return;
          await api('/api/models'); // le serveur relit sa liste de modèles
        }
        return fait();
      }
      const r = await api('/api/v1/functions/create', { method: 'POST', body: JSON.stringify({ id: SRC_FID, name: SRC_NOM, content: code, meta: { description: SRC_DESC } }) });
      if (!r.ok) return;
      if (!(await r.json().catch(() => ({}))).is_active) await api(`/api/v1/functions/id/${SRC_FID}/toggle`, { method: 'POST' });
      let grants = [], image = '';
      for (const id of SRC_FAMILLE) { // les mêmes personnes que l'Ava de la famille y ont accès
        const m = await api('/api/v1/models/model?id=' + encodeURIComponent(id)); if (!m.ok) continue;
        const j = await m.json().catch(() => null); if (!j || !j.id) continue;
        grants = (j.access_grants || []).map((g) => ({ principal_type: g.principal_type, principal_id: g.principal_id, permission: g.permission }));
        image = (j.meta && j.meta.profile_image_url) || ''; break;
      }
      const meta = { description: SRC_DESC, capabilities: SRC_CAP, ...(image ? { profile_image_url: image } : {}) };
      const existe = (await api('/api/v1/models/model?id=' + SRC_FID)).ok;
      const fr = await api('/api/v1/models/' + (existe ? 'model/update?id=' + SRC_FID : 'create'), { method: 'POST', body: JSON.stringify({ id: SRC_FID, base_model_id: null, name: SRC_NOM, params: {}, meta, access_grants: grants }) });
      if (!fr.ok) return;
      await api('/api/models'); // le serveur relit sa liste de modèles : « Ava – Mes sources » répond tout de suite
      fait();
    } catch (e) {}
  }

  // ---------- Trousse : le reste d'Ava, installé tout seul par le navigateur de l'administrateur ----------
  // Règle du projet : une Ava installée par la trousse a les mêmes fonctions que l'installation d'origine. Deux fichiers :
  // /static/kit/installation.json (généré par scripts/trousse_manifeste.py depuis les sources de l'installation d'origine :
  // préréglages Ava, Code, Web, Autodéfense et tâches, filtres âge, vérification et vision, relais Recherche, réglages) et
  // /static/kit/machine.json (écrit par l'installateur : modèles choisis pour cet ordinateur, recherche web acceptée ou non).
  // Les jetons {{…}} du premier sont remplacés par les valeurs du second. Appliqué une fois par contenu (empreinte) ; absent
  // (installation d'origine) : rien. Un échec se reprend à la visite suivante. Les permissions que « Ma famille » gère
  // (web, mémoire, fichiers, documents) ne sont jamais touchées ici ; une fonction désactivée par l'administrateur le reste.
  // trousse:debut (fonctions pures, essayées par tests/kit/test_manifeste.py)
  const TR_GERE = { features: ['web_search', 'memories'], chat: ['file_upload'], workspace: ['knowledge'] }; // = PERM_OWUI du gardien
  const trEmpreinte = (t) => { let h = 2166136261; for (let i = 0; i < t.length; i++) { h ^= t.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h.toString(36); };
  const trGere = (s, p) => (TR_GERE[s] || []).includes(p);
  function trRemplir(v, M) { // jeton seul → valeur typée (null : la clé disparaît) ; jeton dans un texte → texte
    if (typeof v === 'string') {
      const seul = /^\{\{([A-Z_]+)\}\}$/.exec(v);
      if (seul && seul[1] in M) return M[seul[1]] === null ? undefined : M[seul[1]];
      return v.replace(/\{\{([A-Z_]+)\}\}/g, (x, k) => (k in M && M[k] !== null && typeof M[k] !== 'object' ? String(M[k]) : x));
    }
    if (Array.isArray(v)) return v.map((x) => trRemplir(x, M)).filter((x) => x !== undefined);
    if (v && typeof v === 'object') { const o = {}; for (const [k, x] of Object.entries(v)) { const y = trRemplir(x, M); if (y !== undefined) o[k] = y; } return o; }
    return v;
  }
  function trPermissions(p, R) { // même profil que owui_famille.family_permissions, sans les permissions de « Ma famille »
    p = JSON.parse(JSON.stringify(p || {}));
    for (const s of R.tout_faux) for (const k of Object.keys(p[s] || {})) if (!trGere(s, k)) p[s][k] = false;
    p.chat = p.chat || {};
    for (const k of R.chat_faux) if (!trGere('chat', k)) p.chat[k] = false;
    for (const k of R.chat_vrai) if (!trGere('chat', k)) p.chat[k] = true;
    for (const k of Object.keys(p.features || {})) if (!trGere('features', k)) p.features[k] = R.features_seulement.includes(k);
    return p;
  }
  // trousse:fin
  let trTente = false;
  async function trousseInstaller() {
    if (trTente || !me || !majAdmin()) return;
    trTente = true;
    const api = (p, o = {}) => nativeFetch(p, { ...o, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json', ...(o.headers || {}) } });
    const post = (p, b) => api(p, { method: 'POST', body: JSON.stringify(b) });
    const lire = async (p) => { const r = await nativeFetch(p, { cache: 'no-store' }); return r.ok ? r.text() : null; };
    // listes paginées d'Open WebUI 0.14 (30 par page) : toutes les pages
    const toutes = async (p) => { const out = []; for (let n = 1; n <= 50; n++) {
      const r = await api(p + (p.includes('?') ? '&' : '?') + 'page=' + n); if (!r.ok) return null;
      const j = await r.json(), it = Array.isArray(j) ? j : j.items || []; out.push(...it);
      if (!it.length || Array.isArray(j) || (j.total != null && out.length >= j.total)) break; } return out; };
    try {
      const [ti, tm, ta] = await Promise.all([lire('/static/kit/installation.json'), lire('/static/kit/machine.json'), lire('/static/kit/autodefense.json')]);
      if (!ti || !tm) return;
      const emp = trEmpreinte(ti + tm + (ta || '') + AVA_VERSION);
      if (get('ava-trousse') === emp) return;
      // un seul onglet à la fois (le téléversement des fiches prend une minute ou deux)
      const enCours = Number(get('ava-trousse-encours') || 0);
      if (enCours && Date.now() - enCours < 10 * 60000) return;
      set('ava-trousse-encours', String(Date.now()));
      const I = JSON.parse(ti), M = JSON.parse(tm), C = I.config || {};
      const actif = (x) => !x.si || !!M[x.si];
      const tous = [{ principal_type: 'user', principal_id: '*', permission: 'read' }];
      const grants = (a) => (a === 'tous' ? tous : []);
      let ok = true;
      const essai = async (nom, f) => { try { if ((await f()) === false) { ok = false; console.warn('[Ava] trousse :', nom); } } catch (e) { ok = false; console.warn('[Ava] trousse :', nom, e); } };
      const modele = async (m) => { // crée la fiche ; sinon met à jour son contenu (les droits d'accès restent ceux choisis)
        const { acces, si, ...corps } = m;
        const r = await api('/api/v1/models/model?id=' + encodeURIComponent(corps.id));
        if (r.ok) {
          const cur = await r.json();
          if (corps.base_model_id === null && cur.id) return true; // fiche de modèle de base déjà là
          return (await post('/api/v1/models/model/update?id=' + encodeURIComponent(corps.id), { ...corps, is_active: cur.is_active !== false })).ok;
        }
        const c = await post('/api/v1/models/create', { ...corps, access_grants: grants(acces), is_active: true });
        if (!c.ok) return false;
        return (await post('/api/v1/models/model/access/update', { id: corps.id, access_grants: grants(acces) })).ok;
      };
      // 1. Fonctions : code servi par /static/kit/<fichier> ; une version plus récente remplace l'ancienne
      for (const f of (I.fonctions || []).filter(actif)) await essai(f.id, async () => {
        const code = await lire('/static/kit/' + f.fichier);
        if (!code || !/^class (Filter|Pipe)\b/m.test(code)) return false;
        const desc = ((/^\s*description:\s*(.+)$/m.exec(code) || [])[1] || '').trim();
        const l = await api('/api/v1/functions/'); if (!l.ok) return false;
        const existe = (await l.json()).some((x) => x.id === f.id);
        const valves = trRemplir(f.valves || {}, M);
        if (existe) {
          const c = await api(`/api/v1/functions/id/${f.id}`); if (!c.ok) return false;
          const cur = await c.json();
          if (fnPlusRecente(fnVersion(code), fnVersion(cur.content))
              && !(await post(`/api/v1/functions/id/${f.id}/update`, { id: f.id, name: cur.name || f.nom, content: code, meta: cur.meta || { description: desc } })).ok) return false;
        } else {
          const c = await post('/api/v1/functions/create', { id: f.id, name: f.nom, content: code, meta: { description: desc } });
          if (!c.ok) return false;
          const j = await c.json().catch(() => ({}));
          if (!j.is_active) await post(`/api/v1/functions/id/${f.id}/toggle`, {});
          if (f.global && !j.is_global) await post(`/api/v1/functions/id/${f.id}/toggle/global`, {});
        }
        const v0 = await api(`/api/v1/functions/id/${f.id}/valves`);
        const cur = v0.ok ? (await v0.json().catch(() => null)) || {} : {};
        if (!(await post(`/api/v1/functions/id/${f.id}/valves/update`, { ...cur, ...valves })).ok) return false;
        if (f.fiche) return modele({ id: f.id, base_model_id: null, name: f.fiche.name, params: {}, meta: f.fiche.meta, acces: f.fiche.acces });
      });
      // 2. Base « Autodéfense numérique » : les fiches de la boîte à outils, téléversées une fois par version des fiches
      M.BASE_AUTODEFENSE = null;
      const B = C.base_autodefense;
      if (B && ta) await essai('base autodéfense', async () => {
        const A = JSON.parse(ta), desc = `${B.description} · fiches v${A.version || 0}`;
        const bases = await toutes('/api/v1/knowledge/'); if (!bases) return false;
        let k = bases.find((x) => x.name === B.nom);
        if (!k) { const c = await post('/api/v1/knowledge/create', { name: B.nom, description: desc, access_grants: grants(B.acces) }); if (!c.ok) return false; k = await c.json(); }
        const fichiers = await toutes(`/api/v1/knowledge/${k.id}/files`); if (!fichiers) return false;
        const deja = new Map(fichiers.map((x) => [(x.meta && x.meta.name) || x.filename, x.id]));
        const neuve = (k.description || '') !== desc && fichiers.length > 0; // fiches d'une version précédente : remplacées
        for (const fi of A.fiches || []) {
          if (!fi.fichier || !fi.md) continue;
          if (deja.has(fi.fichier)) { if (!neuve) continue; await post(`/api/v1/knowledge/${k.id}/file/remove`, { file_id: deja.get(fi.fichier) }); }
          const fd = new FormData(); fd.append('file', new Blob([fi.md], { type: 'text/markdown' }), fi.fichier);
          const u = await nativeFetch('/api/v1/files/?process=true&process_in_background=false', { method: 'POST', headers: { Authorization: 'Bearer ' + (get('token') || '') }, body: fd });
          if (!u.ok) return false;
          const a = await post(`/api/v1/knowledge/${k.id}/file/add`, { file_id: (await u.json()).id });
          if (!a.ok && !/duplicate/i.test(await a.text())) return false;
        }
        if ((k.description || '') !== desc && !(await post(`/api/v1/knowledge/${k.id}/update`, { name: B.nom, description: desc, access_grants: grants(B.acces) })).ok) return false;
        M.BASE_AUTODEFENSE = [{ id: k.id, name: B.nom, type: 'collection' }];
      });
      // 3. Préréglages et fiches des modèles de base
      for (const m of (I.modeles || []).filter(actif)) {
        if (m.id === 'ava-autodefense' && !M.BASE_AUTODEFENSE) { ok = false; continue; } // reprise à la prochaine visite
        await essai(m.id, () => modele(trRemplir(m, M)));
      }
      // 4. Réglages : permissions de la famille, fichiers joints, tâches d'arrière-plan, recherche web, modèle par défaut
      if (C.permissions_famille) await essai('permissions', async () => {
        const r = await api('/api/v1/users/default/permissions'); if (!r.ok) return false;
        return (await post('/api/v1/users/default/permissions', trPermissions(await r.json(), C.permissions_famille))).ok;
      });
      if (C.suggestions) await essai('suggestions', async () => (await post('/api/v1/configs/suggestions', { suggestions: C.suggestions })).ok);
      if (C.dictee && M.DICTEE) await essai('dictée', async () => {
        const r = await api('/api/v1/audio/config'); if (!r.ok) return false;
        const a = await r.json();
        return (await post('/api/v1/audio/config/update', { tts: a.tts, stt: { ...a.stt, ...trRemplir(C.dictee, M) } })).ok;
      });
      if (C.fichiers || C.sources) await essai('fichiers', async () => (await post('/api/v1/retrieval/config/update', { ...(C.fichiers || {}), ...(C.sources || {}) })).ok);
      await essai('modèle système', async () => {
        const r = await api('/api/v1/system_model/config'); if (!r.ok) return false;
        return (await post('/api/v1/system_model/config/update', { ...(await r.json()), ...(C.modele_systeme || {}), ...(M.WEB_ACTIF ? C.modele_systeme_web || {} : {}) })).ok;
      });
      await essai('recherche web', async () => {
        const r = await api('/api/v1/retrieval/config'); if (!r.ok) return false;
        const web = { ...((await r.json()).web || {}), ...(M.WEB_ACTIF ? trRemplir(C.web || {}, M) : { ENABLE_WEB_SEARCH: false }) };
        return (await post('/api/v1/retrieval/config/update', { web })).ok;
      });
      if (C.modele_par_defaut) await essai('groupe Famille', async () => { // la famille ouvre « Ava » ; l'administrateur garde son Ava
        const l = await api('/api/v1/groups/'); if (!l.ok) return false;
        let g = (await l.json()).find((x) => x.name === 'Famille'), neuf = false;
        if (!g) { const c = await post('/api/v1/groups/create', { name: 'Famille', description: 'Géré par Ava : Ma famille' }); if (!c.ok) return false; g = await c.json(); neuf = true; }
        const full = await (await api('/api/v1/groups/id/' + g.id)).json();
        const data = { ...(full.data || {}) }, cfg = { ...(data.config || {}) };
        if (!neuf && (cfg.default_models || []).length) return true;
        cfg.default_models = [C.modele_par_defaut]; data.config = cfg;
        let perms = full.permissions || {};
        if (neuf) { // un groupe créé par l'API reçoit TOUTES les permissions : profil de la famille, comme le gardien le veut
          const d = await api('/api/v1/users/default/permissions');
          perms = trPermissions(d.ok ? await d.json() : {}, C.permissions_famille || { tout_faux: [], chat_faux: [], chat_vrai: [], features_seulement: [] });
          for (const [s, ks] of Object.entries(TR_GERE)) for (const k of ks) { perms[s] = perms[s] || {}; perms[s][k] = false; }
        }
        return (await post(`/api/v1/groups/id/${g.id}/update`, { name: full.name, description: full.description || '', permissions: perms, data })).ok;
      });
      await api('/api/models'); // le serveur relit sa liste de modèles
      if (ok) set('ava-trousse', emp);
      console.info('[Ava] trousse :', ok ? 'installée' : 'incomplète (reprise à la prochaine visite)');
    } catch (e) { console.warn('[Ava] trousse', e); }
    set('ava-trousse-encours', null);
  }
  function buildReport() {
    buildVersion();
    if (document.getElementById('ava-report-btn') || !document.body) return;
    const b = document.createElement('button');
    b.id = 'ava-report-btn'; b.type = 'button'; b.setAttribute('aria-label', 'Signaler ou suggérer'); b.setAttribute('aria-expanded', 'false');
    b.innerHTML = svg('flag') + '<span class="tip">Signaler ou suggérer</span>';
    const pane = document.createElement('div');
    pane.id = 'ava-report'; pane.className = 'ava-pop'; pane.setAttribute('role', 'dialog'); pane.setAttribute('aria-label', 'Signaler ou suggérer');
    pane.innerHTML = '<h4>Une observation ?</h4><p>Transmise à la personne qui gère ton Ava, pour l\'améliorer. Aucune conversation n\'est jointe.</p>' +
      '<div class="seg" id="ava-report-kind">' + Object.entries(REPORT_KINDS).map(([k, v], i) => `<button type="button" data-k="${k}" class="${i ? '' : 'on'}">${v}</button>`).join('') + '</div>' +
      '<label class="lbl" for="ava-report-text">Qu\'as-tu remarqué ?</label><textarea id="ava-report-text" rows="5" maxlength="2000" placeholder="Ex. : le bouton X ne répond pas sur mon cellulaire ; ce serait pratique de…"></textarea>' +
      '<div class="ava-report-row"><span id="ava-report-msg" role="status"></span><button type="button" id="ava-report-send">Envoyer</button></div>';
    document.body.append(b, pane);
    const close = () => { pane.classList.remove('show'); b.setAttribute('aria-expanded', 'false'); };
    b.addEventListener('click', (e) => { e.stopPropagation(); const o = pane.classList.toggle('show'); b.setAttribute('aria-expanded', o); if (o) { pane.querySelector('.ava-report-gh')?.remove(); pane.querySelector('#ava-report-msg').textContent = ''; setTimeout(() => pane.querySelector('textarea').focus(), 50); } });
    document.addEventListener('click', (e) => { if (!pane.contains(e.target) && !b.contains(e.target)) close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
    pane.querySelector('#ava-report-kind').addEventListener('click', (e) => { const k = e.target.closest('[data-k]'); if (!k) return; pane.querySelectorAll('#ava-report-kind [data-k]').forEach((x) => x.classList.toggle('on', x === k)); });
    pane.querySelector('#ava-report-send').addEventListener('click', async () => {
      const ta = pane.querySelector('textarea'), msg = pane.querySelector('#ava-report-msg'), text = ta.value.trim();
      if (!text) { msg.textContent = 'Écris quelques mots d\'abord.'; ta.focus(); return; }
      const kind = pane.querySelector('#ava-report-kind .on')?.dataset.k || 'observation';
      const page = location.pathname.replace(/^\/c\/[^/]+/, '/c/…'); // l'identifiant de conversation n'est pas transmis
      const body = { type: 'ava-report', data: { reason: kind, comment: text },
        meta: { tags: ['ava-report', kind], page, screen: isMobile() ? 'cellulaire' : innerWidth < 1100 ? 'tablette' : 'ordinateur',
                theme: isDark() ? 'sombre' : 'clair', fond: doc.getAttribute('data-ava-bg'), lang: navigator.language, at: new Date().toISOString() } };
      msg.textContent = 'Envoi…';
      try {
        const r = await fetch('/api/v1/evaluations/feedback', { method: 'POST', headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        if (!r.ok) throw new Error(r.status);
        ta.value = ''; msg.textContent = 'Merci ! C\'est transmis.';
        await exLoadProfil();
        if (exProfil === 'adulte') { // l'équipe d'Ava (GitHub) : sur demande seulement, jamais pour un enfant ou un ado
          let gh = pane.querySelector('.ava-report-gh');
          if (!gh) { gh = document.createElement('div'); gh.className = 'ava-report-gh'; pane.append(gh); }
          gh.innerHTML = '<p>Tu veux aussi aider l\'équipe d\'Ava à l\'améliorer ?</p>' +
            `<a href="${esc(reportGithubUrl(kind, text, body.meta))}" target="_blank" rel="noopener noreferrer">Publier aussi sur GitHub</a>` +
            '<small>Public : il faut un compte GitHub. Relis le message et retire toute information personnelle avant de le publier.</small>';
          gh.querySelector('a').addEventListener('click', () => setTimeout(() => { gh.remove(); close(); }, 300));
        } else setTimeout(close, 1600);
      } catch (e) { msg.textContent = 'Envoi impossible pour l\'instant. Réessaie plus tard.'; }
    });
  }

  // ---------- conversations récentes et épinglées (API d'Open WebUI, avec la session de l'utilisateur) ----------
  let chats = { pinned: [], recent: [] }, lastLoad = 0;
  const api = (path, opt = {}) => fetch('/api/v1/chats' + path, { ...opt, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' } })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)));
  function ago(ts) {
    const s = Math.max(0, Date.now() / 1000 - ts);
    if (s < 60) return 'à l\'instant';
    if (s < 3600) return 'il y a ' + Math.floor(s / 60) + ' min';
    if (s < 86400) return 'il y a ' + Math.floor(s / 3600) + ' h';
    if (s < 7 * 86400) return 'il y a ' + Math.floor(s / 86400) + ' j';
    return new Date(ts * 1000).toLocaleDateString('fr-CA', { day: 'numeric', month: 'short' });
  }
  const esc = (t) => String(t || 'Sans titre').replace(/[&<>"]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));
  // Une seule demande à la fois, et pas plus d'une toutes les 1,5 s même forcée (R13 : la liste était demandée 4 fois à l'ouverture)
  let chatsLoading = null;
  async function loadChats(force) {
    if (!get('token') || doc.classList.contains('ava-auth')) return;
    if (chatsLoading) return chatsLoading;
    if (Date.now() - lastLoad < (force ? 1500 : 4000)) { renderRecent(); return; }
    lastLoad = Date.now();
    chatsLoading = (async () => {
      try {
        const [pinned, recent] = await Promise.all([api('/pinned'), api('/?page=1&sort_by=updated_at&sort_dir=desc')]);
        chats = { pinned: pinned.sort((a, b) => b.updated_at - a.updated_at), recent };
      } catch (e) { return; }
      if (inTravail()) await loadWorkChats(true);
      renderPins(); renderRecent(); renderHome(); if (doc.classList.contains('ava-drawer-open') && !(document.activeElement && document.activeElement.id === 'dr-q')) renderDrawer();
    })();
    try { await chatsLoading; } finally { chatsLoading = null; }
  }
  // Conversations du mode Travail (rangées dans le dossier Travail, donc absentes de la liste générale d'Open WebUI)
  let workChats = null, workChatsAt = 0;
  async function loadWorkChats(force) {
    if (!workId || (!force && Date.now() - workChatsAt < 4000)) return;
    workChatsAt = Date.now();
    try { const r = await api('/folder/' + workId); workChats = (Array.isArray(r) ? r : (r && r.items) || []).sort((a, b) => b.updated_at - a.updated_at); renderHome(); } catch (e) {}
  }
  function openChat(id) {
    const own = document.querySelector('#sidebar a[href="/c/' + id + '"]');
    if (own) own.click(); else location.href = '/c/' + id;
    const rec = document.getElementById('ava-recent'); if (rec) rec.classList.remove('show');
  }
  async function togglePin(id) {
    try { await api('/' + id + '/pin', { method: 'POST' }); } catch (e) {}
    lastLoad = 0; loadChats(true);
  }
  function renderPins() {
    const box = document.getElementById('ava-pins'); if (!box) return;
    const cur = location.pathname.startsWith('/c/') ? location.pathname.slice(3) : '';
    box.innerHTML = (chats.pinned.length ? '<span class="sep"></span>' : '') + chats.pinned.slice(0, 6).map((c) =>
      `<a class="item pin${c.id === cur ? ' active' : ''}" href="/c/${c.id}" data-chat="${c.id}" aria-label="${esc(c.title)}"><span class="initial">${esc((c.title || '?').trim().charAt(0).toUpperCase())}</span><span class="tip">📌 ${esc(c.title)}</span></a>`).join('');
    box.querySelectorAll('[data-chat]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); openChat(a.dataset.chat); }));
  }
  function renderRecent() {
    const rec = document.getElementById('ava-recent'); if (!rec) return;
    const row = (c, pinned) => `<div class="row" data-chat="${c.id}"><button class="open" data-open="${c.id}"><span class="t">${esc(c.title)}</span><span class="d">${ago(c.updated_at)}</span></button>` +
      `<button class="pinbtn${pinned ? ' on' : ''}" data-pin="${c.id}" aria-label="${pinned ? 'Désépingler' : 'Épingler'}" title="${pinned ? 'Désépingler' : 'Épingler dans le menu'}">${svg('pin')}</button></div>`;
    rec.innerHTML = '<h4>Conversations récentes</h4><p>Classées par activité la plus récente. Épingle celles que tu veux garder dans le menu.</p>' +
      (chats.pinned.length ? '<div class="label">Épinglées</div>' + chats.pinned.map((c) => row(c, true)).join('') : '') +
      '<div class="label">Récentes</div>' + (chats.recent.length ? chats.recent.slice(0, 30).map((c) => row(c, false)).join('') : '<div class="empty">Aucune conversation pour l\'instant.</div>');
    rec.querySelectorAll('[data-open]').forEach((b) => b.addEventListener('click', () => openChat(b.dataset.open)));
    rec.querySelectorAll('[data-pin]').forEach((b) => b.addEventListener('click', (e) => { e.stopPropagation(); togglePin(b.dataset.pin); }));
  }

  function renderPop() {
    const pop = document.getElementById('ava-pop');
    if (pop && !pop.dataset.built) {
      pop.dataset.built = '1';
      pop.innerHTML = '<h4>Paramètres</h4><p>Gardés sur cet appareil.</p>' +
        '<div class="sect">Couleur d\'accent</div>' +
        '<label class="lbl" for="ava-hue">Teinte</label><input type="range" class="hue-slider" id="ava-hue" min="0" max="360" step="1">' +
        '<label class="lbl" for="ava-light">Luminosité</label><input type="range" class="light-slider" id="ava-light" min="-24" max="24" step="1">' +
        '<div class="swatches">' + SWATCHES.map((h) => `<button class="swatch" data-hue="${h}" style="background:${accentFromHue(h).accent}" aria-label="Teinte ${h}"></button>`).join('') + '</div>' +
        '<button class="accent-reset" id="ava-reset">Revenir au citron d\'origine</button>' +
        '<div class="sect">Fond</div><div class="seg" id="ava-bg-seg">' + Object.entries(BG_VARIANTS).map(([k, v]) => `<button data-bg="${k}">${v}</button>`).join('') + '</div>' +
        '<div class="sect">Thème</div><div class="seg" id="ava-theme-seg"><button data-mode="light">Clair</button><button data-mode="dark">Sombre</button><button data-mode="system">Système</button></div>' +
        '<a class="admin-link" href="/admin/settings">Réglages d\'administration →</a>';
      pop.querySelector('.swatches').addEventListener('click', (e) => { const b = e.target.closest('[data-hue]'); if (b) { set('ava-accent-hue', b.dataset.hue); applyAccent(); } });
      pop.querySelector('#ava-hue').addEventListener('input', (e) => { set('ava-accent-hue', e.target.value); applyAccent(); });
      pop.querySelector('#ava-light').addEventListener('input', (e) => { set('ava-accent-light', e.target.value === '0' ? null : e.target.value); applyAccent(); });
      pop.querySelector('#ava-reset').addEventListener('click', () => { set('ava-accent-hue', null); set('ava-accent-light', null); applyAccent(); });
      pop.querySelector('#ava-bg-seg').addEventListener('click', (e) => { const b = e.target.closest('[data-bg]'); if (b) applyBg(b.dataset.bg); });
      pop.querySelector('#ava-theme-seg').addEventListener('click', (e) => { const b = e.target.closest('[data-mode]'); if (b) applyTheme(b.dataset.mode); });
      applyAccent(); applyBg();
    }
    const mode = get('theme') || 'system';
    document.querySelectorAll('#ava-theme-seg [data-mode]').forEach((b) => b.classList.toggle('on', b.dataset.mode === mode));
    const tb = document.querySelector('#ava-theme-btn svg');
    if (tb) tb.outerHTML = svg(isDark() ? 'sun' : 'moon');
  }
  function markActive() {
    const u = new URL(location.href);
    doc.classList.toggle('ava-auth', u.pathname.startsWith('/auth'));
    const p = u.pathname;
    doc.setAttribute('data-ava-screen', p === '/' || p.startsWith('/auth') ? 'home' : p.startsWith('/c/') || p.startsWith('/channels/') ? 'chat' : 'tools');
    const sb = document.getElementById('sidebar'), sbOpen = !isMobile() && !!sb && !sb.querySelector('#sidebar-open-button');
    document.querySelectorAll('#ava-rail a.item[data-i]').forEach((a) => {
      const it = ITEMS[+a.dataset.i]; a.classList.toggle('active', !sbOpen && !!(it.match && it.match(u)));
    });
    document.getElementById('ava-family-btn')?.classList.toggle('active', u.hash === '#famille');
  }

  // Grands aplats pleine page d'Open WebUI → transparents, pour laisser voir le fond (les menus et fenêtres restent opaques)
  function clearBackdrops() {
    const W = innerWidth, H = innerHeight;
    document.querySelectorAll('.bg-white, .bg-base-0, [class*="dark:bg-gray-900"], [class*="dark:bg-gray-950"], [class*="dark:bg-base-1000"], [class*="dark:bg-base-950"], [class*="dark:bg-base-900"]').forEach((el) => {
      if (el.classList.contains('ava-clear') || el.closest('[role="dialog"], .modal, #ava-pop')) return;
      const r = el.getBoundingClientRect();
      if (r.width >= W * 0.5 && r.height >= H * 0.85) el.classList.add('ava-clear');
    });
  }

  // La barre latérale d'Open WebUI est en position fixe (elle ignore le padding du body) : on la décale à droite du rail
  function fixSidebar() {
    const sb = document.getElementById('sidebar'); if (!sb) return;
    const desk = !isMobile() && !doc.classList.contains('ava-auth');
    for (let el = sb; el && el !== document.body; el = el.parentElement) {
      if (el.dataset.avaShift || getComputedStyle(el).position === 'fixed') {
        el.dataset.avaShift = '1';
        if (desk) el.style.setProperty('left', '88px', 'important'); else el.style.removeProperty('left');
      }
    }
  }

  // ---------- ton profil : déplacé du bas de la barre latérale (coupé sur bureau) vers le rail ----------
  // Le bouton d'Open WebUI reste en place (invisible) et garde son menu ; le bouton du rail l'ouvre.
  const owuiUserBtn = () => { const im = [...document.querySelectorAll('#sidebar button img.object-cover.rounded-full')].pop(); return im ? im.closest('button') : null; };
  // Avatar : ta vraie photo si tu en as mis une ; sinon tes initiales sur ta couleur d'accent (pas l'image générique)
  let me = null, meLoading = false, myPerms = null;
  async function loadMe() {
    if (meLoading || me || !get('token') || doc.classList.contains('ava-auth')) return;
    meLoading = true;
    try { const r = await fetch('/api/v1/auths/', { headers: { Authorization: 'Bearer ' + get('token') } }); if (r.ok) me = await r.json(); } catch (e) {}
    try { const r = await fetch('/api/v1/users/permissions', { headers: { Authorization: 'Bearer ' + get('token') } }); if (r.ok) myPerms = await r.json(); } catch (e) {}
    meLoading = false; syncUser(); if (me && me.role !== 'admin') exLoadProfil().then(() => { syncUser(); if (location.hash === '#famille') openFamily(); }).catch(() => {}); if (location.hash === '#famille') openFamily(); if (doc.classList.contains('ava-drawer-open')) renderDrawer();
  }
  const initials = (n) => (String(n || '?').trim().split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('') || '?').toUpperCase();
  function syncUser() {
    const isAdmin = !!(me && me.role === 'admin');
    document.getElementById('ava-family-btn')?.classList.toggle('on', isAdmin || famCoparent());
    document.querySelectorAll('#ava-rail .ava-admin-only').forEach((el) => el.classList.toggle('on', isAdmin));
    document.querySelectorAll('#ava-rail .ava-user-only').forEach((el) => el.classList.toggle('on', !!me && !isAdmin));
    document.querySelectorAll('#ava-rail .ava-kb-only').forEach((el) => el.classList.toggle('on', isAdmin || canKb()));
    const al = document.querySelector('#ava-pop .admin-link'); if (al) al.hidden = !isAdmin;
    const b = owuiUserBtn(), av = document.querySelector('#ava-user-btn .avatar');
    if (b) b.classList.add('ava-user-src');
    if (!av) return;
    if (!me) { loadMe(); return; }
    const url = me.profile_image_url || '';
    const custom = url.startsWith('data:image') || url.startsWith('http');
    const key = custom ? 'img:' + url.length + url.slice(-24) : 'ini:' + initials(me.name);
    if (av.dataset.key === key) return;
    av.dataset.key = key;
    const im = b && b.querySelector('img');
    if (custom && im) { av.classList.remove('ini'); av.innerHTML = `<img src="${im.src}" alt="">`; }
    else { av.classList.add('ini'); av.textContent = initials(me.name); }
    const tip = document.querySelector('#ava-user-btn .tip'); if (tip && me.name) tip.textContent = me.name + ' – mon compte';
  }
  // Ordinateur : « Conversations récentes » ouvre ou ferme la barre latérale d'Open WebUI (conversations, dossiers).
  // Réduite, cette barre (le « sous-menu ») est masquée : classe html.ava-sb-mini.
  function syncSbMini() {
    const sb = document.getElementById('sidebar');
    const mini = !!(sb && sb.querySelector('#sidebar-open-button'));
    if (doc.classList.contains('ava-sb-mini') !== mini) doc.classList.toggle('ava-sb-mini', mini);
    const rb = document.getElementById('ava-recent-btn');
    if (rb) { const open = !!sb && !mini; rb.classList.toggle('active', open); rb.setAttribute('aria-expanded', String(open)); }
  }
  function toggleSidebar() {
    const sb = document.getElementById('sidebar'); if (!sb) return false;
    const b = sb.querySelector('#sidebar-open-button') || sb.querySelector('button[aria-label="Fermer la barre latérale"], button[aria-label="Close Sidebar"]');
    if (!b) return false;
    b.click(); setTimeout(syncSbMini, 60); return true;
  }
  // Recherche : la fenêtre de recherche d'Open WebUI (son bouton reste dans la barre latérale masquée ; Ctrl+K en secours)
  function openSearch() {
    const b = document.querySelector('#sidebar-search-button, #sidebar button[aria-label="Recherche"], #sidebar button[aria-label="Search"]');
    if (b) b.click(); else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', code: 'KeyK', ctrlKey: true, bubbles: true }));
  }
  // « Bien utiliser Ava » : à côté des boutons du haut à droite (conversation temporaire), plus dans le menu
  function placeGuide() {
    // Groupe de boutons du haut à droite d'Open WebUI (conversation temporaire à l'accueil, Statut en conversation)
    const host = [...document.querySelectorAll('div.flex.shrink-0.items-center.gap-2')].find((el) => {
      const r = el.getBoundingClientRect(); return r.width > 0 && r.top < 60 && r.right > innerWidth * 0.6 && !el.closest('#ava-rail, #ava-drawer'); });
    let gb = document.getElementById('ava-guide-btn');
    if (!host) return;
    if (!gb) {
      gb = document.createElement('button'); gb.type = 'button'; gb.id = 'ava-guide-btn'; gb.setAttribute('aria-label', 'Bien utiliser Ava');
      gb.innerHTML = svg('alert') + '<span class="tip">Bien utiliser Ava (sans filtre)</span>';
      gb.addEventListener('click', (e) => { e.stopPropagation(); openGuide(); });
    }
    if (gb.parentElement !== host || host.firstElementChild !== gb) host.insertBefore(gb, host.firstElementChild);
  }
  // Réglages : une section « Ava » (Modèles, Bases de connaissances, État du PC) sous les sections d'Open WebUI
  const SET_LINKS = [
    { href: '/?ava=visite', icon: 'compass', label: 'Visite guidée', who: 'all' },
    { href: '/?ava=parents', icon: 'family', label: 'Ce que mes parents voient', who: 'mineur' },
    { href: '/settings/personalization', icon: 'book', label: 'Mes souvenirs', who: 'mem' },
    { href: '/?ava=importer', icon: 'download', label: 'Importer mes souvenirs', who: 'import' },
    { href: '/workspace/models', icon: 'sparkle', label: 'Modèles', who: 'admin' },
    { href: '/workspace/knowledge', icon: 'book', label: 'Bases de connaissances', who: 'kbAll' },
    { href: '/?ava=maj', icon: 'download', label: 'Mises à jour', who: 'admin' },
  ];
  function settingsLinks() {
    const old = document.getElementById('ava-set-sec');
    const first = location.pathname.startsWith('/settings') && document.querySelector('[role="tablist"][aria-label] > button[role="tab"]');
    if (!first || !me) { if (old && !first) old.remove(); return; }
    const tabs = first.closest('.tabs'), admin = me.role === 'admin';
    const links = SET_LINKS.filter((x) => x.who === 'admin' ? admin : x.who === 'import' ? canImport() : x.who === 'mem' ? canMem() : x.who === 'all' ? true
      : x.who === 'mineur' ? !admin && (exProfil === 'enfant' || exProfil === 'ado') : admin || canKb());
    if (!tabs || !links.length || (old && old.parentElement === tabs && old.dataset.n === String(links.length))) return;
    if (old) old.remove();
    const off = [...tabs.querySelectorAll('button[role="tab"][aria-selected="false"]')][0] || first;
    const head = tabs.querySelector('[role="tablist"] > span');
    const g = document.createElement('div'); g.id = 'ava-set-sec'; g.className = 'contents'; g.dataset.n = String(links.length);
    g.innerHTML = (head ? `<span class="${head.className}">Ava</span>` : '') + links.map((x) =>
      `<a class="${off.className} ava-set-link" href="${x.href}"${x.ext ? ' target="_blank" rel="noopener"' : ''}>${svg(x.icon).replace('class="icon"', `class="icon ${(off.querySelector('svg') && off.querySelector('svg').getAttribute('class')) || ''}"`)}<span>${esc(x.label)}</span></a>`).join('');
    tabs.appendChild(g);
    // Les Réglages retiennent la navigation interne : chargement direct de la page
    g.querySelectorAll('a.ava-set-link:not([target])').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); location.assign(a.getAttribute('href')); }));
  }
  function openSettings() { // navigation interne (SvelteKit intercepte le clic sur le lien), sans recharger la page
    const a = document.createElement('a'); a.href = '/settings/preferences'; a.style.display = 'none'; document.body.appendChild(a); a.click(); a.remove();
  }

  function openUserMenu() {
    const b = owuiUserBtn();
    if (b && !isMobile()) { b.click(); return; }
    const open = document.getElementById('sidebar-open-button') || document.getElementById('sidebar-toggle-button');
    if (open) { bypassToggle = true; try { open.click(); } finally { bypassToggle = false; } setTimeout(() => { const b2 = owuiUserBtn(); if (b2) b2.click(); }, 350); }
    else if (b) b.click();
  }

  // ---------- accueil : « Conversations récentes » à la place d'« Activité » (Activité reste à un clic) ----------
  function homeRecent() {
    const head = document.getElementById('activity-heading'); if (!head) return;
    const wrap = head.closest('.w-full.px-1') && head.closest('.w-full.px-1').parentElement; if (!wrap) return;
    let box = document.getElementById('ava-home');
    if (!box || box.nextElementSibling !== wrap) {
      if (box) box.remove();
      box = document.createElement('div'); box.id = 'ava-home';
      wrap.parentElement.insertBefore(box, wrap);
      box.addEventListener('click', (e) => {
        const tab = e.target.closest('[data-tab]'); if (tab) { set('ava-home-tab', tab.dataset.tab); renderHome(); return; }
        const wm = e.target.closest('[data-wm]'); if (wm) { e.stopPropagation(); workMemAct(wm.dataset.wm, wm.dataset.id); return; }
        const act = e.target.closest('[data-act]'); if (act) { e.stopPropagation(); chatAct(act.dataset.act, act.closest('[data-open]').dataset.open, act); return; }
        const o = e.target.closest('[data-open]'); if (o) openChat(o.dataset.open);
      });
      box.addEventListener('keydown', (e) => { const o = e.target.closest('.hrow'); if (o && e.target === o && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); openChat(o.dataset.open); } });
      ctxMenuOn(box, '.hrow');
    }
    renderHome();
  }
  // ---------- accueil : les idées de départ (2026-12-31) juste sous la zone de texte, au lieu du bas de l'écran ----------
  // Ce sont les suggestions d'Open WebUI (chaque mode a les siennes) : toucher une idée touche la vraie. À l'accueil d'Ava, un
  // enfant a ses propres idées ; elles partent tout de suite, comme les autres.
  const IDEES_ENFANT = [
    ['Inventer une histoire', 'Invente une courte histoire avec moi. Demande-moi d\'abord qui est le héros et où ça se passe.'],
    ['Jouer aux devinettes', 'Jouons aux devinettes ! Pose-m\'en une à la fois, et donne-moi un indice si je ne trouve pas.'],
    ['Comprendre un devoir', 'Aide-moi à comprendre un devoir avec des indices, sans me donner la réponse. Demande-moi d\'abord la consigne.'],
    ['Explique-moi quelque chose', 'J\'aimerais comprendre quelque chose. Demande-moi quel sujet, puis explique-le-moi avec des mots simples.'],
  ];
  // L'administrateur discute avec le modèle de base, sans suggestions pour Open WebUI : mêmes idées que la famille
  // (scripts/owui_famille.py, FAMILLE_SUGGESTIONS), seulement à l'accueil d'Ava et tant que rien n'est écrit.
  const IDEES_ADULTE = [
    ['Explique-moi quelque chose', 'J\'aimerais que tu m\'expliques quelque chose simplement, avec un exemple. Demande-moi d\'abord quel sujet.'],
    ['Un souper avec ce que j\'ai', 'Aide-moi à préparer un souper simple avec ce que j\'ai. Demande-moi d\'abord ce qu\'il y a dans le frigo.'],
    ['Comprendre un devoir', 'Aide-moi à comprendre un devoir avec des indices, sans me donner la réponse. Demande-moi d\'abord la consigne.'],
    ['Une activité en famille', 'Propose-nous trois activités à faire en famille à la maison, sans écran.'],
  ];
  function ideesAdmin() {
    const eh = document.getElementById('ava-home'), z = document.getElementById('chat-input'), m = document.getElementById('model-selector-model-button');
    return me && me.role === 'admin' && eh && z && !z.textContent.trim() && location.pathname === '/' && !inTravail()
      && /^(Ava|ava(:latest)?)$/i.test(((m && m.innerText) || '').trim()) ? eh : null;
  }
  function ideesAccueil() {
    const h = document.getElementById('suggestions-heading'), bloc = h && h.parentElement && h.parentElement.parentElement;
    let box = document.getElementById('ava-idees');
    const vrais = bloc ? [...bloc.querySelectorAll('[role="listitem"] button')] : [];
    const adm = vrais.length ? null : ideesAdmin();
    if (!vrais.length && !adm) { if (box) box.remove(); return; }
    if (me && me.role !== 'admin' && exProfil === null) exLoadProfil();
    const titre = (b) => { const d = b.querySelectorAll(':scope > div > div'); return [(d[0] || b).textContent.trim(), d[1] ? d[1].textContent.trim() : '']; };
    const t = vrais.map(titre), enfant = !!me && me.role !== 'admin' && exProfil === 'enfant' && t.some((x) => /^Un souper|^Une activité en famille/.test(x[0]));
    const eh = document.getElementById('ava-home'), avant = adm || (eh && eh.parentElement === bloc.parentElement ? eh : bloc);
    if (!adm) bloc.classList.add('ava-hide');
    if (!box) {
      box = document.createElement('div'); box.id = 'ava-idees'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Idées pour commencer');
      box.addEventListener('click', (e) => {
        const b = e.target.closest('button'); if (!b) return;
        const l = { enfant: IDEES_ENFANT, adulte: IDEES_ADULTE }[box.dataset.liste]; if (l) { ideeEnvoyer(l[+b.dataset.i][1]); return; }
        const v = [...document.querySelectorAll('[aria-labelledby="suggestions-heading"] button')].find((x) => titre(x)[0] === b.dataset.t); if (v) v.click();
      });
    }
    if (box.nextElementSibling !== avant) avant.before(box);
    const liste = enfant ? 'enfant' : adm ? 'adulte' : '', cle = liste || JSON.stringify(t); if (box.dataset.cle === cle) return;
    box.dataset.cle = cle; box.dataset.liste = liste;
    box.innerHTML = (liste ? (enfant ? IDEES_ENFANT : IDEES_ADULTE).map((x) => [x[0], '']) : t).slice(0, 4).map(([a, b], i) =>
      `<button type="button" data-i="${i}" data-t="${esc(a)}"${b ? ` title="${esc(b)}"` : ''}>${esc(a)}</button>`).join('');
  }
  function ideeEnvoyer(texte) {
    const z = document.getElementById('chat-input'); if (!z) return;
    z.focus(); document.execCommand('insertText', false, texte);
    let n = 0; const go = () => { const b = document.getElementById('send-message-button'); if (b && !b.disabled) b.click(); else if (++n < 20) setTimeout(go, 100); }; // sinon le texte reste là, prêt à envoyer
    setTimeout(go, 60);
  }
  function renderHome() {
    const box = document.getElementById('ava-home'); if (!box) return;
    const wrap = box.nextElementSibling, tr = inTravail();
    let tab = get('ava-home-tab') || 'recent'; if (tab === 'workmem' && !tr) tab = 'recent';
    if (tab === 'workmem' && workMems === null) loadWorkMems();
    if (wrap) wrap.style.display = tab === 'activity' ? '' : 'none';
    const all = (tr ? [...(workChats || [])] : [...chats.pinned, ...chats.recent].sort((a, b) => b.updated_at - a.updated_at)).slice(0, 6);
    const key = tab + '|' + tr + '|' + all.map((c) => c.id + c.updated_at).join(',') + '|' + (tab === 'workmem' ? JSON.stringify([workMems, workMemAsk, workMemErr]) : '');
    if (box.dataset.key === key) return; box.dataset.key = key;
    box.innerHTML = `<div class="tabs"><button data-tab="recent" class="${tab === 'recent' ? 'on' : ''}">${tr ? 'Conversations' : 'Conversations récentes'}</button>` +
      (tr ? `<button data-tab="workmem" class="${tab === 'workmem' ? 'on' : ''}">Souvenirs</button>` : '') +
      `<button data-tab="activity" class="${tab === 'activity' ? 'on' : ''}">Activité</button></div>` + (tab === 'workmem' ? workMemHtml() : '') +
      (tab === 'recent' ? (all.length ? all.map((c) => `<div class="hrow" role="button" tabindex="0" data-open="${c.id}"><span class="t">${esc(c.title)}</span><span class="d">${ago(c.updated_at)}</span>` +
        `<span class="acts">${CHAT_ACTS.map(([a, ic, l]) => `<button type="button" data-act="${a}" aria-label="${l}" title="${l}">${svg(ic)}</button>`).join('')}</span></div>`).join('') : '<div class="empty">Aucune conversation pour l\'instant.</div>') : '');
  }

  // Souvenirs de travail (2026-12-19) : seulement ceux du dossier Travail ; lire, supprimer, importer pour le travail.
  // Les souvenirs de toutes sortes restent dans Paramètres > Mes souvenirs (Open WebUI les montre tous ensemble).
  let workMems = null, workMemAsk = '', workMemErr = '';
  async function loadWorkMems() {
    workMems = workMems || 'load';
    try { if (!workId) await workFolder(false); const all = await fapi('/memories/'); workMems = (all || []).filter((m) => workId && m.folder_id === workId).sort((a, b) => (b.updated_at || 0) - (a.updated_at || 0)); workMemErr = ''; }
    catch (e) { workMems = []; workMemErr = 'Les souvenirs n\'ont pas pu être chargés : ' + e.message; }
    renderHome();
  }
  function workMemHtml() {
    if (workMems === null || workMems === 'load') return '<div class="empty">Chargement…</div>';
    const rows = workMems.map((m) => `<div class="wmrow"><span class="t">${esc(m.content)}</span>` + (workMemAsk === m.id
      ? `<span class="acts confirm"><span class="q">Oublier ce souvenir ?</span><button type="button" data-wm="del-ok" data-id="${m.id}" class="danger">Oublier</button><button type="button" data-wm="cancel">Annuler</button></span>`
      : `<button type="button" class="wmdel" data-wm="del" data-id="${m.id}" aria-label="Oublier ce souvenir" title="Oublier ce souvenir">${svg('trash')}</button>`) + '</div>').join('');
    return (workMemErr ? `<div class="empty">${esc(workMemErr)}</div>` : '') +
      (rows || '<div class="empty">Aucun souvenir de travail pour l\'instant. Ava en garde ici quand tu lui demandes de retenir quelque chose dans le mode Travail.</div>') +
      `<p class="wmfoot"><span>Visibles seulement dans le mode Travail.</span>${canImport() ? `<button type="button" data-wm="import">${svg('download')}Importer des souvenirs de travail</button>` : ''}</p>`;
  }
  async function workMemAct(a, id) {
    if (a === 'import') { openImport('travail'); return; }
    if (a === 'del') { workMemAsk = id; renderHome(); return; }
    if (a === 'cancel') { workMemAsk = ''; renderHome(); return; }
    if (a === 'del-ok') {
      workMemAsk = '';
      try { await fapi('/memories/update', { method: 'POST', body: JSON.stringify({ operations: [{ action: 'remove', id }] }) }); workMems = workMems.filter((m) => m.id !== id); workMemErr = ''; }
      catch (e) { workMemErr = 'Le souvenir n\'a pas pu être oublié : ' + e.message; }
      renderHome();
    }
  }

  // ---------- Gestion rapide d'une conversation : boutons au survol, clic droit ou appui long (cellulaire) ----------
  const CHAT_ACTS = [['open', 'resume', 'Reprendre'], ['archive', 'archive', 'Archiver'], ['delete', 'trash', 'Supprimer']];
  async function chatAct(a, id, el) {
    if (a === 'open') { closeCtx(); openChat(id); return; }
    if (a === 'pin') { closeCtx(); togglePin(id); return; }
    if (a === 'archive') { closeCtx(); try { await api('/' + id + '/archive', { method: 'POST' }); } catch (e) {} lastLoad = 0; workChatsAt = 0; loadChats(true); return; }
    if (a === 'delete') { // confirmation en place : la suppression est définitive
      const host = el.closest('.acts, #ava-ctx'); if (!host) return;
      host.classList.add('confirm');
      host.innerHTML = '<span class="q">Supprimer pour de bon ?</span><button type="button" data-act="delete-ok" class="danger">Supprimer</button><button type="button" data-act="cancel">Annuler</button>';
      return;
    }
    if (a === 'delete-ok') { closeCtx(); try { await api('/' + id, { method: 'DELETE' }); } catch (e) {} lastLoad = 0; workChatsAt = 0; loadChats(true); return; }
    if (a === 'cancel') { closeCtx(); const b = document.getElementById('ava-home'); if (b) { b.dataset.key = ''; renderHome(); } }
  }
  function closeCtx() { document.getElementById('ava-ctx')?.remove(); }
  function openCtx(id, x, y) {
    closeCtx();
    const c = [...chats.pinned, ...chats.recent].find((k) => k.id === id); if (!c) return;
    const pinned = chats.pinned.some((k) => k.id === id);
    const m = document.createElement('div'); m.id = 'ava-ctx'; m.setAttribute('role', 'menu'); m.dataset.open = id;
    m.innerHTML = `<div class="h">${esc(c.title)}</div>` + [['open', 'resume', 'Reprendre'], ['pin', 'pin', pinned ? 'Désépingler' : 'Épingler'], ['archive', 'archive', 'Archiver'], ['delete', 'trash', 'Supprimer']]
      .map(([a, ic, l]) => `<button type="button" role="menuitem" data-act="${a}"${a === 'delete' ? ' class="danger"' : ''}>${svg(ic)}<span>${l}</span></button>`).join('');
    document.body.appendChild(m);
    const r = m.getBoundingClientRect();
    m.style.left = Math.max(8, Math.min(x, innerWidth - r.width - 8)) + 'px';
    m.style.top = Math.max(8, Math.min(y, innerHeight - r.height - 8)) + 'px';
    m.addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (b) { e.stopPropagation(); chatAct(b.dataset.act, id, b); } });
    m.querySelector('button').focus();
  }
  document.addEventListener('click', (e) => { if (!e.target.closest('#ava-ctx')) closeCtx(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeCtx(); });
  addEventListener('scroll', closeCtx, true);
  function ctxMenuOn(root, sel) {
    root.addEventListener('contextmenu', (e) => { const row = e.target.closest(sel); if (!row) return; e.preventDefault(); openCtx(row.dataset.open, e.clientX, e.clientY); });
    let t = null, fired = false; // appui long (cellulaire)
    root.addEventListener('touchstart', (e) => { const row = e.target.closest(sel); if (!row) return; fired = false; const p = e.touches[0];
      t = setTimeout(() => { fired = true; if (navigator.vibrate) navigator.vibrate(15); openCtx(row.dataset.open, p.clientX, p.clientY); }, 500); }, { passive: true });
    const stop = () => clearTimeout(t);
    root.addEventListener('touchmove', stop, { passive: true }); root.addEventListener('touchend', stop); root.addEventListener('touchcancel', stop);
    root.addEventListener('click', (e) => { if (fired) { e.stopPropagation(); e.preventDefault(); fired = false; } }, true);
  }



  // ---------- Visite guidée (première utilisation) : Ava montre ses fonctions une à une, avec des mots adaptés à l'âge ----------
  // Une fois par compte et par appareil (ava-visite-vue:<id>) ; à revoir avec /?ava=visite (Paramètres → Ava, ou Menu → Outils).
  // Les tests posent ava-visite-off pour ne pas être gênés. Aucune donnée n'est envoyée.
  const TOUR_SEEN = () => 'ava-visite-vue:' + (me && me.id);
  let tourState = null, tourForced = null;
  const tourVisible = (el) => { if (!el) return false; const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 4 && r.height > 4 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0.05 && r.bottom > 0 && r.top < innerHeight; };
  const tourFind = (sels) => { for (const s of [].concat(sels || [])) { for (const el of document.querySelectorAll(s)) if (tourVisible(el)) return el; } return null; };
  const MENU_SELS = ['#sidebar-toggle-button', '#ava-mnav'];
  function tourSteps(p, admin) {
    const kid = p === 'enfant', teen = p === 'ado', m = isMobile();
    const prenom = me && me.name ? esc(me.name.split(' ')[0]) : '';
    const viaMenu = (where) => m ? ` Sur cellulaire, tu le trouves en touchant <b>Menu</b>${where ? ', ' + where : ''}.` : '';
    const s = [];
    s.push({ title: kid ? `Salut${prenom ? ' ' + prenom : ''} ! Moi, c'est Ava.` : `Bienvenue dans Ava${prenom ? ', ' + prenom : ''} !`,
      text: kid ? 'Je suis l\'IA de ta maison. Je vais te montrer comment je fonctionne. C\'est facile, promis !'
        : teen ? 'Ava, c\'est ton IA, qui tourne ici, à la maison. Petit tour d\'une minute pour tout voir ?'
        : 'Ava est ton IA privée : tes conversations restent à la maison. Voici l\'essentiel, en une minute.',
      next: kid ? 'On y va !' : 'C\'est parti' });
    s.push({ target: ['#chat-input'], up: 'form, .rounded-3xl', title: kid ? 'Ici, tu écris ta question' : 'Pose ta question ici',
      text: kid ? 'Écris ce que tu veux savoir, puis touche la flèche pour l\'envoyer. Le micro 🎤 permet aussi de parler au lieu d\'écrire.'
        : 'Écris ta question, puis appuie sur Entrée ou sur la flèche. Tu peux aussi dicter avec le micro.' });
    s.push({ target: ['#ava-hello .ava-modes'], title: kid ? 'Choisis comment jaser avec moi' : 'Quatre façons de discuter',
      text: '<ul class="t-list">' +
        `<li><b>Ava</b> : ${kid ? 'pour poser des questions et apprendre.' : 'pour tout : questions, idées, rédaction, résumés.'}</li>` +
        `<li><b>Web</b> : ${kid ? 'pour chercher sur Internet, avec un filtre pour les enfants.' : teen ? 'un moteur de recherche privé ; Ava résume les résultats et t\'aide à juger les sources.' : 'un moteur de recherche privé ; « Ava résume » les résultats avec les sources.'}</li>` +
        `<li><b>Code</b> : ${kid ? 'pour créer des jeux et des histoires. Ava t\'explique ce qu\'elle fait.' : 'pour programmer ; « Ava t\'explique » ce qu\'elle a fait, en mots simples.'}</li>` +
        (canTravail() ? '<li><b>Travail</b> : un espace à part, avec sa propre mémoire.</li>' : '') + '</ul>' });
    s.push({ target: m ? MENU_SELS : ['#ava-rail a.item[href="/?ava=notes"]'], title: 'Tes notes',
      text: (kid ? 'Note tes idées, tes listes et tes devoirs. Pour un devoir, Ava t\'aide à comprendre, mais c\'est toi qui le fais !'
        : teen ? 'Listes, idées, devoirs. Pour un devoir, Ava t\'aide à comprendre sans faire l\'exercice à ta place.'
        : 'Un carnet de notes : listes, idées, mise en page. Ava peut les organiser sans changer un mot de ce que tu as écrit.') + viaMenu('puis <b>Notes</b>') });
    s.push({ target: m ? MENU_SELS : ['#ava-recent-btn'], title: kid ? 'Retrouve tes conversations' : 'Tes conversations',
      text: (kid ? 'Toutes tes discussions avec Ava sont gardées ici. Tu peux en reprendre une quand tu veux.'
        : 'Reprends une conversation, retrouve-la par un mot, archive-la ou supprime-la.') + viaMenu('section <b>Conversations</b>') });
    s.push({ target: m ? MENU_SELS : ['#ava-tools-btn'], title: 'Autodéfense numérique',
      text: (kid ? 'Des fiches pour être prudent sur Internet : les mots de passe, les inconnus, les arnaques.'
        : 'Des fiches claires pour te protéger en ligne : arnaques, mots de passe, vie privée, réseaux sociaux. Avec « Demander à Ava » pour en discuter.') + viaMenu('section <b>Outils</b>') });
    if (kid || teen) s.push({ title: kid ? 'Si quelque chose ne va pas' : 'Ta sécurité d\'abord',
      text: kid ? 'Si quelque chose te fait peur ou te rend mal à l\'aise, parles-en tout de suite à un adulte de confiance. Et en ligne, ne donne jamais ton nom complet, ton adresse, ton école ni de photos de toi.'
        : 'Si ça ne va pas, parles-en à un adulte de confiance, ou appelle Tel-jeunes au 1 800 263-2266. En ligne, garde pour toi ton adresse, tes photos et tes mots de passe.' });
    if (admin) s.push({ target: m ? MENU_SELS : ['#ava-family-btn'], title: 'Ma famille',
      text: 'Tu es l\'administrateur : ajoute les membres de ta famille et choisis leur rôle (Co-parent, Famille, Ado ou Enfant). Ava s\'adapte à l\'âge de chacun.' + viaMenu('section <b>Gestion</b>') });
    s.push({ target: m ? MENU_SELS : ['#ava-report-btn', '#ava-report-rail'], title: kid ? 'Le drapeau : dis-nous tout !' : 'Un problème ? Une idée ?',
      text: kid ? 'Touche le drapeau, écris ce que tu as remarqué, puis touche « Envoyer ». C\'est envoyé à ton parent. Seul ce que tu écris est envoyé, jamais ta conversation.' + viaMenu('puis le drapeau')
        : 'Touche le drapeau, choisis Problème, Suggestion ou Observation, écris quelques mots, puis « Envoyer ». C\'est transmis à la personne qui gère ton Ava, sans ta conversation.' + viaMenu('puis le drapeau') +
          (teen ? '' : '<span class="t-gh"><b>Pour aider l\'équipe d\'Ava :</b> après l\'envoi, touche « Publier aussi sur GitHub ». Le message est déjà écrit ; il faut un compte GitHub (gratuit). C\'est public : relis-le et retire tout ce qui est personnel avant de le publier.</span>') });
    s.push({ title: kid ? 'Bravo, tu sais tout !' : 'C\'est tout !',
      text: (kid ? 'Maintenant, pose-moi ta première question. Je peux prendre une trentaine de secondes à me réveiller : c\'est normal ! ' : 'À toi de jouer : pose ta première question. Ava tourne à la maison : elle peut prendre une trentaine de secondes à se réveiller, puis elle va plus vite. ') +
        `Pour revoir cette visite : ${m ? '<b>Menu</b>, section <b>Outils</b>' : '<b>Paramètres</b>, section <b>Ava</b>'}, puis « Visite guidée ».`, next: 'Terminer' });
    return s;
  }
  function tourPlace() {
    if (!tourState) return;
    const { root, steps, i } = tourState, st = steps[i], spot = root.querySelector('.t-spot'), card = root.querySelector('.t-card');
    let el = st.target ? tourFind(st.target) : null;
    if (el && st.up) el = el.closest(st.up) || el; // toute la boîte (ex. la zone de texte avec ses boutons), pas seulement le champ
    root.classList.toggle('free', !el);
    if (!el) { spot.style.cssText = ''; card.style.cssText = ''; return; }
    const r = el.getBoundingClientRect(), pad = 8;
    spot.style.cssText = `left:${r.left - pad}px;top:${r.top - pad}px;width:${r.width + pad * 2}px;height:${r.height + pad * 2}px`;
    const cw = card.offsetWidth, ch = card.offsetHeight, gap = 16, W = innerWidth, H = innerHeight;
    let x, y;
    if (isMobile()) { x = (W - cw) / 2; y = r.top + r.height / 2 < H / 2 ? Math.min(H - ch - 12, r.bottom + pad + gap) : Math.max(12, r.top - pad - gap - ch); }
    else if (r.right + pad + gap + cw < W - 12) { x = r.right + pad + gap; y = Math.min(Math.max(12, r.top + r.height / 2 - ch / 2), H - ch - 12); }
    else if (r.bottom + pad + gap + ch < H - 12) { x = Math.min(Math.max(12, r.left + r.width / 2 - cw / 2), W - cw - 12); y = r.bottom + pad + gap; }
    else { x = Math.min(Math.max(12, r.left + r.width / 2 - cw / 2), W - cw - 12); y = Math.max(12, r.top - pad - gap - ch); }
    card.style.cssText = `left:${Math.round(x)}px;top:${Math.round(y)}px`;
  }
  function tourShow(i) {
    const { root, steps } = tourState; tourState.i = i; const st = steps[i], last = i === steps.length - 1;
    root.querySelector('.t-card').innerHTML =
      `<span class="t-kick">Visite guidée · ${i + 1} sur ${steps.length}</span><h3 id="ava-tour-t">${st.title}</h3><div class="t-text">${st.text}</div>` +
      `<div class="t-dots" aria-hidden="true">${steps.map((_, k) => `<i class="${k === i ? 'on' : k < i ? 'done' : ''}"></i>`).join('')}</div>` +
      `<div class="t-btns">${last ? '' : `<button type="button" class="t-skip" data-t="skip">${isMobile() ? 'Passer' : 'Passer la visite'}</button>`}<span></span>` +
      `${i ? '<button type="button" class="t-prev" data-t="prev">Précédent</button>' : ''}<button type="button" class="t-next" data-t="next">${st.next || (last ? 'Terminer' : 'Suivant')}</button></div>`;
    tourPlace(); root.querySelector('.t-next').focus({ preventScroll: true });
  }
  function tourEnd() {
    if (!tourState) return; set(TOUR_SEEN(), new Date().toISOString());
    clearInterval(tourState.timer); removeEventListener('resize', tourPlace); removeEventListener('keydown', tourKey, true);
    tourState.root.remove(); tourState = null; document.querySelector('#chat-input')?.focus?.();
  }
  function tourKey(e) {
    if (!tourState) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); tourEnd(); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); tourState.i < tourState.steps.length - 1 ? tourShow(tourState.i + 1) : tourEnd(); }
    else if (e.key === 'ArrowLeft' && tourState.i) { e.preventDefault(); tourShow(tourState.i - 1); }
  }
  async function startTour(force) {
    if (tourState || !me || !me.id || doc.classList.contains('ava-auth')) return;
    if (!force && (get(TOUR_SEEN()) || get('ava-visite-off') || location.pathname !== '/' || /[?&]ava=/.test(location.search) || document.getElementById('ava-welcome'))) return;
    tourState = { starting: true };
    await exLoadProfil();
    if (doc.classList.contains('ava-drawer-open')) closeDrawer?.();
    const root = document.createElement('div'); root.id = 'ava-tour'; root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-labelledby', 'ava-tour-t');
    root.innerHTML = '<div class="t-shade"></div><div class="t-spot" aria-hidden="true"></div><div class="t-card" aria-live="polite"></div>';
    document.body.appendChild(root);
    tourState = { root, steps: tourSteps(exProfil || 'ado', me.role === 'admin'), i: 0, timer: setInterval(tourPlace, 400) };
    root.addEventListener('click', (e) => { const b = e.target.closest('[data-t]'); if (!b) return; const a = b.dataset.t;
      if (a === 'skip') tourEnd(); else if (a === 'prev') tourShow(tourState.i - 1); else if (tourState.i < tourState.steps.length - 1) tourShow(tourState.i + 1); else tourEnd(); });
    addEventListener('resize', tourPlace); addEventListener('keydown', tourKey, true); // fenêtre, phase de capture : avant Open WebUI
    tourShow(0);
  }
  function tourCheck() {
    if (/[?&]ava=parents\b/.test(location.search)) { if (!me) return; history.replaceState(history.state, '', '/'); setTimeout(openParents, 300); return; }
    if (/[?&]ava=visite\b/.test(location.search)) { history.replaceState(history.state, '', '/');
      if (!tourForced) tourForced = setTimeout(() => { tourForced = null; startTour(true); }, 1200); return; }
    if (!tourState && me && location.pathname === '/' && document.querySelector('#ava-hello .ava-modes')) setTimeout(() => startTour(false), 900);
  }

  // ---------- Description secrète (œuf de Pâques) : taper « ava » hors d'un champ, triple-clic dans le vide du rail, ou #ava ----------
  const AVA_DEF = `<div class="card"><p class="mot">ava</p><p class="nat">adverbe / déterminant · adaptation inspirée du scots</p>
      <p class="def"><b>1.</b> Pour tous ; pour tout le monde.</p>
      <p>S'utilise pour exprimer l'inclusivité, l'accès universel ou ce qui est conçu au bénéfice de chacun, sans exception.</p>
      <ul><li><b>Origine :</b> adapté du scots traditionnel <i>ava</i> (« de tous » / « du tout », issu de <i>av</i> « de » + <i>a'</i> « tous/tout »), réinterprété pour évoquer l'inclusion universelle (« pour tous »).</li>
        <li><b>Exemple :</b> « Un espace pensé <i>ava</i> — ouvert, accueillant et accessible à chacun. »</li></ul>
      <div class="btns"><button type="button" class="ok">Fermer</button></div></div>`;
  function openAvaDef() {
    if (document.getElementById('ava-def')) return;
    const d = document.createElement('div'); d.id = 'ava-def'; d.setAttribute('role', 'dialog'); d.setAttribute('aria-label', 'Définition du mot ava');
    d.innerHTML = AVA_DEF; document.body.appendChild(d);
    const close = () => { d.remove(); if (location.hash === '#ava') history.replaceState(history.state, '', location.pathname + location.search); };
    d.querySelector('.ok').addEventListener('click', close);
    d.addEventListener('click', (e) => { if (e.target === d) close(); });
    d.querySelector('.ok').focus();
  }
  let avaKeys = '';
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { document.getElementById('ava-def')?.remove(); return; }
    const el = e.target; if (e.ctrlKey || e.metaKey || e.altKey || (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)))) return;
    avaKeys = (avaKeys + (e.key || '').toLowerCase()).slice(-3); if (avaKeys === 'ava') { avaKeys = ''; openAvaDef(); }
  });
  document.addEventListener('click', (e) => { if (e.detail === 3 && e.target.closest && e.target.closest('#ava-rail .spacer')) openAvaDef(); });

  // ---------- Boîte à outils « Autodéfense numérique » (visible pour toute la famille ; inclus dans le kit) ----------
  // Fiches : /static/kit/autodefense.json (construit par scripts/build_autodefense_json.py). « Demander à Ava » ouvre une
  // conversation avec le préréglage ava-autodefense (base « Autodéfense numérique »).
  const TOOLS_MODEL = 'ava-autodefense';
  let toolsData = null;
  const PUBLICS = { tous: 'Tout le monde', parents: 'Parents', 'ados-adultes': 'Ados et adultes' };
  // Ava clonée (kit) : pas de préréglage ava-autodefense → la question part vers l'Ava par défaut
  const askUrl = (q) => (modelMap && !modelMap[TOOLS_MODEL] ? '/?' : `/?models=${encodeURIComponent(TOOLS_MODEL)}&`) + `q=${encodeURIComponent(q)}`;
  function mdToHtml(md) {
    const e = (t) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
    const inl = (t) => e(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
    const out = []; let list = null; let para = [];
    const flushP = () => { if (para.length) { out.push(`<p>${inl(para.join(' '))}</p>`); para = []; } };
    const flushL = () => { if (list) { out.push(`<${list.t}>${list.items.map((x) => `<li>${inl(x)}</li>`).join('')}</${list.t}>`); list = null; } };
    for (const raw of md.split('\n')) {
      const l = raw.replace(/\s+$/, '');
      let m;
      if (/^# /.test(l)) { flushP(); flushL(); continue; }
      if (/^\|.*\|$/.test(l.trim())) { flushP(); flushL(); const cells = l.trim().slice(1, -1).split('|').map((c) => c.trim());
        if (cells.every((c) => /^:?-{3,}:?$/.test(c))) continue;
        if (!out.length || !out[out.length - 1].startsWith('<table')) out.push(`<table><tr>${cells.map((c) => `<th>${inl(c)}</th>`).join('')}</tr></table>`);
        else out[out.length - 1] = out[out.length - 1].replace('</table>', `<tr>${cells.map((c) => `<td>${inl(c)}</td>`).join('')}</tr></table>`);
        continue; }
      if ((m = l.match(/^## (.+)/))) { flushP(); flushL(); out.push(`<h3>${inl(m[1])}</h3>`); continue; }
      if ((m = l.match(/^\s*[-*] (.+)/)) || (m = l.match(/^\s*\d+\. (.+)/))) {
        const t = /^\s*\d+\./.test(l) ? 'ol' : 'ul'; flushP();
        if (/^\s{2,}/.test(l) && list) { list.items.push(m[1]); continue; }
        if (!list || list.t !== t) { flushL(); list = { t, items: [] }; }
        list.items.push(m[1]); continue;
      }
      if (!l.trim()) { flushP(); flushL(); continue; }
      if (list && /^\s{2,}\S/.test(raw)) { list.items[list.items.length - 1] += ' ' + l.trim(); continue; }
      flushL(); para.push(l.trim());
    }
    flushP(); flushL(); return out.join('');
  }
  // Un enfant voit les fiches pour tout le monde ; un ado commence par les siennes, et les autres restent à un clic (2026-12-31)
  const tbProfil = () => (me && me.role === 'admin' ? 'adulte' : exProfil || 'adulte');
  const tbPour = (x, p) => x.public === 'tous' || (p === 'ado' && x.public === 'ados-adultes');
  function toolsHome(f) {
    const p = tbProfil(), kid = p === 'enfant';
    const fs = toolsData.fiches.filter((x) => (kid || f === 'pour-toi' ? tbPour(x, p) : f === 'tous-les' || x.public === f));
    return `<div class="tb-wrap"><button type="button" class="x" aria-label="Fermer">✕</button>
      <header class="tb-hero"><span class="kicker">Boîte à outils</span><h1>Autodéfense numérique</h1>
        <p>${kid ? 'Des fiches claires pour bien chercher, reconnaître les pièges et te protéger en ligne. Tu peux les lire avec un parent.'
    : `Des fiches claires et des réflexes concrets pour toute la famille : bien chercher, démêler le vrai du faux, déjouer
        les arnaques, protéger la maison et accompagner les jeunes. On accompagne plutôt que d'interdire.`}</p>
        <form class="tb-ask"><input type="text" name="q" placeholder="Pose ta question à Ava (ex. : ce courriel est-il une arnaque ?)" aria-label="Question pour Ava"><button type="submit">Demander à Ava</button></form>
      </header>
      ${kid ? '' : `<div class="tb-chips">${[...(p === 'ado' ? [['pour-toi', 'Pour toi']] : []), ['tous-les', 'Toutes les fiches'], ['tous', 'Tout le monde'], ['parents', 'Parents'], ['ados-adultes', 'Ados et adultes']]
        .map(([k, v]) => `<button type="button" data-f="${k}" class="${k === f ? 'on' : ''}">${v}</button>`).join('')}</div>`}
      <div class="tb-grid">${fs.map((x) => `<button type="button" class="tb-card" data-id="${x.id}"><span class="n">${x.id}</span>
        <b>${esc(x.titre)}</b><small>${esc(PUBLICS[x.public] || '')}</small></button>`).join('')}</div>
      <p class="tb-note">Fiches originales du projet Ava, appuyées sur des organismes du Québec et du Canada. Les lois et procédures évoluent :
      vérifie sur le site officiel avant une démarche importante. Ava peut se tromper ; elle ne remplace pas un professionnel.</p></div>`;
  }
  function toolsFiche(x) {
    return `<div class="tb-wrap"><button type="button" class="x" aria-label="Fermer">✕</button>
      <button type="button" class="tb-back">← Toutes les fiches</button>
      <article class="tb-fiche"><span class="kicker">Fiche ${x.id}</span><h1>${esc(x.titre)}</h1>${mdToHtml(x.md.replace(/^Pour : .*$/m, (m) => `**${m}**`))}</article>
      <aside class="tb-asks"><b>Demander à Ava</b>${x.questions.map((q) => `<a href="${askUrl(q)}">${esc(q)}</a>`).join('')}</aside></div>`;
  }
  function renderTools(el, view) {
    const m = /^#outils\/(\d\d)$/.exec(location.hash); const fiche = m && toolsData.fiches.find((x) => x.id === m[1]);
    el.innerHTML = fiche && (tbProfil() !== 'enfant' || tbPour(fiche, 'enfant')) ? toolsFiche(fiche) : toolsHome(view || (tbProfil() === 'ado' ? 'pour-toi' : 'tous-les'));
    el.scrollTop = 0;
    el.querySelector('.x').addEventListener('click', closeTools);
    el.querySelector('.tb-back')?.addEventListener('click', () => { history.replaceState(history.state, '', '#outils'); renderTools(el); });
    el.querySelectorAll('.tb-card').forEach((b) => b.addEventListener('click', () => { history.replaceState(history.state, '', '#outils/' + b.dataset.id); renderTools(el); }));
    el.querySelectorAll('.tb-chips [data-f]').forEach((b) => b.addEventListener('click', () => renderTools(el, b.dataset.f)));
    el.querySelector('.tb-ask')?.addEventListener('submit', (e) => { e.preventDefault(); const q = e.target.q.value.trim(); if (q) location.href = askUrl(q); });
  }
  async function openTools() {
    let el = document.getElementById('ava-tools');
    if (!el) {
      el = document.createElement('div'); el.id = 'ava-tools'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Boîte à outils : autodéfense numérique');
      document.body.appendChild(el);
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeTools(); });
    }
    if (!location.hash.startsWith('#outils')) history.replaceState(history.state, '', location.pathname + location.search + '#outils');
    document.getElementById('ava-tools-btn')?.classList.add('active');
    el.classList.add('show');
    if (!toolsData) {
      el.innerHTML = '<div class="tb-wrap"><p>Chargement des fiches…</p></div>';
      try { toolsData = await (await fetch('/static/kit/autodefense.json', { cache: 'no-cache' })).json(); }
      catch { el.innerHTML = '<div class="tb-wrap"><button type="button" class="x" aria-label="Fermer">✕</button><p>Les fiches sont introuvables.</p></div>'; el.querySelector('.x').addEventListener('click', closeTools); return; }
    }
    if (!modelMap) await loadModels();
    if (me ? me.role !== 'admin' : true) await exLoadProfil();
    renderTools(el);
  }
  function closeTools() {
    const el = document.getElementById('ava-tools'); if (!el || !el.classList.contains('show')) return;
    el.classList.remove('show'); document.getElementById('ava-tools-btn')?.classList.remove('active');
    if (location.hash.startsWith('#outils')) history.replaceState(history.state, '', location.pathname + location.search);
  }

  // ---------- Espace de travail : une phrase qui explique la section active ----------
  const WS_HINTS = {
    models: ['Modèles', 'les versions d\'Ava préréglées (consigne, modèle d\'IA, bases de connaissances).'],
    knowledge: ['Connaissances', 'les documents qu\'Ava consulte pour répondre (tes projets, les documentations).'],
    prompts: ['Prompts', 'des messages types à réutiliser ; tape « / » dans une conversation pour les appeler.'],
    skills: ['Compétences', 'des instructions spécialisées qu\'Ava peut charger au besoin.'],
    tools: ['Outils', 'des fonctions qu\'Ava peut exécuter pendant une conversation (ex. calcul, recherche).'],
  };
  function workspaceHint() {
    const nav = document.querySelector('#workspace-layout nav');
    let hint = document.getElementById('ava-ws-hint');
    if (!nav) { if (hint) hint.remove(); return; }
    const a = nav.querySelector('a[href^="/workspace/"][aria-current="page"]');
    const key = a ? a.getAttribute('href').split('/')[2] : '';
    const h = WS_HINTS[key];
    if (!h) { if (hint) hint.remove(); return; }
    if (!hint || hint.previousElementSibling !== nav) { if (hint) hint.remove(); hint = document.createElement('p'); hint.id = 'ava-ws-hint'; nav.after(hint); }
    const famille = key === 'knowledge' && me && me.role !== 'admin';
    if (hint.dataset.k !== key + !!famille) { hint.dataset.k = key + !!famille; hint.innerHTML = famille ? '<b>Mes documents</b> : ceux qu\'Ava consulte pour te répondre. <span class="kb-part"></span>' : `<b>${h[0]}</b> : ${h[1]}`; }
    if (famille) mesDocuments(hint);
  }
  // « Mes documents » d'un membre de la famille (2026-12-31) : les bases partagées en lecture seule (documentations techniques…) sont
  // repliées, un bouton les montre. Affichage seulement : les accès ne changent pas.
  let kbPartagees = false;
  function mesDocuments(hint) {
    const liens = [...document.querySelectorAll('#workspace-layout a[href^="/workspace/knowledge/"]')].filter((a) => /knowledge\/[0-9a-f-]{36}$/.test(a.getAttribute('href')));
    let part = 0, siennes = 0;
    liens.forEach((a) => {
      let r = a; while (r.parentElement && r.parentElement.id !== 'workspace-layout' && r.parentElement.querySelectorAll('a[href^="/workspace/knowledge/"]').length === 1) r = r.parentElement;
      const lecture = [...r.querySelectorAll('div')].some((d) => !d.children.length && /^(Lecture seule|Read only)$/i.test(d.textContent.trim()));
      if (lecture) part++; else siennes++;
      r.classList.toggle('ava-hide', lecture && !kbPartagees);
    });
    const z = hint.querySelector('.kb-part'), cle = [part, siennes, kbPartagees].join(); if (!z || z.dataset.c === cle) return; z.dataset.c = cle;
    z.innerHTML = (liens.length && !siennes ? 'Tu n\'en as pas encore à toi : le « + » à droite en crée. ' : '') + (part ? `<button type="button" aria-expanded="${kbPartagees}">${kbPartagees ? 'Cacher' : 'Voir'} les documents partagés (${part})</button>` : '');
    const b = z.querySelector('button'); if (b) b.onclick = () => { kbPartagees = !kbPartagees; mesDocuments(hint); };
  }


  // Nom affiché : « Ava » partout (Open WebUI ajoute « (Open WebUI) » au nom de l'instance ; retiré à l'affichage seulement)
  const OWUI_SUFFIX = / ?\(Open WebUI\)/g;
  function stripOwuiName() {
    if (document.title.includes('(Open WebUI)')) document.title = document.title.replace(OWUI_SUFFIX, '');
    const r = document.evaluate("//body//text()[contains(., '(Open WebUI)')]", document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
    for (let i = 0; i < r.snapshotLength; i++) { const n = r.snapshotItem(i); n.nodeValue = n.nodeValue.replace(OWUI_SUFFIX, ''); }
    document.querySelectorAll('[placeholder*="(Open WebUI)"], [aria-label*="(Open WebUI)"], [title*="(Open WebUI)"]').forEach((el) => {
      ['placeholder', 'aria-label', 'title'].forEach((a) => { const v = el.getAttribute(a); if (v && v.includes('(Open WebUI)')) el.setAttribute(a, v.replace(OWUI_SUFFIX, '')); });
    });
  }
  // Cellulaire : la pastille « Menu » s'efface quand le menu de gauche d'Open WebUI est ouvert (elle chevauchait son en-tête)
  function syncSidebarState() {
    const sb = document.getElementById('sidebar');
    let open = false;
    if (sb && isMobile()) { const r = sb.getBoundingClientRect(); open = r.width > 120 && r.right > 120 && getComputedStyle(sb).visibility !== 'hidden'; }
    if (doc.classList.contains('ava-sidebar-open') !== open) doc.classList.toggle('ava-sidebar-open', open);
  }
  setInterval(() => { if (!document.hidden && isMobile()) syncSidebarState(); }, 400);


  // =====================  Cellulaire : un seul menu (tiroir)  =====================
  // Remplace, sur cellulaire, le menu de gauche d'Open WebUI ET l'ancien panneau d'Ava. Le bouton de menu d'Open WebUI
  // (#sidebar-toggle-button, en haut à gauche) ouvre ce tiroir ; il devient une pastille « Menu ».
  const DR_MODES = [
    { href: '/', icon: 'chat', label: 'Ava', note: 'par défaut', match: (u) => u.pathname === '/' && !u.searchParams.get('model') && !u.searchParams.get('ava') },
    { href: '/?ava=recherche', icon: 'globe', label: 'Web', match: (u) => isSearchUrl(u) },
    { href: '/?model=ava-famille-code', icon: 'code', label: 'Code', who: CODE_FAMILLE_SEULE ? 'user' : undefined },
    { href: '/?ava=travail', icon: 'briefcase', label: 'Travail', who: 'travail', match: isTravailUrl },
  ];
  const DR_TOOLS = [
    { act: 'tools', icon: 'shield', label: 'Autodéfense numérique' },
    { href: '/?ava=notes', icon: 'note', label: 'Notes', match: (u) => isNotesUrl(u) },
    { href: '/?ava=visite', icon: 'compass', label: 'Visite guidée' },
    { act: 'parents', icon: 'family', label: 'Ce que mes parents voient', who: 'mineur' },
    { act: 'family', icon: 'family', label: 'Ma famille', who: 'coparent' },
    { act: 'profils', icon: 'family', label: 'Changer de profil', who: 'partage' },
    { href: '/workspace/knowledge', icon: 'book', label: 'Mes documents', who: 'kb' },
  ];
  const DR_ADMIN = [
    { act: 'family', icon: 'family', label: 'Ma famille' },
    { href: '/?ava=maj', icon: 'download', label: 'Mises à jour' },
    { href: '/admin/settings', icon: 'gear', label: 'Réglages d\'administration' },
  ];
  const DR_ACTS = { tools: () => openTools(), family: () => openFamily(), parents: () => openParents(), profils: () => partageVerrouiller() };
  let drOpener = null, drAll = false, drQuery = '', drFound = null, drTimer = null, bypassToggle = false, drFolders = null, drNewFolder = false, drFolderErr = '', drCompte = false, drSortie = '';
  const canMem = () => !!(me && (me.role === 'admin' || !myPerms || !myPerms.features || myPerms.features.memories !== false));
  const canFolders = () => !!(me && (me.role === 'admin' || (myPerms && myPerms.features && myPerms.features.folders)));
  async function loadFolders() {
    if (!canFolders()) return;
    try { const r = await fetch('/api/v1/folders/', { headers: { Authorization: 'Bearer ' + (get('token') || '') } }); if (r.ok) { drFolders = (await r.json()).filter((f) => !f.parent_id).sort((a, b) => a.name.localeCompare(b.name)); renderDrawer(); } } catch (e) {}
  }
  const isMobile = () => innerWidth < 768 || (innerHeight <= 500 && matchMedia('(pointer: coarse)').matches);
  const canKb = () => !!(myPerms && myPerms.workspace && myPerms.workspace.knowledge);
  const visibleFor = (x) => !x.who || (me && (x.who === 'travail' ? canTravail() : x.who === 'import' ? canImport() : x.who === 'kb' ? me.role !== 'admin' && canKb() : x.who === 'admin' ? me.role === 'admin' : x.who === 'mineur' ? me.role !== 'admin' && (exProfil === 'enfant' || exProfil === 'ado') : x.who === 'coparent' ? famCoparent() : x.who === 'partage' ? !!PARTAGE() : me.role !== 'admin'));

  function buildDrawer() {
    if (document.getElementById('ava-drawer') || !document.body) return;
    const scrim = document.createElement('div'); scrim.id = 'ava-drawer-scrim'; scrim.setAttribute('aria-hidden', 'true');
    const dr = document.createElement('nav'); dr.id = 'ava-drawer'; dr.setAttribute('aria-label', 'Menu d\'Ava'); dr.setAttribute('aria-hidden', 'true');
    document.body.append(scrim, dr);
    scrim.addEventListener('click', closeDrawer);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeDrawer(); });
    // Le bouton de menu d'Open WebUI ouvre le tiroir d'Ava (capture : avant Open WebUI)
    addEventListener('click', (e) => {
      if (bypassToggle || !isMobile() || doc.classList.contains('ava-sidebar-open')) return;
      const b = e.target.closest && e.target.closest('#sidebar-toggle-button');
      if (!b || b.closest('#sidebar')) return;
      e.preventDefault(); e.stopImmediatePropagation(); muteTooltip(b); openDrawer();
    }, true);
    // Au toucher, l'infobulle « Ouvrir la barre latérale » d'Open WebUI s'affiche comme un survol et reste collée : on la coupe
    ['touchstart', 'pointerdown'].forEach((ev) => addEventListener(ev, (e) => {
      if (!isMobile()) return; const b = e.target.closest && e.target.closest('#sidebar-toggle-button'); if (b && !b.closest('#sidebar')) muteTooltip(b);
    }, { capture: true, passive: true }));
  }
  function muteTooltip(b) {
    for (let el = b, n = 0; el && n < 4; el = el.parentElement, n++) if (el._tippy) { el._tippy.hide(); el._tippy.disable(); }
    b.blur && b.blur();
  }
  function openDrawer() {
    const dr = document.getElementById('ava-drawer'); if (!dr) return;
    drNewFolder = false; drFolderErr = ''; drCompte = false; drSortie = '';
    drOpener = document.activeElement;
    renderDrawer(); doc.classList.add('ava-drawer-open'); dr.setAttribute('aria-hidden', 'false');
    dr.setAttribute('tabindex', '-1'); setTimeout(() => { try { dr.focus({ preventScroll: true }); } catch (e) {} }, 60); // lecteurs d'écran : le focus entre dans le tiroir
    loadChats(); loadFolders();
  }
  function closeDrawer() {
    if (!doc.classList.contains('ava-drawer-open')) return;
    doc.classList.remove('ava-drawer-open'); document.getElementById('ava-drawer')?.setAttribute('aria-hidden', 'true');
    if (drOpener && drOpener.isConnected && drOpener.focus) { try { drOpener.focus({ preventScroll: true }); } catch (e) {} } drOpener = null;
  }
  const drRow = (x, cur) => {
    const inner = `${svg(x.icon)}<span class="dr-l">${esc(x.label)}</span>${x.note ? `<small>${esc(x.note)}</small>` : ''}`;
    if (x.act) return `<button type="button" class="dr-row" data-act="${x.act}">${inner}</button>`;
    const on = x.match ? x.match(cur) : (cur.pathname + cur.search === x.href || (x.href.startsWith('/workspace') && cur.pathname.startsWith(x.href)));
    return `<a class="dr-row${on ? ' on' : ''}" href="${x.href}"${x.ext ? ' target="_blank" rel="noopener"' : ''}>${inner}</a>`;
  };
  const roleLabel = () => (!me ? '' : me.role === 'admin' ? 'Parent · administrateur' : 'Membre de la famille');
  function drChats() {
    const cur = location.pathname.startsWith('/c/') ? location.pathname.slice(3) : '';
    const row = (c, pinned) => `<a class="dr-row dr-chat${c.id === cur ? ' on' : ''}" href="/c/${c.id}" data-chat="${c.id}">${svg(pinned ? 'pin' : 'history')}` +
      `<span class="dr-l">${esc(c.title)}</span>${c.updated_at ? `<small>${ago(c.updated_at)}</small>` : ''}</a>`;
    if (drQuery) {
      if (!drFound) return '<p class="dr-empty">Recherche…</p>';
      return drFound.length ? drFound.slice(0, 30).map((c) => row(c, false)).join('') : '<p class="dr-empty">Aucune conversation trouvée.</p>';
    }
    const pins = chats.pinned.slice(0, drAll ? 20 : 3), ids = new Set(pins.map((c) => c.id));
    const rec = chats.recent.filter((c) => !ids.has(c.id)).slice(0, drAll ? 30 : 5);
    if (!pins.length && !rec.length) return '<p class="dr-empty">Aucune conversation pour l\'instant.</p>';
    return pins.map((c) => row(c, true)).join('') + rec.map((c) => row(c, false)).join('');
  }
  function renderDrawer() {
    const dr = document.getElementById('ava-drawer'); if (!dr) return;
    const cur = new URL(location.href), admin = !!(me && me.role === 'admin');
    const modes = DR_MODES.filter(visibleFor), tools = DR_TOOLS.filter(visibleFor), adm = admin ? DR_ADMIN.filter(visibleFor) : [];
    const keepFocus = document.activeElement && document.activeElement.id === 'dr-q';
    dr.innerHTML =
      `<div class="dr-head"><span class="dr-logo">${avaIcon()}</span><b>Ava</b><button type="button" class="dr-x" aria-label="Fermer le menu">${svg('close')}</button></div>` +
      `<label class="dr-search">${svg('search')}<input id="dr-q" type="search" placeholder="Rechercher dans mes conversations" value="${drQuery ? esc(drQuery) : ''}" autocomplete="off"></label>` +
      `<a class="dr-new" href="/">${svg('plus')}Nouvelle conversation</a>` +
      (modes.length > 1 ? `<div class="dr-sec">Façons de discuter</div>${modes.map((x) => drRow(x, cur)).join('')}` : '') +
      `<div class="dr-sec">${drQuery ? 'Résultats' : 'Conversations'}${drQuery ? '' : `<button type="button" class="dr-more">${drAll ? 'Moins' : 'Tout voir'}</button>`}</div><div class="dr-chats">${drChats()}</div>` +
      (canFolders() ? `<div class="dr-sec">Projets</div>${(drFolders || []).filter((f) => f.id !== workId).slice(0, drAll ? 30 : 6).map((f) => `<a class="dr-row${cur.pathname === '/folders/' + f.id ? ' on' : ''}" href="/folders/${f.id}">${svg('folder')}<span class="dr-l">${esc(f.name)}</span></a>`).join('')}` +
        (drNewFolder ? `<form class="dr-newp"><input name="n" maxlength="80" placeholder="Nom du projet" aria-label="Nom du nouveau projet" autocomplete="off"><button type="submit">Créer</button></form>${drFolderErr ? `<p class="dr-empty">${esc(drFolderErr)}</p>` : ''}`
          : `<button type="button" class="dr-row dr-addp">${svg('plus')}<span class="dr-l">Nouveau projet</span></button>`) : '') +
      `<div class="dr-sec">Outils</div>${tools.map((x) => drRow(x, cur)).join('')}` +
      (adm.length ? `<div class="dr-sec">Gestion <span class="dr-tag">Parent</span></div>${adm.map((x) => drRow(x, cur)).join('')}` : '') +
      `<div class="dr-ver">${AVA_VERSION_TXT()}</div>` +
      `<div class="dr-me"><button type="button" class="dr-who" data-act="account" aria-expanded="${drCompte}"><span class="dr-av">${esc(initials(me && me.name))}</span>` +
        `<span class="dr-id"><b>${esc((me && me.name) || 'Mon compte')}</b><small>${esc(roleLabel()) || 'Mon compte'}</small></span></button>` +
        `<span class="dr-acts"><button type="button" data-act="theme" aria-label="Thème clair ou sombre">${svg(isDark() ? 'sun' : 'moon')}</button>` +
        `<button type="button" data-act="report" aria-label="Signaler ou suggérer">${svg('flag')}</button>` +
        `<button type="button" data-act="settings" aria-label="Paramètres">${svg('gear')}</button></span></div>` +
      // Mon compte (2026-12-30) : les choix s'ouvrent ici même ; avant, l'ancien menu d'Open WebUI couvrait celui d'Ava
      (drCompte ? `<div class="dr-compte"><button type="button" class="dr-row" data-act="settings">${svg('gear')}<span class="dr-l">Réglages</span></button>` +
        (PARTAGE() ? `<button type="button" class="dr-row" data-act="profils">${svg('family')}<span class="dr-l">Changer de profil</span></button>` : '') +
        `<button type="button" class="dr-row" data-act="sortir"${drSortie === 'attente' ? ' disabled' : ''}>${svg('power')}<span class="dr-l">${drSortie === 'attente' ? 'Déconnexion…' : 'Se déconnecter'}</span></button>` +
        `<p class="dr-empty" role="status">${drSortie === 'erreur' ? 'La déconnexion n\'a pas marché. Vérifie ta connexion, puis réessaie.' : ''}</p></div>` : '');
    if (keepFocus) { const q = dr.querySelector('#dr-q'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
    dr.querySelector('.dr-x').addEventListener('click', closeDrawer);
    dr.querySelector('.dr-more')?.addEventListener('click', () => { drAll = !drAll; renderDrawer(); });
    dr.querySelector('.dr-addp')?.addEventListener('click', (e) => { e.stopPropagation(); drNewFolder = true; drFolderErr = ''; renderDrawer(); dr.querySelector('.dr-newp input')?.focus(); });
    dr.querySelector('.dr-newp')?.addEventListener('submit', async (e) => {
      e.preventDefault(); const name = e.target.n.value.trim(); if (!name) return;
      try {
        const r = await fetch('/api/v1/folders/', { method: 'POST', headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) });
        const j = await r.json().catch(() => null);
        if (!r.ok) throw new Error((j && j.detail) || 'Erreur ' + r.status);
        drNewFolder = false; drFolders = null; closeDrawer(); location.assign('/folders/' + j.id);
      } catch (err) { drFolderErr = /exists/i.test(err.message) ? 'Un projet porte déjà ce nom.' : 'Le projet n\'a pas été créé : ' + err.message; renderDrawer(); }
    });
    dr.querySelector('#dr-q').addEventListener('input', (e) => {
      drQuery = e.target.value.trim(); drFound = null; clearTimeout(drTimer);
      if (!drQuery) { renderDrawer(); return; }
      drTimer = setTimeout(async () => {
        try { drFound = await api('/search?text=' + encodeURIComponent(drQuery)); } catch (err) { drFound = []; }
        renderDrawer();
      }, 300);
    });
    dr.querySelectorAll('[data-chat]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); closeDrawer(); openChat(a.dataset.chat); }));
    dr.querySelectorAll('a.dr-row:not([data-chat]), a.dr-new').forEach((a) => a.addEventListener('click', () => closeDrawer()));
    dr.querySelectorAll('[data-act]').forEach((b) => b.addEventListener('click', (e) => {
      e.stopPropagation(); const a = b.dataset.act;
      if (a === 'theme') { applyTheme(isDark() ? 'light' : 'dark'); renderDrawer(); return; }
      if (a === 'account') { drCompte = !drCompte; drSortie = ''; renderDrawer(); const w = dr.querySelector('.dr-who'); w.focus({ preventScroll: true }); if (drCompte) dr.scrollTop = dr.scrollHeight; return; }
      if (a === 'sortir') { sortir(); return; }
      closeDrawer();
      if (a === 'report') { buildReport(); document.getElementById('ava-report-btn')?.click(); }
      else if (a === 'settings') openSettings();
      else if (DR_ACTS[a]) DR_ACTS[a]();
    }));
  }
  // Déconnexion depuis le tiroir : mêmes étapes que le menu d'Open WebUI (0.14). Si le serveur ne répond pas, la session reste et on le dit.
  async function sortir() {
    if (drSortie === 'attente') return; drSortie = 'attente'; renderDrawer();
    try {
      const r = await fetch('/api/v1/auths/signout', { method: 'POST', credentials: 'include', headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' } });
      if (!r.ok) throw new Error('signout ' + r.status);
      const j = await r.json().catch(() => null);
      set('token', null); try { sessionStorage.clear(); } catch (e) {}
      location.href = (j && j.redirect_url) || '/auth';
    } catch (e) { drSortie = 'erreur'; renderDrawer(); const el = document.getElementById('ava-drawer'); el.scrollTop = el.scrollHeight; }
  }
  // Coin inférieur droit (2026-12-30) : quand la zone de texte s'y rend (tablette, barre latérale ouverte), le drapeau passe
  // dans le rail et la version s'efface, au lieu de couvrir la zone de texte
  // Les mots du rail : seulement si tout tient sans défiler (47 px par bouton) ; sinon les icônes et leurs infobulles, comme avant
  function railMots() {
    const nav = document.getElementById('ava-rail'); if (!nav) return;
    const n = [...nav.querySelectorAll('.item')].filter((e) => getComputedStyle(e).display !== 'none').length;
    const oui = !isMobile() && n > 0 && nav.clientHeight >= n * 47 + 90;
    if (doc.classList.contains('ava-rail-mots') !== oui) doc.classList.toggle('ava-rail-mots', oui);
  }
  function coinPris() {
    const c = document.getElementById('message-input-container'), v = document.getElementById('ava-version');
    const r = c && c.getBoundingClientRect(); if (r && !r.width) return;
    const ok = !!r && !isMobile();
    doc.classList.toggle('ava-coin-pris', ok && r.right > innerWidth - 66);
    doc.classList.toggle('ava-version-off', ok && !!v && r.right > innerWidth - 26 - v.offsetWidth && r.bottom > innerHeight - 36);
  }
  // Accueil, brouillon en cours : Open WebUI écrit « Ava ‧ v0.14.0 », SON numéro de version, qu'on prend pour celui d'Ava
  function versionAccueil() {
    if (location.pathname !== '/') return;
    document.querySelectorAll('.mx-5 .text-xs > div').forEach((d) => {
      const est = !d.children.length && /^\s*\S.{0,40}\s[‧·]\s*v\d+\.\d+\.\d+\s*$/.test(d.textContent || '');
      if (d.classList.contains('ava-hide') !== est) d.classList.toggle('ava-hide', est);
    });
  }
  // Pastille de secours : seulement si la page n'a pas de bouton de menu d'Open WebUI visible
  function syncMenuButton() {
    if (!isMobile()) return;
    const has = [...document.querySelectorAll('#sidebar-toggle-button')].some((b) => !b.closest('#sidebar') && b.getClientRects().length && b.getBoundingClientRect().width > 0);
    if (doc.classList.contains('ava-has-toggle') !== has) doc.classList.toggle('ava-has-toggle', has);
  }

  // =====================  « Ma famille » : qui a accès, son rôle, ce qu'il peut faire  =====================
  // Réservé à l'administrateur. Utilise l'API d'Open WebUI avec la session de la personne connectée (aucune clé ici).
  // Rôle = groupe d'Open WebUI. Les permissions sont celles du GROUPE (elles s'appliquent à tous ses membres),
  // et Open WebUI additionne : « Tout le monde » + le groupe + ses groupes parents.
  const FAM_ROLES = [
    { key: 'coparent', group: 'Co-parents', label: 'Co-parent', sub: 'adulte', desc: 'Un adulte de la maison. Utilise l\'Ava famille librement. Ne gère pas les comptes.' },
    { key: 'famille', group: 'Famille', label: 'Famille', sub: 'membre', desc: 'Un membre de la famille. Utilise l\'Ava famille, avec les réglages du groupe Famille.' },
    { key: 'ado', group: 'Ados', with: 'Famille', label: 'Ado', sub: '13–17', desc: 'Toute l\'Ava famille (Ava, Web, Code), encadrée pour son âge : réponses franches, réduction des méfaits, aide pour juger les sources.' },
    { key: 'enfant', group: 'Enfants', with: 'Famille', label: 'Enfant', sub: '6–12', desc: 'Toute l\'Ava famille (Ava, Web, Code), encadrée pour son âge : mots simples, recherche Web filtrée, un parent pour les sujets délicats, les clés et les achats.' },
  ];
  const FAM_PERMS = [
    { k: ['features', 'web_search'], t: 'Web', d: 'Ava cherche sur Internet et cite ses sources' },
    { k: ['features', 'memories'], t: 'Mémoire', d: 'Ava retient ce qu\'on lui demande de retenir' },
    { k: ['chat', 'file_upload'], t: 'Photos et documents', d: 'Joindre des fichiers à une conversation' },
    { k: ['workspace', 'knowledge'], t: 'Ses propres documents', d: 'Créer ses bases de documents (privées) pour ses projets' },
  ];
  const FAM_COLORS = [['#DFE9C4', '#202918'], ['#533716', '#F1E3C8'], ['#2E4A3A', '#DFE9C4'], ['#4A3E2A', '#F1E3C8']];
  let fam = null, famView = { v: 'list' }, famBusy = false, famMsg = '';
  const fapi = async (path, opt = {}) => {
    const r = await fetch('/api/v1' + path, { ...opt, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' } });
    const j = await r.json().catch(() => null);
    if (!r.ok) throw new Error((j && (j.detail || j.message)) || ('Erreur ' + r.status));
    return j;
  };
  const pget = (p, k) => !!(p && p[k[0]] && p[k[0]][k[1]]);
  async function famLoad() {
    const g = await famG('etat').catch(() => null), gg = g && g.ok ? g : null;
    if (!(me && me.role === 'admin')) { fam = { users: [], groups: [], defs: {}, g: gg }; return; } // co-parent : seulement ce que le gardien lui montre
    const [u, groups, defs] = await Promise.all([fapi('/users/?page=1'), fapi('/groups/'), fapi('/users/default/permissions').catch(() => ({}))]);
    fam = { users: u.users || [], groups, defs, g: gg };
  }
  const famCoparent = () => !!(me && me.role !== 'admin' && (exGroups || []).includes('Co-parents'));
  const famGroup = (name) => fam.groups.find((g) => g.name === name);
  const groupChain = (g) => { const out = []; for (let x = g, n = 0; x && n < 8; n++) { out.push(x); x = x.parent_group_id && fam.groups.find((y) => y.id === x.parent_group_id); } return out; };
  function famRole(u) {
    if (u.role === 'admin') return 'parent';
    if (u.role === 'pending') return 'suspendu';
    // l'âge d'abord : un ado ou un enfant est aussi dans « Famille » (accès aux préréglages famille)
    for (const k of ['enfant', 'ado', 'coparent', 'famille']) { const r = FAM_ROLES.find((x) => x.key === k), g = r && famGroup(r.group); if (g && (u.group_ids || []).includes(g.id)) return r.key; }
    return 'aucun';
  }
  // Valeur effective d'une permission pour une personne, et d'où elle vient
  function famPerm(u, k) {
    if (u.role === 'admin') return { on: true, from: ['administrateur'] };
    const from = [];
    if (pget(fam.defs, k)) from.push('Tout le monde');
    const gs = new Set(); (u.group_ids || []).forEach((id) => groupChain(fam.groups.find((g) => g.id === id)).forEach((g) => gs.add(g)));
    gs.forEach((g) => { if (pget(g.permissions, k)) from.push(g.name); });
    return { on: from.length > 0, from };
  }
  const ROLE_TXT = { parent: ['Parent · administrateur', 'r-parent'], coparent: ['Co-parent', 'r-co'], famille: ['Famille', 'r-co'], suspendu: ['Accès suspendu', 'r-off'], aucun: ['Sans rôle familial', 'r-off'] };
  const famAv = (u, i, big) => { const [bg, fg] = u.role === 'admin' ? ['var(--accent)', 'var(--on-accent)'] : FAM_COLORS[i % FAM_COLORS.length];
    return `<span class="fm-av${big ? ' big' : ''}" style="background:${bg};color:${fg}">${esc(initials(u.name))}</span>`; };
  const seen = (u) => (!u.last_active_at ? 'jamais' : ago(u.last_active_at));

  function famList() {
    const users = [...fam.users].sort((a, b) => (a.role === 'admin' ? -1 : b.role === 'admin' ? 1 : a.name.localeCompare(b.name)));
    return `<header class="fm-hero"><span class="kicker">Gestion</span><h1>Ma famille</h1>
        <p>Qui utilise Ava à la maison, et ce que chacun peut faire. Chaque conversation reste privée à la personne qui l'écrit.</p></header>
      <div class="fm-list">${users.map((u, i) => { const r = famRole(u), [rt, rc] = ROLE_TXT[r] || ROLE_TXT.aucun;
        const facts = u.role === 'admin' ? ['Tout Ava', 'Gère la famille'].map((t) => `<span class="ok">${t}</span>`).join('')
          : FAM_PERMS.map((p) => `<span class="${famPerm(u, p.k).on ? 'ok' : 'no'}">${p.t}</span>`).join('');
        return `<button type="button" class="fm-card" data-u="${u.id}">${famAv(u, i)}<span class="fm-who"><b>${esc(u.name)}${me && u.id === me.id ? ' <em>(toi)</em>' : ''}</b>
          <small>Dernière visite : ${seen(u)}</small><span class="fm-role ${rc}">${rt}</span></span>${svg('chev')}<span class="fm-facts">${facts}</span></button>`; }).join('')}</div>
      <button type="button" class="fm-add">${svg('plus')}Ajouter un membre</button>
      <button type="button" class="fm-plan">${svg('family')}Le plan de ta famille<small>Réglages par personne, co-parents, appareils, signal de sécurité · aperçu, puis un clic</small></button>
      <p class="fm-note"><b>Toujours vrai, pour tout le monde :</b> personne ne lit les conversations des autres, pas même l'administrateur ;
      tout reste sur l'ordinateur de la maison. Les réglages détaillés restent dans <a href="/admin/users">Administration → Utilisateurs</a>.</p>`;
  }
  function famFiche(u) {
    const i = fam.users.indexOf(u), r = famRole(u), self = me && u.id === me.id, admin = u.role === 'admin';
    const role = FAM_ROLES.find((x) => x.key === r), g = role && role.group && famGroup(role.group);
    const first = esc(u.name.split(' ')[0]);
    const seg = admin ? `<p class="fm-help">Parent administrateur : gère Ava et la famille. Ce rôle ne se change pas ici.</p>`
      : `<div class="fm-seg" role="radiogroup" aria-label="Rôle">${FAM_ROLES.map((x) => { const ok = !x.soon && famGroup(x.group);
          return `<button type="button" role="radio" aria-checked="${x.key === r}" class="${x.key === r ? 'on' : ''}" data-role="${x.key}"${ok ? '' : ' disabled'}>${x.label}<small>${x.soon ? 'à venir' : x.sub}</small></button>`; }).join('')}</div>
        <p class="fm-help">${role ? esc(role.desc) : r === 'suspendu' ? 'Accès suspendu : la personne ne peut plus se connecter. Rien n\'est effacé.' : 'Choisis un rôle pour lui donner l\'Ava famille.'}</p>`;
    const perms = admin ? '' : `<h3>Ce que ${first} peut faire</h3>
      ${g ? `<p class="fm-help">Ces réglages s'appliquent à <b>tout le groupe ${esc(g.name)}</b>.</p>` : ''}
      <div class="fm-box">${FAM_PERMS.map((p, n) => { const e = famPerm(u, p.k), mine = g && pget(g.permissions, p.k), other = e.from.filter((f) => !g || f !== g.name);
        return `<div class="fm-tg"><span><b>${p.t}</b><small>${p.d}${e.on && other.length ? ` · aussi permis par : ${esc(other.join(', '))}` : ''}</small></span>
          <button type="button" role="switch" aria-checked="${e.on}" aria-label="${p.t}" class="fm-sw${e.on ? ' on' : ''}" data-p="${n}"${g ? '' : ' disabled'}></button></div>`; }).join('')}
        ${r === 'ado' ? (() => { const wg = famGroup(TRAVAIL_GROUP), on = !!(wg && (u.group_ids || []).includes(wg.id));
          return `<div class="fm-tg"><span><b>Mode Travail</b><small>Pour ses premiers emplois : un espace et une mémoire de travail séparés, encadrés pour son âge</small></span>
          <button type="button" role="switch" aria-checked="${on}" aria-label="Mode Travail" class="fm-sw${on ? ' on' : ''}" data-work="1"></button></div>`; })() : ''}
        <div class="fm-tg"><span><b>Accès hors de la maison</b><small>Géré dans la protection d'accès (Cloudflare Access) : son courriel doit y être autorisé.</small></span></div></div>
      ${r === 'enfant' || r === 'ado' ? `<button type="button" class="fm-ok" data-voit="${u.id}">Voir la page « Ce que mes parents voient » de ${first}</button>` : ''}
      <h3>Ce que ${first} ne voit jamais</h3>
      <ul class="fm-never"><li>Les conversations des autres membres, et les autres ne voient pas les siennes</li><li>Les données de travail de l'administrateur</li><li>Les versions privées d'Ava de l'administrateur</li></ul>
      <h3>Mot de passe</h3><p class="fm-help">${first} le change dans son profil. Pour le réinitialiser : <a href="/admin/users">Administration → Utilisateurs</a>.</p>
      ${self ? '' : u.role === 'pending' ? `<button type="button" class="fm-ok" data-do="reactivate">Réactiver l'accès de ${first}</button>`
        : `<button type="button" class="fm-danger" data-do="suspend">Suspendre l'accès de ${first}</button>`}`;
    return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>
      <header class="fm-id">${famAv(u, i, true)}<h1>${esc(u.name)}</h1><small>${esc(u.email)} · dernière visite : ${seen(u)}</small></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}<h3>Rôle</h3>${seg}${perms}`;
  }
  function famAdd() {
    const roles = FAM_ROLES.filter((x) => !x.soon && famGroup(x.group));
    if (famView.done) { const d = famView.done;
      return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button><header class="fm-hero"><span class="kicker">C'est fait</span><h1>${esc(d.name)} est ajouté·e</h1></header>
        <h3>Message à lui envoyer</h3><textarea class="fm-text" readonly rows="6">${esc(d.msg)}</textarea>
        <button type="button" class="fm-ok" data-do="copy">Copier le message</button>
        <h3>Il reste une étape, pour toi</h3><p class="fm-help">Pour utiliser Ava hors de la maison, son courriel doit être autorisé dans la protection d'accès (Cloudflare Access).
        Le mot de passe temporaire : donne-le de vive voix. Ava ne l'envoie jamais.</p>`; }
    return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>
      <header class="fm-hero"><span class="kicker">Nouveau membre</span><h1>Ajouter un membre</h1></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}
      <form class="fm-form" autocomplete="off"><h3>1. Qui ?</h3>
        <label>Prénom et nom<input name="name" required maxlength="80"></label>
        <label>Courriel (pour se connecter)<input name="email" type="email" required></label>
        <label>Mot de passe temporaire<input name="password" type="password" required minlength="8" autocomplete="new-password"><small>Tu le choisis et le lui donnes de vive voix. Il pourra le changer.</small></label>
        <h3>2. Son rôle</h3><div class="fm-box">${roles.map((x, n) => `<label class="fm-tg"><span><b>${x.label}</b><small>${esc(x.desc)}</small></span><input type="radio" name="role" value="${x.key}"${n ? '' : ' checked'}></label>`).join('')}</div>
        <h3>3. Ce qu'Ava fera pour toi</h3><ul class="fm-never"><li>Créer son compte avec le bon rôle</li><li>Te donner un message prêt à lui envoyer</li></ul>
        <button type="submit" class="fm-ok"${famBusy ? ' disabled' : ''}>${famBusy ? 'Création…' : 'Créer le compte'}</button></form>`;
  }

  // =====================  Plan famille, étape 1 : LECTURE SEULE (2026-12-21, accord de l'administrateur)  =====================
  // Le module de la politique familiale (copie intégrée en tête de ce fichier : window.AvaFamille) calcule le plan pour
  // Open WebUI à partir de l'état actuel. Rien n'est appliqué ici : l'application (étape 2) demandera l'accord de
  // l'administrateur, avec sauvegarde et retour en arrière (docs/FAMILLE-MEMBRES-APPAREILS.md, section 4).
  const FAM_POL_ROLE = { parent: 'parent-admin', coparent: 'parent', famille: 'adulte', ado: 'ado', enfant: 'enfant' };
  const FAM_CLE = { web: ['features', 'web_search'], memoire: ['features', 'memories'], fichiers: ['chat', 'file_upload'], documents: ['workspace', 'knowledge'] };
  const FAM_POL_TXT = { 'parent-admin': 'Administrateur', parent: 'Co-parent', adulte: 'Adulte', ado: 'Ado', enfant: 'Enfant' };
  function famRoleGroupes(u) {
    for (const k of ['enfant', 'ado', 'coparent', 'famille']) { const r = FAM_ROLES.find((x) => x.key === k), g = r && famGroup(r.group); if (g && (u.group_ids || []).includes(g.id)) return k; }
    return 'aucun';
  }
  // Famille telle qu'Open WebUI la voit aujourd'hui : rôle tiré des groupes, réglages = permissions effectives actuelles.
  // L'année de naissance n'est pas encore enregistrée (étape 2) : les changements liés à l'âge ne sont pas calculés.
  function famModele() {
    const F = window.AvaFamille, inG = (u, name) => { const g = famGroup(name); return !!(g && (u.group_ids || []).includes(g.id)); };
    const membres = [], hors = [];
    for (const u of fam.users) {
      const k = u.role === 'admin' ? 'parent' : famRoleGroupes(u);
      if (k === 'aucun') { hors.push(u); continue; }
      const reglages = {}; for (const [c, cle] of Object.entries(FAM_CLE)) reglages[c] = famPerm(u, cle).on;
      reglages.travail = inG(u, TRAVAIL_GROUP); reglages.allege = inG(u, 'Ados (allégé)');
      membres.push({ id: u.id, nom: u.name, role: FAM_POL_ROLE[k], naissance: null, suspendu: u.role === 'pending', reglages });
    }
    const etat = { defauts: JSON.parse(JSON.stringify(fam.defs || {})), groupes: {}, suspendus: fam.users.filter((u) => u.role === 'pending').map((u) => u.id) };
    for (const g of fam.groups) etat.groupes[g.name] = { perms: JSON.parse(JSON.stringify(g.permissions || {})), membres: fam.users.filter((u) => (u.group_ids || []).includes(g.id)).map((u) => u.id) };
    return { F, f: { membres, appareils: [], politique: {} }, etat, hors };
  }
  // Ce qui est VRAI aujourd'hui pour un jeune : pas encore de signal de sécurité (étape 5), d'appareils (étape 4), de demande
  // envoyée par Ava ni de passage automatique à 18 ans. Et l'administrateur peut encore ouvrir les Notes des membres
  // (réglage BYPASS_ADMIN_ACCESS_CONTROL d'Open WebUI, actif par défaut) : la page ne promet donc rien sur les notes.
  function famVoitLive(F, f, id, reel) {
    // reel : règles du gardien (après la migration) ; sinon, ce qui est vrai avant (pas de signal ni d'appareils)
    const v = F.ceQueMesParentsVoient(reel ? f : { ...f, politique: { alerteDanger: 'aucune' } }, id); if (!v) return null;
    // Rien n'est automatique à 18 ans (le parent décide) ; l'administrateur d'Open WebUI peut ouvrir les notes : on ne promet pas le contraire
    const vrai = (l) => (l || []).map((t) => { t = t.replace(/ ; à 18 ans, ton compte devient adulte/, '').replace(/, tes notes ou tes souvenirs/, ' ou tes souvenirs').replace(/Voir tes notes ou tes souvenirs/, 'Voir tes souvenirs');
      return reel ? t : t.replace(/ et tes appareils/, ''); }).filter((t) => reel || !/appareil/i.test(t));
    // Aujourd'hui : l'ado règle lui-même le filtre de la page Recherche (modéré par défaut, décision du 2026-12-20) ;
    // le profil ne change pas tout seul avec l'âge (année de naissance pas encore enregistrée).
    const m = f.membres.find((x) => x.id === id), role = m && m.role;
    const reg = (v.tesReglages || []).map((t) => /^Recherche web : oui, filtre modéré/.test(t) && role === 'ado' ? (reel ? t + ' ; tu peux le rendre plus strict dans la page Recherche' : 'Recherche web : oui ; filtre modéré par défaut, que tu peux régler dans la page Recherche')
      : /^Encadrement : selon ton âge/.test(t) && !(reel && m && Number.isInteger(m.naissance)) ? `Encadrement : profil ${role === 'enfant' ? 'Enfant' : 'Ado'}, choisi par tes parents` : t);
    const demander = !v.tesReglages ? null : !reel ? 'Tu veux changer un réglage ? Parles-en à tes parents.'
      : role === 'enfant' ? 'Tu veux changer quelque chose ? Écris-le plus bas : tes parents recevront ta demande.' : 'Tu trouves un réglage trop strict ? Écris ta demande plus bas, avec ta raison : tes parents la recevront.';
    return { ...v, peuvent: vrai(v.peuvent), jamais: vrai(v.jamais), tesReglages: v.tesReglages ? reg : null, demander };
  }
  function famVoitHtml(v) {
    const ul = (l) => `<ul class="fm-never">${l.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`;
    return `<div class="fm-voit"><h3>Ils peuvent</h3>${ul(v.peuvent)}<h3>Ils ne peuvent jamais</h3>${ul(v.jamais)}
      ${v.tesReglages ? `<h3>Tes réglages en ce moment</h3>${ul(v.tesReglages)}` : ''}${v.demander ? `<p class="fm-help">${esc(v.demander)}</p>` : ''}</div>`;
  }
  function famVoit(u) {
    const back = `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>`;
    if (!window.AvaFamille) return back + '<p class="fm-msg">Le module de la famille n\'est pas chargé.</p>';
    const { F, f } = famModele(), v = famVoitLive(F, f, u.id), first = esc(u.name.split(' ')[0]);
    if (!v) return back + `<p class="fm-help">${first} n'a pas de rôle familial : choisis-en un d'abord.</p>`;
    return back + `<header class="fm-hero"><span class="kicker">Aperçu · ce que ${first} voit</span><h1>${esc(v.titre)}</h1>
      <p>La page que ${first} trouve dans son menu, sous « Ce que mes parents voient ». Elle dit seulement ce qui est vrai aujourd'hui.</p></header>
      ${famVoitHtml(v)}<p class="fm-note">Le signal de sécurité sans contenu (étape 5) et les appareils (étape 4) s'y ajouteront quand ils seront en place.</p>`;
  }
  function famPlan() {
    const back = `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>`;
    if (!window.AvaFamille) return back + '<p class="fm-msg">Le module de la famille n\'est pas chargé.</p>';
    const { F, f, etat, hors } = famModele();
    const ops = F.planOWUI(f, etat), apres = F.appliquerPlanSimule(etat, ops), stable = F.planOWUI(f, apres).length === 0;
    const nom = (id) => (f.membres.find((m) => m.id === id) || {}).nom || 'un membre';
    const perso = (g) => (/^Ava · réglages · /.test(g) ? nom(g.replace(/^Ava · réglages · /, '')) : null);
    const lab = (sec, perm) => (FAM_PERMS.find((x) => x.k[0] === sec && x.k[1] === perm) || { t: perm }).t;
    const txt = (o) => { const pn = o.groupe && perso(o.groupe);
      if (o.op === 'defaut') return `« Tout le monde » : ${lab(o.section, o.perm)} ${o.valeur ? 'permis à tous' : 'n\'est plus donné à tous (chacun le reçoit selon ses réglages)'}`;
      if (o.op === 'creer-groupe') return pn ? `Créer le groupe de réglages personnels de ${pn}` : `Créer le groupe « ${o.groupe} »`;
      if (o.op === 'supprimer-groupe') return `Supprimer le groupe « ${o.groupe} »`;
      if (o.op === 'permission') return pn ? `${pn} : ${lab(o.section, o.perm)} ${o.valeur ? 'permis' : 'retiré'}` : `Groupe « ${o.groupe} » : ${lab(o.section, o.perm)} ${o.valeur ? 'permis' : 'retiré (le réglage devient personnel)'}`;
      if (o.op === 'ajouter') return pn ? null : `Ajouter ${nom(o.membre)} au groupe « ${o.groupe} »`;
      if (o.op === 'retirer') return `Retirer ${nom(o.membre)} du groupe « ${o.groupe} »`;
      if (o.op === 'suspendre') return `Suspendre l'accès de ${nom(o.membre)}`;
      if (o.op === 'reactiver') return `Réactiver l'accès de ${nom(o.membre)}`;
      return o.op; };
    // Regroupe : une ligne par groupe vidé, une par personne (ses réglages personnels), une pour « Tout le monde »
    const lignes = [], paquets = new Map();
    const paquet = (cle, debut) => { if (!paquets.has(cle)) { const x = { debut, oui: [], non: [] }; paquets.set(cle, x); lignes.push(x); } return paquets.get(cle); };
    for (const o of ops) { const pn = o.groupe && perso(o.groupe);
      if (o.op === 'defaut' && !o.valeur) paquet('defaut', '« Tout le monde » ne reçoit plus d\'office').non.push(lab(o.section, o.perm));
      else if (o.op === 'permission' && !pn && !o.valeur) paquet('g:' + o.groupe, `Groupe « ${o.groupe} » : réglages retirés du groupe, ils deviennent personnels`).non.push(lab(o.section, o.perm));
      else if (pn && (o.op === 'creer-groupe' || o.op === 'permission' || o.op === 'ajouter')) { const x = paquet('p:' + o.groupe, `${pn} : ses propres réglages`);
        if (o.op === 'permission') (o.valeur ? x.oui : x.non).push(lab(o.section, o.perm)); }
      else { const t = txt(o); if (t) lignes.push(t); } }
    const fmt = (x) => typeof x === 'string' ? x : x.debut + (x.oui.length ? ` : ${x.oui.join(', ')}` : '') + (x.non.length ? `${x.oui.length ? ' ; pas ' : ' : '}${x.non.join(', ')}` : '');
    const lignesTxt = lignes.map(fmt);
    const titres = { web: 'Web', memoire: 'Mémoire', fichiers: 'Photos et docs', documents: 'Ses documents' };
    let exact = true; const ajust = [];
    const rows = f.membres.filter((m) => m.role !== 'parent-admin').map((m) => { const e = F.reglagesEffectifs(f, m.id);
      e.ajustements.forEach((a) => ajust.push(`${m.nom} : ${titres[a.reglage] || a.reglage} ramené à « ${a.applique === true ? 'oui' : a.applique === false ? 'non' : a.applique} » (${a.raison})`));
      const cells = Object.keys(FAM_CLE).map((c) => { const avant = !!m.reglages[c], prevu = !!e[c];
        if (F.permissionOWUI(apres, m.id, c) !== prevu) exact = false;
        return `<td class="${avant === prevu ? '' : 'chg'}">${avant ? 'oui' : 'non'}${avant === prevu ? '' : ` → <b>${prevu ? 'oui' : 'non'}</b>`}</td>`; }).join('');
      return `<tr><th scope="row">${esc(m.nom)}<small>${FAM_POL_TXT[m.role]}${m.suspendu ? ' · suspendu' : ''}</small></th>${cells}</tr>`; }).join('');
    const pbs = F.valider(f).map((x) => x.texte);
    const ul = (l) => `<ul class="fm-never">${l.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`;
    return back + `<header class="fm-hero"><span class="kicker">Aperçu · rien n'est appliqué</span><h1>Le plan de ta famille</h1>
        <p>Aujourd'hui, les réglages appartiennent aux groupes : changer « Web » pour un enfant le change pour tous les enfants.
        Le plan donne à chaque personne ses propres réglages, dans les limites de son âge, et garde ce que chacun a déjà.</p></header>
      <p class="fm-msg">Aperçu : rien n'est encore appliqué. Le bouton au bas de la page fait d'abord une sauvegarde complète (groupes, permissions, rôles), puis applique le plan. Tu pourras revenir en arrière d'un clic.</p>
      <h3>Réglages de chaque personne : aujourd'hui → avec le plan</h3>
      ${rows ? `<div class="fm-tablewrap"><table class="fm-plan-t"><thead><tr><th scope="col">Membre</th>${Object.values(titres).map((t) => `<th scope="col">${t}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`
        : '<p class="fm-help">Aucun membre avec un rôle familial pour l\'instant.</p>'}
      ${ajust.length ? `<h3>Limites de l'âge appliquées</h3>${ul(ajust)}` : ''}
      <h3>Ce qu'Ava changerait dans Open WebUI</h3>${lignesTxt.length ? ul(lignesTxt) + `<p class="fm-help">${ops.length} opération(s) en tout.</p>` : '<p class="fm-help">Rien : tout est déjà en place.</p>'}
      <h3>Vérifications</h3>${ul([
        exact ? 'Après le plan, chaque membre aurait exactement les réglages prévus (essai sur une copie, rien n\'est envoyé).' : 'Attention : après le plan, au moins un réglage ne serait pas celui prévu.',
        stable ? 'Un deuxième passage ne changerait plus rien.' : 'Attention : un deuxième passage changerait encore quelque chose.',
        ...pbs, ...(hors.length ? [`Sans rôle familial, non touchés : ${hors.map((u) => u.name).join(', ')}.`] : []),
        'Après le plan, tu pourras indiquer l\'année de naissance de chacun : Ava proposera alors le bon profil au bon moment (rien d\'automatique).'])}
      <h3>Ce que le plan met en place</h3><ol class="fm-steps">
        <li><b>Réglages par personne</b>, dans les limites de l'âge, vérifiés par le serveur (personne ne peut les contourner).</li>
        <li><b>Rôle Co-parent</b> : gère seulement les enfants et les ados.</li>
        <li><b>Appareils</b> : personnels ou partagés, un NIP par profil sur un appareil partagé, révocation d'un appareil perdu.</li>
        <li><b>Signal de sécurité sans contenu</b>, annoncé d'avance au jeune.</li></ol>
      ${fam.g ? `<button type="button" class="fm-ok" data-migrer="1"${pbs.length && F.valider(f).some((x) => x.grave) ? ' disabled' : ''}>Appliquer le plan</button>`
        : '<p class="fm-msg">Le gardien de la famille (ava_famille) ne répond pas : il s\'installe tout seul à ta prochaine visite. Recharge la page dans un instant.</p>'}`;
  }
  // Page du jeune : « Ce que mes parents voient », pour lui-même, avec ses vraies permissions d'aujourd'hui.
  async function openParents() {
    if (!me || !window.AvaFamille) return;
    await exLoadProfil(); // profil (Enfant, Ado) et groupes de la personne
    let el = document.getElementById('ava-parents');
    if (!el) { el = document.createElement('div'); el.id = 'ava-parents'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Ce que mes parents voient'); document.body.appendChild(el);
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') el.classList.remove('show'); }); }
    const F = window.AvaFamille, P = myPerms || {}, g = exGroups || [], on = (s, k) => !!(P[s] && P[s][k]);
    let gd = null; try { gd = await famG('etat'); } catch (e) {}
    const mg = gd && gd.ok && gd.migre && (gd.membres || []).find((x) => x.id === me.id), reel = !!(mg && mg.reglages);
    const role = reel ? (['enfant', 'ado'].includes(mg.role) ? mg.role : 'adulte') : exProfil === 'enfant' ? 'enfant' : exProfil === 'ado' ? 'ado' : 'adulte';
    const f = reel ? { membres: [{ id: me.id, nom: mg.nom, role: mg.role, naissance: mg.naissance ?? null, reglages: mg.reglages }], appareils: gd.appareils || [], politique: gd.politique || {} }
      : { membres: [{ id: me.id, nom: me.name, role, naissance: null, reglages: { web: on('features', 'web_search'), memoire: !(P.features && P.features.memories === false),
      fichiers: on('chat', 'file_upload'), documents: on('workspace', 'knowledge'), travail: g.includes(TRAVAIL_GROUP), allege: g.includes('Ados (allégé)') } }], appareils: [], politique: {} };
    const v = famVoitLive(F, f, me.id, reel);
    if (reel && role !== 'adulte') set('ava-parents-vu:' + me.id, parentsCle(gd, mg));
    const sigs = reel ? (gd.signaux || []).filter((s) => s.membre === me.id) : [], dems = reel ? (gd.demandes || []).filter((d) => d.membre === me.id && !d.fait) : [];
    const extra = reel && role !== 'adulte' ? `${sigs.length ? `<h3>Signaux reçus par tes parents</h3><p class="fm-help">${sigs.map((s) => dateCourte(s.date)).join(' · ')} : seulement « sujet de sécurité » et l'heure, jamais ce que tu as écrit.</p>` : ''}
      <h3>Faire une demande</h3>${dems.length ? `<ul class="fm-never">${dems.map((d) => `<li>${esc(d.texte)} <small>(${dateCourte(d.date)}, en attente)</small></li>`).join('')}</ul>` : ''}
      <form class="fm-form fm-dem" autocomplete="off"><label>Ta demande<textarea class="fm-text" name="t" rows="3" maxlength="500" required placeholder="${role === 'enfant' ? 'Ex. : je voudrais pouvoir montrer une photo à Ava pour mes devoirs.' : 'Ex. : je voudrais le mode Travail pour mon emploi d\'été, parce que…'}"></textarea></label>
      <button type="submit" class="fm-ok">Envoyer à mes parents</button><p class="fm-help" role="status"></p></form>` : '';
    el.innerHTML = `<div class="fm-wrap"><button type="button" class="x" aria-label="Fermer">✕</button>
      <header class="fm-hero"><span class="kicker">Ta vie privée</span><h1>${esc(v.titre)}</h1>
      <p>${role === 'enfant' ? 'Ava te dit tout, sans secret.' : 'Ava te dit exactement ce que tes parents peuvent faire, et ce qu\'ils ne peuvent pas faire.'}</p></header>${famVoitHtml(v)}${extra}</div>`;
    el.querySelector('.x').addEventListener('click', () => el.classList.remove('show'));
    el.querySelector('.fm-dem')?.addEventListener('submit', async (e) => { e.preventDefault(); const fo = e.target, st = fo.querySelector('[role=status]'), b = fo.querySelector('button');
      b.disabled = true; try { const r = await famG('demande', { texte: fo.t.value }); st.textContent = r.ok ? 'Envoyée ! Tes parents la verront dans « Ma famille ».' : r.raison; if (r.ok) fo.t.value = ''; }
      catch (err) { st.textContent = 'Ça n\'a pas fonctionné : ' + err.message; } b.disabled = false; });
    el.classList.add('show'); el.scrollTop = 0;
  }
  // =====================  Gardien de la famille (ava_famille) : étapes 2 à 5 du plan (2026-12-21)  =====================
  // Après la migration, chaque changement passe par le gardien, côté serveur : il vérifie QUI demande (la session, jamais le
  // navigateur), valide avec la politique (bornes de l'âge ; un co-parent gère seulement les enfants et les ados), puis
  // l'applique aux groupes d'Open WebUI. Avant la migration, « Ma famille » garde son fonctionnement par groupe.
  const FG = 'ava_famille';
  async function famG(action, data = {}, token) {
    const r = await nativeFetch('/api/chat/completions', { method: 'POST', headers: { Authorization: 'Bearer ' + (token || get('token') || ''), 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: FG, stream: false, messages: [{ role: 'user', content: JSON.stringify({ action, ...data }) }] }) });
    if (!r.ok) { const e = new Error(r.status === 401 ? 'session expirée' : 'le gardien de la famille ne répond pas (' + r.status + ')'); e.status = r.status; throw e; }
    const j = await r.json().catch(() => null), c = j && j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content;
    try { return JSON.parse(c || ''); } catch (e) { throw new Error('réponse illisible du gardien'); }
  }
  const famPerso = () => !!(fam && fam.g && fam.g.migre);
  const famM = (id) => fam && fam.g && (fam.g.membres || []).find((m) => m.id === id);
  const POL_ROLE_TXT = { 'parent-admin': ['Parent · administrateur', 'r-parent'], parent: ['Co-parent', 'r-co'], adulte: ['Adulte', 'r-co'], ado: ['Ado', 'r-co'], enfant: ['Enfant', 'r-co'] };
  const FAM_SEG = [['parent', 'Co-parent', 'adulte'], ['adulte', 'Adulte', 'membre'], ['ado', 'Ado', '13–17'], ['enfant', 'Enfant', '6–12']];
  const FAM_REG = [['web', 'Web', 'Ava cherche sur Internet et cite ses sources'], ['memoire', 'Mémoire', 'Ava retient ce qu\'on lui demande de retenir'],
    ['fichiers', 'Photos et documents', 'Joindre des fichiers à une conversation'], ['documents', 'Ses propres documents', 'Créer ses bases de documents (privées) pour ses projets']];
  const dateCourte = (t) => new Date(t * 1000).toLocaleString('fr-CA', { day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' });
  const prenom = (n) => esc(String(n || '').split(' ')[0]);
  async function famDo(action, data, ok) {
    if (famBusy) return; famBusy = true;
    try {
      const r = await famG(action, data); if (!r.ok) throw new Error(r.raison || 'refusé');
      const aj = (r.ajustements || []).map((a) => a.raison);
      await famLoad(); famMsg = ok + (aj.length ? ' Limite de l\'âge : ' + aj.join(' ; ') + '.' : '');
    } catch (e) { famMsg = 'Ça n\'a pas fonctionné : ' + e.message; }
    famBusy = false; famRender();
  }
  // Famille au format de la politique (pour ses suggestions liées à l'âge), d'après ce que le gardien montre
  const famPol = () => ({ membres: (fam.g.membres || []).map((m) => ({ id: m.id, nom: m.nom, role: m.role, naissance: m.naissance ?? null, suspendu: m.suspendu, reglages: m.reglages || {} })),
    appareils: fam.g.appareils || [], politique: fam.g.politique || {} });

  function famAlertes() { // signaux et demandes à traiter, en tête de la liste
    const g = fam.g, nom = (id) => (famM(id) || {}).nom || 'un membre';
    const sig = (g.signaux || []).filter((s) => !(s.vuPar || []).includes(g.moi.id) && s.membre !== g.moi.id);
    const dem = (g.demandes || []).filter((d) => !d.fait && d.membre !== g.moi.id);
    return (sig.length ? `<div class="fm-alerte" role="alert">${sig.map((s) => `<div><p><b>Sujet de sécurité : ${esc(nom(s.membre))}</b> · ${dateCourte(s.date)}</p>
        <small>Ava ne transmet jamais le sujet ni le contenu. ${prenom(nom(s.membre))} sait que tu as reçu ce signal. Va lui parler, avec calme et sans accuser ; au besoin : Tel-jeunes 1 800 263-2266, Ligne Parents 1 800 361-5085, 911 en cas de danger.</small>
        <button type="button" class="fm-ok" data-vu="${esc(s.id)}">J'ai vu</button></div>`).join('')}</div>` : '') +
      (dem.length ? `<div class="fm-demandes"><h3>Demandes</h3>${dem.map((d) => `<div><p><b>${esc(nom(d.membre))}</b> · ${dateCourte(d.date)}</p><blockquote>${esc(d.texte)}</blockquote>
        <button type="button" class="fm-ok" data-fait="${esc(d.id)}">C'est réglé</button></div>`).join('')}</div>` : '');
  }
  function famListG() {
    const g = fam.g, admin = g.moi.admin, users = fam.users || [];
    const ms = [...g.membres].sort((a, b) => (a.role === 'parent-admin' ? -1 : b.role === 'parent-admin' ? 1 : String(a.nom).localeCompare(b.nom)));
    const cartes = ms.map((m, i) => { const [rt, rc] = m.suspendu ? ['Accès suspendu', 'r-off'] : POL_ROLE_TXT[m.role] || ['?', 'r-off'], e = m.effectifs;
      const facts = m.role === 'parent-admin' ? ['Tout Ava', 'Gère la famille'].map((t) => `<span class="ok">${t}</span>`).join('') : e ? FAM_REG.map(([k, t]) => `<span class="${e[k] ? 'ok' : 'no'}">${t}</span>`).join('') : '';
      const sig = (g.signaux || []).some((s) => s.membre === m.id && !(s.vuPar || []).includes(g.moi.id));
      const tag = admin || (e && m.id !== g.moi.id) ? 'button' : 'div';
      return `<${tag}${tag === 'button' ? ` type="button" class="fm-card" data-g="${m.id}"` : ' class="fm-card fm-fixe"'}>${famAv({ name: m.nom, role: m.role === 'parent-admin' ? 'admin' : 'user' }, i)}
        <span class="fm-who"><b>${esc(m.nom)}${m.id === g.moi.id ? ' <em>(toi)</em>' : ''}${sig ? ' <span class="fm-pastille" title="Signal de sécurité">!</span>' : ''}</b>
        <small>${m.derniereVisite != null ? 'Dernière visite : ' + ago(m.derniereVisite) : 'Adulte de la famille'}${Number.isInteger(m.naissance) ? ' · ' + (g.annee - m.naissance) + ' ans cette année' : ''}</small>
        <span class="fm-role ${rc}">${rt}</span></span>${tag === 'button' ? svg('chev') : ''}<span class="fm-facts">${facts}</span></${tag}>`; }).join('');
    const hors = (g.hors || []).map((u) => `<button type="button" class="fm-card" data-hors="${u.id}">${famAv({ name: u.nom, role: 'user' }, 0)}<span class="fm-who"><b>${esc(u.nom)}</b>
        <small>${esc(u.email || '')}</small><span class="fm-role r-off">Sans rôle familial</span></span>${svg('chev')}</button>`).join('');
    const ecarts = admin ? (g.plan || []).length : 0;
    return `<header class="fm-hero"><span class="kicker">${admin ? 'Gestion' : 'Co-parent'}</span><h1>Ma famille</h1>
        <p>${admin ? 'Qui utilise Ava à la maison, et ce que chacun peut faire.' : 'Tu règles Ava pour les enfants et les ados de la maison.'} Chaque conversation reste privée à la personne qui l'écrit.</p></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}${famAlertes()}
      <div class="fm-list">${cartes}${hors}</div>
      <button type="button" class="fm-add">${svg('plus')}${admin ? 'Ajouter un membre' : 'Ajouter un enfant ou un ado'}</button>
      <button type="button" class="fm-plan" data-vue="appareils">${svg('shield')}Les appareils<small>Personnels ou partagés · NIP par profil · révoquer un appareil perdu</small></button>
      ${admin ? `<button type="button" class="fm-plan" data-vue="plan">${svg('family')}Réglages par personne : en place<small>${ecarts ? `${ecarts} écart(s) avec Open WebUI : à remettre en ordre` : 'Tout est en ordre · retour en arrière possible'}</small></button>
      <h3>Signal de sécurité</h3><div class="fm-box"><div class="fm-tg"><span><b>Signal sans contenu</b><small>Si un enfant ou un ado parle d'un danger immédiat ou d'un leurre en ligne, tu reçois « sujet de sécurité » et l'heure, jamais le contenu. Le jeune le sait d'avance, et Ava lui dit quand un signal part.</small></span>
        <button type="button" role="switch" aria-checked="${(g.politique || {}).alerteDanger !== 'aucune'}" aria-label="Signal de sécurité" class="fm-sw${(g.politique || {}).alerteDanger !== 'aucune' ? ' on' : ''}" data-pol="1"></button></div></div>` : ''}
      <p class="fm-note"><b>Toujours vrai, pour tout le monde :</b> personne ne lit les conversations des autres, pas même l'administrateur ; tout reste sur l'ordinateur de la maison.</p>`;
  }
  function famFicheG(m) {
    const g = fam.g, F = window.AvaFamille, admin = g.moi.admin, self = m.id === g.moi.id, e = m.effectifs || {}, first = prenom(m.nom);
    const niv = m.role === 'enfant' || m.role === 'ado' ? m.role : 'adulte', bornes = (F && F.BORNES[niv]) || {}, age = Number.isInteger(m.naissance) ? g.annee - m.naissance : null;
    const u = (fam.users || []).find((x) => x.id === m.id) || {};
    const back = `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>`;
    const head = `${back}<header class="fm-id">${famAv({ name: m.nom, role: m.role === 'parent-admin' ? 'admin' : 'user' }, 1, true)}<h1>${esc(m.nom)}</h1>
      <small>${esc(m.email || u.email || '')}${m.derniereVisite != null ? ' · dernière visite : ' + ago(m.derniereVisite) : ''}</small></header>${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}`;
    if (m.role === 'parent-admin') return head + `<p class="fm-help">Parent administrateur : gère Ava et la famille. Ce rôle se change dans Administration → Utilisateurs.</p>`;
    const roles = FAM_SEG.filter(([k]) => admin || k === 'ado' || k === 'enfant');
    const seg = self ? '' : `<h3>Rôle</h3><div class="fm-seg" role="radiogroup" aria-label="Rôle" style="grid-template-columns:repeat(${roles.length},1fr)">${roles.map(([k, l, s]) =>
      `<button type="button" role="radio" aria-checked="${k === m.role}" class="${k === m.role ? 'on' : ''}" data-rg="${k}">${l}<small>${s}</small></button>`).join('')}</div>
      <p class="fm-help">Changer de rôle repart des réglages par défaut du nouveau profil (rien n'est hérité en douce). Un jeune voit le changement dans sa page « Ce que mes parents voient ».</p>`;
    const sugg = F ? F.suggestions(famPol(), new Date()).filter((x) => x.membre === m.id) : [];
    const naiss = self ? '' : `<h3>Année de naissance</h3><form class="fm-naiss fm-form" autocomplete="off"><label>Année (seulement l'année : Ava n'a pas besoin de la date)
        <input name="annee" type="number" inputmode="numeric" min="${g.annee - 110}" max="${g.annee}" value="${Number.isInteger(m.naissance) ? m.naissance : ''}" placeholder="ex. ${g.annee - 9}"></label>
        <button type="submit" class="fm-ok">Enregistrer</button></form>
      ${sugg.map((x) => `<p class="fm-msg">${esc(x.texte)}</p>`).join('')}`;
    const sw = (k, t, d, extra = '', off = false) => { const interdit = bornes[k] && bornes[k].length === 1 && bornes[k][0] === false;
      return `<div class="fm-tg"><span><b>${t}</b><small>${d}${interdit ? ` · pas pour un ${niv === 'enfant' ? 'enfant' : niv}` : ''}${extra}</small></span>
        <button type="button" role="switch" aria-checked="${!!e[k]}" aria-label="${t}" class="fm-sw${e[k] ? ' on' : ''}" data-reg="${k}"${interdit || off ? ' disabled' : ''}></button></div>`; };
    const filtres = niv === 'enfant' ? '' : niv === 'ado' ? `<div class="fm-tg fm-col"><span><b>Filtre de la recherche web</b><small>${e.allege ? 'Encadrement allégé : au choix du parent.' : 'Modéré ou strict ; « au choix » seulement avec l\'encadrement allégé.'} ${first} peut choisir plus strict, jamais moins.</small></span>
        <div class="fm-seg" style="grid-template-columns:repeat(${e.allege ? 3 : 2},1fr)">${(e.allege ? ['strict', 'modere', 'standard'] : ['strict', 'modere']).map((v) =>
          `<button type="button" class="${e.filtreWeb === v ? 'on' : ''}" data-filtre="${v}">${{ strict: 'Strict', modere: 'Modéré', standard: 'Au choix' }[v]}</button>`).join('')}</div></div>` : '';
    const allege = niv !== 'ado' ? '' : sw('allege', 'Encadrement allégé', age !== null && age >= 16 ? 'Pour un ado de 16 ou 17 ans que tu juges prêt : ton plus adulte et filtre web au choix. La sécurité (détresse, leurre, signal) ne change jamais.'
      : 'À partir de l\'année de ses 16 ans' + (age === null ? ' : indique son année de naissance' : ''), '', !(age !== null && age >= 16) && !e.allege);
    const regl = self ? '' : `<h3>Ce que ${first} peut faire</h3><p class="fm-help">Ces réglages sont à ${first} seulement : ils ne changent rien pour les autres membres.</p>
      <div class="fm-box">${FAM_REG.map(([k, t, d]) => sw(k, t, d)).join('')}
        ${niv !== 'adulte' ? sw('travail', 'Mode Travail', 'Pour ses premiers emplois : un espace et une mémoire de travail séparés, encadrés pour son âge') : ''}
        ${niv === 'enfant' ? `<div class="fm-tg"><span><b>Recherche web filtrée</b><small>Toujours stricte pour un enfant.</small></span></div>` : ''}
        ${filtres}${allege}
        ${admin ? `<div class="fm-tg"><span><b>Accès hors de la maison</b><small>Géré dans la protection d'accès (Cloudflare Access) : son courriel doit y être autorisé.</small></span></div>` : ''}</div>`;
    const sigs = (g.signaux || []).filter((s) => s.membre === m.id);
    const signaux = niv === 'adulte' ? '' : `<h3>Signaux de sécurité</h3><p class="fm-help">${sigs.length ? sigs.map((s) => dateCourte(s.date)).join(' · ') + ` (sans contenu ; ${first} le sait)` : 'Aucun.'}</p>
      <button type="button" class="fm-ok" data-voit="${m.id}">Voir la page « Ce que mes parents voient » de ${first}</button>`;
    const acces = self ? '' : m.suspendu ? `<button type="button" class="fm-ok" data-susp="0">Réactiver l'accès de ${first}</button>` : `<button type="button" class="fm-danger" data-susp="1">Suspendre l'accès de ${first}</button>`;
    return head + seg + naiss + regl + signaux + `<h3>Ce que ${first} ne voit jamais</h3><ul class="fm-never"><li>Les conversations des autres membres, et les autres ne voient pas les siennes</li><li>Les données de travail de l'administrateur</li></ul>` + acces;
  }
  function famHorsG(u) { // compte d'Open WebUI sans rôle familial : l'administrateur lui en donne un
    return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button><header class="fm-id">${famAv({ name: u.nom, role: 'user' }, 0, true)}<h1>${esc(u.nom)}</h1><small>${esc(u.email || '')}</small></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}<h3>Choisir son rôle</h3><div class="fm-seg" role="radiogroup">${FAM_SEG.map(([k, l, s]) => `<button type="button" role="radio" aria-checked="false" data-rg="${k}">${l}<small>${s}</small></button>`).join('')}</div>
      <p class="fm-help">Il reçoit les réglages par défaut de ce rôle, que tu pourras ajuster ensuite.</p>`;
  }
  function famAddG() {
    if (famView.done) return famAdd();
    const admin = fam.g.moi.admin, roles = FAM_SEG.filter(([k]) => admin || k === 'ado' || k === 'enfant'), an = fam.g.annee;
    return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>
      <header class="fm-hero"><span class="kicker">Nouveau membre</span><h1>${admin ? 'Ajouter un membre' : 'Ajouter un enfant ou un ado'}</h1></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}
      <form class="fm-form fm-add-g" autocomplete="off"><h3>1. Qui ?</h3>
        <label>Prénom et nom<input name="name" required maxlength="80"></label>
        <label>Courriel (pour se connecter)<input name="email" type="email" required></label>
        <label>Mot de passe temporaire<input name="password" type="password" required minlength="8" autocomplete="new-password"><small>Tu le choisis et le lui donnes de vive voix. Il pourra le changer.</small></label>
        <label>Année de naissance (facultatif, l'année seulement)<input name="annee" type="number" inputmode="numeric" min="${an - 110}" max="${an}"><small>Ava propose alors le bon profil au bon moment (Enfant → Ado à 13 ans, Adulte à 18 ans). Rien n'est automatique : tu décides.</small></label>
        <h3>2. Son rôle</h3><div class="fm-box">${roles.map(([k, l, s], n) => `<label class="fm-tg"><span><b>${l}</b><small>${s}</small></span><input type="radio" name="role" value="${k}"${n ? '' : ' checked'}></label>`).join('')}</div>
        <button type="submit" class="fm-ok"${famBusy ? ' disabled' : ''}>${famBusy ? 'Création…' : 'Créer le compte'}</button></form>`;
  }
  async function famCreateG(ev) {
    ev.preventDefault(); const f = ev.target, name = f.name.value.trim(), email = f.email.value.trim();
    if (famBusy) return; famBusy = true; famMsg = ''; famRender();
    try {
      const r = await famG('ajouter', { nom: name, email, motDePasse: f.password.value, role: f.role.value, naissance: f.annee.value ? Number(f.annee.value) : null });
      if (!r.ok) throw new Error(r.raison || 'refusé');
      await famLoad();
      const first = name.split(' ')[0];
      famView = { v: 'add', done: { name, msg: `Bonjour ${first} ! Je t'ai créé un accès à Ava, l'IA de la maison.\n\nAdresse : ${location.origin}\nCourriel : ${email}\nMot de passe temporaire : je te le donne de vive voix. Change-le dans ton profil.\n\nTes conversations restent privées : personne d'autre ne peut les lire.` } };
    } catch (err) { famMsg = 'Le compte n\'a pas été créé : ' + err.message; }
    famBusy = false; famRender();
  }
  // Plan après la migration : écarts avec Open WebUI, remise en ordre, retour en arrière
  function famPlanG() {
    const g = fam.g, ops = g.plan || [], sv = (g.sauvegardes || [])[0];
    return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button><header class="fm-hero"><span class="kicker">En place</span><h1>Réglages par personne</h1>
        <p>Chaque membre a ses propres réglages, dans les limites de son âge. Les groupes de rôle servent seulement à l'accès aux préréglages de la famille et au filtre d'âge.</p></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}
      <h3>Écarts avec Open WebUI</h3>${ops.length ? `<p class="fm-help">${ops.length} réglage(s) ont été changés ailleurs (Administration). Remettre en ordre réapplique les réglages de « Ma famille ».</p>
        <button type="button" class="fm-ok" data-reparer="1">Remettre en ordre</button>` : '<p class="fm-help">Aucun : Open WebUI applique exactement les réglages de la famille.</p>'}
      ${sv ? `<h3>Retour en arrière</h3><p class="fm-help">Remet les groupes et les permissions comme avant la migration (sauvegarde ${esc(sv)}). Les années de naissance et les appareils restent enregistrés.</p>
        <button type="button" class="fm-danger" data-retour="${esc(sv)}">Revenir à l'état d'avant</button>` : ''}`;
  }
  // ---------- Appareils (étape 4) : personnels ou partagés ; NIP par profil ; révocation ----------
  const appId = () => { let id = get('ava-appareil-id'); if (!id) { id = 'ap-' + (crypto.randomUUID ? crypto.randomUUID() : Math.random().toString(36).slice(2) + Date.now().toString(36)); set('ava-appareil-id', id); } return id; };
  const TYPES_AP = [['cellulaire', 'Cellulaire'], ['tablette', 'Tablette'], ['ordinateur', 'Ordinateur'], ['tele', 'Télé'], ['autre', 'Autre']];
  function famAppareils() {
    const g = fam.g, admin = g.moi.admin, ici = appId(), aps = g.appareils || [], nom = (id) => (famM(id) || {}).nom || '?';
    const moiP = (g.membres || []).find((m) => m.id === g.moi.id) || {};
    const peutRev = (a) => admin || a.proprietaire === g.moi.id || (moiP.role === 'parent' && (!a.proprietaire || ['ado', 'enfant'].includes((famM(a.proprietaire) || {}).role)));
    const liste = aps.length ? aps.map((a) => `<div class="fm-tg"><span><b>${esc(a.nom)}${a.id === ici ? ' <em>(cet appareil)</em>' : ''}</b>
        <small>${(TYPES_AP.find((t) => t[0] === a.type) || ['', a.type])[1]} · ${a.proprietaire ? 'personnel de ' + esc(nom(a.proprietaire)) : 'partagé : ' + a.membres.map((x) => esc(nom(x))).join(', ') + ' · NIP par profil'}${a.revoque ? ' · <b>révoqué</b>' : ''}</small></span>
        ${!peutRev(a) ? '' : a.revoque ? `<button type="button" class="fm-danger fm-petit" data-oublier="${esc(a.id)}">Retirer de la liste</button>` : `<button type="button" class="fm-danger fm-petit" data-revoquer="${esc(a.id)}">Révoquer</button>`}</div>`).join('') : '<p class="fm-help">Aucun appareil enregistré.</p>';
    const deja = aps.find((a) => a.id === ici && !a.revoque);
    const choix = (g.membres || []).filter((m) => !m.suspendu && (admin || m.id === g.moi.id || ['ado', 'enfant'].includes(m.role)));
    const form = deja ? `<p class="fm-help">Cet appareil est enregistré : « ${esc(deja.nom)} ».${deja.proprietaire ? '' : ' Pour y ajouter un profil : Menu → Changer de profil.'}</p>` : `
      <form class="fm-form fm-ap" autocomplete="off"><h3>Enregistrer cet appareil</h3>
        <label>Son nom<input name="nom" required maxlength="60" placeholder="ex. Tablette du salon"></label>
        <label>Type<select name="type">${TYPES_AP.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select></label>
        <div class="fm-box"><label class="fm-tg"><span><b>Personnel</b><small>À une seule personne</small></span><input type="radio" name="usage" value="perso" checked></label>
          <label class="fm-tg"><span><b>Partagé</b><small>Plusieurs profils ; chacun ouvre le sien avec son NIP ; retour au choix des profils après 10 minutes</small></span><input type="radio" name="usage" value="partage"></label></div>
        <label>À qui (personnel) / qui l'utilise (partagé)</label>
        <div class="fm-box">${choix.map((m) => `<label class="fm-tg"><span><b>${esc(m.nom)}</b></span><input type="checkbox" name="m" value="${m.id}"${m.id === g.moi.id ? ' checked' : ''}></label>`).join('')}</div>
        <button type="submit" class="fm-ok">Enregistrer cet appareil</button></form>`;
    return `<button type="button" class="fm-back">${svg('chev')}Ma famille</button><header class="fm-hero"><span class="kicker">Étape 4</span><h1>Les appareils</h1>
        <p>Un appareil est personnel (une personne) ou partagé (plusieurs profils). Sur un appareil partagé, chacun ouvre son profil avec son NIP : un enfant n'ouvre pas le compte de son frère. Un appareil perdu se révoque ici ; Ava efface ses profils dès qu'il se reconnecte.</p></header>
      ${famMsg ? `<p class="fm-msg">${esc(famMsg)}</p>` : ''}<div class="fm-box">${liste}</div>${form}
      <p class="fm-note">Le NIP ne quitte jamais l'appareil : il protège la session de chaque profil, chiffrée sur l'appareil. Pour un appareil perdu, change aussi le mot de passe de la personne.</p>`;
  }
  async function famApSubmit(ev) {
    ev.preventDefault(); const f = ev.target, ms = [...f.querySelectorAll('input[name=m]:checked')].map((x) => x.value), partage = f.usage.value === 'partage';
    if (!partage && ms.length !== 1) { famMsg = 'Un appareil personnel appartient à une seule personne : coche un seul nom.'; return famRender(); }
    if (partage && !crypto.subtle) { famMsg = 'Un appareil partagé a besoin d\'une connexion sécurisée (adresse https ou localhost) pour chiffrer les profils.'; return famRender(); }
    const ap = { id: appId(), nom: f.nom.value.trim(), type: f.type.value, ...(partage ? { membres: ms, nip: true } : { proprietaire: ms[0] }) };
    await famDo('appareil-ajouter', { appareil: ap }, `« ${ap.nom} » est enregistré.` + (partage ? ' Ajoute maintenant les profils : Menu → Changer de profil.' : ''));
    if (partage && famPerso()) set('ava-partage', JSON.stringify({ id: ap.id, nom: ap.nom }));
  }

  // ---------- Appareil partagé : choix du profil, NIP, retour après 10 minutes ----------
  const PARTAGE = () => { try { return JSON.parse(get('ava-partage') || 'null'); } catch (e) { return null; } };
  const PROFILS = () => { try { return JSON.parse(get('ava-profils') || '{}'); } catch (e) { return {}; } };
  const PROFIL_INACTIF = 10 * 60 * 1000;
  const txtEnc = new TextEncoder(), txtDec = new TextDecoder();
  const b64 = (u) => btoa(String.fromCharCode(...new Uint8Array(u))), unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  async function nipCle(nip, sel) {
    const k = await crypto.subtle.importKey('raw', txtEnc.encode(nip), 'PBKDF2', false, ['deriveKey']);
    return crypto.subtle.deriveKey({ name: 'PBKDF2', salt: sel, iterations: 250000, hash: 'SHA-256' }, k, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }
  async function nipChiffrer(nip, texte) {
    const sel = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
    return { sel: b64(sel), iv: b64(iv), ct: b64(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await nipCle(nip, sel), txtEnc.encode(texte))) };
  }
  async function nipDechiffrer(nip, x) {
    return txtDec.decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: unb64(x.iv) }, await nipCle(nip, unb64(x.sel)), unb64(x.ct)));
  }
  let prState = { v: 'liste' };
  let verrou = false;
  async function partageVerrouiller() { // retour au choix des profils : la session courante quitte l'appareil (sa copie chiffrée reste)
    if (verrou) return; verrou = true;
    // signout efface le témoin de session du navigateur (sans Redis, le jeton chiffré reste valide pour le NIP)
    try { await nativeFetch('/api/v1/auths/signout', { method: 'POST', credentials: 'same-origin' }); } catch (e) {}
    set('token', null); set('ava-partage-actif', null);
    location.replace('/auth?ava=profils');
  }
  const appEffacer = () => ['ava-profils', 'ava-partage', 'ava-partage-actif', 'ava-appareil-id', 'ava-nip-essais'].forEach((k) => set(k, null));
  let prAutre = false;
  function partageCheck() {
    const p = PARTAGE(); if (!p || prAutre) return;
    const actif = Number(get('ava-partage-actif') || 0);
    if (get('token') && actif && Date.now() - actif > PROFIL_INACTIF) return partageVerrouiller();
    if (!get('token') || /[?&]ava=profils\b/.test(location.search)) openProfils();
  }
  if (PARTAGE()) {
    let dernier = 0;
    const vu = () => { const t = Date.now(); if (t - dernier > 15000) { dernier = t; if (get('token')) set('ava-partage-actif', String(t)); } };
    ['pointerdown', 'keydown', 'touchstart'].forEach((ev) => addEventListener(ev, vu, { capture: true, passive: true }));
    setInterval(() => { if (PARTAGE() && get('token') && Date.now() - Number(get('ava-partage-actif') || Date.now()) > PROFIL_INACTIF) partageVerrouiller(); }, 30000);
    if (get('token') && !get('ava-partage-actif')) set('ava-partage-actif', String(Date.now()));
  }
  function openProfils() {
    const p = PARTAGE(); if (!p) return;
    let el = document.getElementById('ava-profils');
    if (!el) { el = document.createElement('div'); el.id = 'ava-profils'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Choisir son profil'); document.body.appendChild(el); }
    if (el.classList.contains('show') && prState.rendu) return;
    el.classList.add('show'); profilsRender();
  }
  function profilsRender() {
    const el = document.getElementById('ava-profils'), p = PARTAGE(), prs = PROFILS(); if (!el || !p) return;
    prState.rendu = true;
    const msg = prState.msg ? `<p class="fm-msg" role="status">${esc(prState.msg)}</p>` : '';
    let corps;
    if (prState.v === 'nip') { const x = prs[prState.id] || {};
      corps = `<h1>${esc(x.nom || '')}</h1><form class="pr-nip" autocomplete="off"><label>Ton NIP<input name="nip" type="password" inputmode="numeric" pattern="[0-9]*" minlength="4" maxlength="8" required autofocus></label>
        <button type="submit" class="fm-ok">Ouvrir</button><button type="button" class="pr-retour">Choisir un autre profil</button></form>`;
    } else if (prState.v === 'ajout') {
      corps = `<h1>Ajouter mon profil</h1><p>Une seule fois sur cet appareil : ton courriel et ton mot de passe, puis un NIP de 4 à 8 chiffres pour les fois suivantes.</p>
        <form class="pr-ajout fm-form" autocomplete="off"><label>Courriel<input name="email" type="email" required></label><label>Mot de passe<input name="mdp" type="password" required autocomplete="current-password"></label>
        <label>Ton NIP (4 à 8 chiffres)<input name="nip" type="password" inputmode="numeric" pattern="[0-9]{4,8}" required></label><label>Encore une fois<input name="nip2" type="password" inputmode="numeric" pattern="[0-9]{4,8}" required></label>
        <button type="submit" class="fm-ok">Ajouter mon profil</button><button type="button" class="pr-retour">Annuler</button></form>`;
    } else {
      const ids = Object.keys(prs);
      corps = `<span class="kicker">${esc(p.nom)}</span><h1>Qui utilise Ava ?</h1>
        <div class="pr-grille">${ids.map((id, i) => `<button type="button" class="pr-profil" data-pr="${esc(id)}">${famAv({ name: prs[id].nom, role: 'user' }, i, true)}<b>${prenom(prs[id].nom)}</b></button>`).join('')}
        <button type="button" class="pr-profil pr-plus" data-pr-ajout="1"><span class="fm-av big">${svg('plus')}</span><b>Ajouter mon profil</b></button></div>
        <button type="button" class="pr-autre">Se connecter autrement</button>`;
    }
    el.innerHTML = `<div class="fm-wrap pr-wrap">${msg}${corps}</div>`;
    const q = (s) => el.querySelector(s);
    el.querySelectorAll('[data-pr]').forEach((b) => b.addEventListener('click', () => { prState = { v: 'nip', id: b.dataset.pr }; profilsRender(); }));
    q('[data-pr-ajout]')?.addEventListener('click', () => { prState = { v: 'ajout' }; profilsRender(); });
    el.querySelectorAll('.pr-retour').forEach((b) => b.addEventListener('click', () => { prState = { v: 'liste' }; profilsRender(); }));
    q('.pr-autre')?.addEventListener('click', () => { el.classList.remove('show'); prState = { v: 'liste' }; prAutre = true; if (/[?&]ava=profils\b/.test(location.search)) history.replaceState(history.state, '', location.pathname); });
    q('.pr-nip')?.addEventListener('submit', profilOuvrir);
    q('.pr-ajout')?.addEventListener('submit', profilAjouter);
    q('input')?.focus();
  }
  async function profilEntrer(token, p) { // vérifie l'accès (gardien : appareil, liste, suspension), puis ouvre la session
    const v = await famG('appareil-verifier', { appareil: p.id }, token);
    if (v.raison === 'appareil révoqué') { appEffacer(); throw new Error('Cet appareil a été révoqué par un parent : ses profils ont été effacés.'); }
    if (!v.ok) throw new Error(v.raison || 'accès refusé');
    await nativeFetch('/api/v1/auths/', { headers: { Authorization: 'Bearer ' + token } }); // le cookie de session suit le profil choisi
    set('token', token); set('ava-partage-actif', String(Date.now()));
    location.replace('/');
  }
  async function profilOuvrir(ev) {
    ev.preventDefault(); const p = PARTAGE(), prs = PROFILS(), x = prs[prState.id], nip = ev.target.nip.value;
    const essais = JSON.parse(get('ava-nip-essais') || '{}'), e = essais[prState.id] || { n: 0, t: 0 };
    if (e.n >= 5 && Date.now() - e.t < 5 * 60000) { prState.msg = 'Trop d\'essais : attends 5 minutes, ou demande à un parent.'; return profilsRender(); }
    let token;
    try { token = await nipDechiffrer(nip, x); } catch (err) {
      essais[prState.id] = { n: (e.n || 0) + 1, t: Date.now() }; set('ava-nip-essais', JSON.stringify(essais));
      prState.msg = 'NIP incorrect.'; return profilsRender(); }
    delete essais[prState.id]; set('ava-nip-essais', JSON.stringify(essais));
    try { await profilEntrer(token, p); } catch (err) {
      if (/session expirée/.test(err.message)) { delete prs[prState.id]; set('ava-profils', JSON.stringify(prs)); prState = { v: 'ajout', msg: 'Ta session a expiré : ajoute ton profil de nouveau.' }; }
      else prState = { v: 'liste', msg: err.message };
      if (!PARTAGE()) return profilsFin(err.message);
      profilsRender(); }
  }
  async function profilAjouter(ev) {
    ev.preventDefault(); const f = ev.target, p = PARTAGE();
    if (f.nip.value !== f.nip2.value) { prState.msg = 'Les deux NIP ne sont pas pareils.'; return profilsRender(); }
    try {
      const r = await nativeFetch('/api/v1/auths/signin', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: f.email.value.trim(), password: f.mdp.value }) });
      const j = await r.json().catch(() => ({})); if (!r.ok || !j.token) throw new Error('courriel ou mot de passe incorrect');
      const v = await famG('appareil-verifier', { appareil: p.id }, j.token);
      if (!v.ok) throw new Error(v.raison === 'pas sur la liste de cet appareil partagé' ? 'ton profil n\'est pas sur la liste de cet appareil : un parent peut l\'ajouter dans Ma famille → Les appareils' : v.raison);
      const prs = PROFILS(); prs[j.id] = { nom: j.name, ...(await nipChiffrer(f.nip.value, j.token)) }; set('ava-profils', JSON.stringify(prs));
      await profilEntrer(j.token, p);
    } catch (err) { if (!PARTAGE()) return profilsFin(err.message); prState.msg = err.message; profilsRender(); }
  }
  function profilsFin(msg) { // appareil révoqué : plus de grille, retour à la connexion habituelle
    const el = document.getElementById('ava-profils'); if (!el) return;
    el.innerHTML = `<div class="fm-wrap pr-wrap"><h1>Appareil révoqué</h1><p class="fm-msg" role="status">${esc(msg)}</p><button type="button" class="pr-autre">Se connecter</button></div>`;
    el.querySelector('.pr-autre').addEventListener('click', () => { el.classList.remove('show'); prAutre = true; history.replaceState(history.state, '', '/auth'); });
  }
  // Appareil révoqué : à la prochaine connexion, Ava efface ses profils et sa session (une fois par chargement)
  let appVerifie = false;
  async function appareilCheck() {
    if (appVerifie || !me || !get('ava-appareil-id')) return; appVerifie = true;
    try { const r = await famG('appareil-etat', { appareil: get('ava-appareil-id') });
      if (r && r.ok && r.revoque) { appEffacer();
        try { await nativeFetch('/api/v1/auths/signout', { method: 'POST', headers: { Authorization: 'Bearer ' + (get('token') || '') } }); } catch (e) {}
        set('token', null); location.replace('/auth'); } } catch (e) {}
  }
  async function famRender() {
    const el = document.getElementById('ava-family'); if (!el) return;
    if (!fam) { el.innerHTML = '<div class="fm-wrap"><p>Chargement…</p></div>';
      try { await famLoad(); } catch (e) { el.innerHTML = `<div class="fm-wrap"><button type="button" class="x" aria-label="Fermer">✕</button><p>Impossible de charger la famille : ${esc(e.message)}</p></div>`; el.querySelector('.x').addEventListener('click', closeFamily); return; } }
    if (famPerso() || !(me && me.role === 'admin')) return famRenderG(el);
    const u = famView.v === 'user' && fam.users.find((x) => x.id === famView.id);
    const uv = famView.v === 'voit' && fam.users.find((x) => x.id === famView.id);
    el.innerHTML = `<div class="fm-wrap"><button type="button" class="x" aria-label="Fermer">✕</button>${u ? famFiche(u) : uv ? famVoit(uv) : famView.v === 'plan' ? famPlan() : famView.v === 'add' ? famAdd() : famList()}</div>`;
    const q = (s) => el.querySelector(s);
    q('.x').addEventListener('click', closeFamily);
    q('[data-migrer]')?.addEventListener('click', (e) => { const b = e.currentTarget;
      if (!b.dataset.sure) { b.dataset.sure = '1'; b.textContent = 'Confirmer : sauvegarder, puis appliquer le plan'; return; }
      b.disabled = true; b.textContent = 'Sauvegarde et application…';
      famDo('migrer', {}, 'C\'est fait : chaque membre a maintenant ses propres réglages. Une sauvegarde complète a été faite avant ; le retour en arrière est dans « Réglages par personne ».'); });
    q('.fm-back')?.addEventListener('click', () => { famView = { v: 'list' }; famMsg = ''; famRender(); el.scrollTop = 0; });
    el.querySelectorAll('.fm-card').forEach((b) => b.addEventListener('click', () => { famView = { v: 'user', id: b.dataset.u }; famMsg = ''; famRender(); el.scrollTop = 0; }));
    q('.fm-add')?.addEventListener('click', () => { famView = { v: 'add' }; famMsg = ''; famRender(); el.scrollTop = 0; });
    q('.fm-plan')?.addEventListener('click', () => { famView = { v: 'plan' }; famMsg = ''; famRender(); el.scrollTop = 0; });
    q('[data-voit]')?.addEventListener('click', (e) => { famView = { v: 'voit', id: e.currentTarget.dataset.voit }; famMsg = ''; famRender(); el.scrollTop = 0; });
    el.querySelectorAll('[data-role]').forEach((b) => b.addEventListener('click', () => famSetRole(u, b.dataset.role)));
    el.querySelectorAll('.fm-sw[data-p]').forEach((b) => b.addEventListener('click', () => famToggle(u, FAM_PERMS[+b.dataset.p])));
    q('.fm-sw[data-work]')?.addEventListener('click', () => famWork(u));
    const act = q('[data-do]');
    if (act) act.addEventListener('click', async () => {
      const d = act.dataset.do;
      if (d === 'copy') { const t = q('.fm-text'); t.select(); try { await navigator.clipboard.writeText(t.value); act.textContent = 'Copié'; } catch (e) { document.execCommand('copy'); act.textContent = 'Copié'; } return; }
      if (!act.dataset.sure) { act.dataset.sure = '1'; act.textContent = d === 'suspend' ? `Confirmer : suspendre ${u.name.split(' ')[0]} (réversible)` : 'Confirmer la réactivation'; return; }
      await famRun(async () => { await fapi('/users/' + u.id + '/update', { method: 'POST', body: JSON.stringify({ role: d === 'suspend' ? 'pending' : 'user' }) }); },
        d === 'suspend' ? 'Accès suspendu. Rien n\'a été effacé.' : 'Accès réactivé.');
    });
    q('.fm-form')?.addEventListener('submit', famCreate);
  }
  function famVoitG(id) {
    const back = `<button type="button" class="fm-back">${svg('chev')}Ma famille</button>`, m = famM(id), F = window.AvaFamille;
    const v = m && F && famVoitLive(F, famPol(), id, true); if (!v) return back;
    return back + `<header class="fm-hero"><span class="kicker">Aperçu · ce que ${prenom(m.nom)} voit</span><h1>${esc(v.titre)}</h1>
      <p>La page que ${prenom(m.nom)} trouve dans son menu, sous « Ce que mes parents voient ». Ava la lui montre une fois, puis de nouveau quand les règles changent.</p></header>${famVoitHtml(v)}`;
  }
  function famRenderG(el) {
    const g = fam.g, v = famView.v;
    let corps;
    if (!g) corps = `<p class="fm-msg">Le gardien de la famille ne répond pas. Réessaie dans un instant${me && me.role === 'admin' ? ' ; s\'il n\'est pas installé, l\'interface l\'installe à ta prochaine visite' : ''}.</p>`;
    else if (!g.migre) corps = `<header class="fm-hero"><span class="kicker">Co-parent</span><h1>Ma famille</h1></header><p class="fm-msg">Pas encore : le parent administrateur doit d'abord appliquer le plan de la famille (réglages par personne).</p>`;
    else { const m = v === 'user' && famM(famView.id), h = v === 'hors' && (g.hors || []).find((x) => x.id === famView.id);
      corps = m ? famFicheG(m) : h ? famHorsG(h) : v === 'voit' ? famVoitG(famView.id) : v === 'plan' && g.moi.admin ? famPlanG() : v === 'add' ? famAddG() : v === 'appareils' ? famAppareils() : famListG(); }
    el.innerHTML = `<div class="fm-wrap"><button type="button" class="x" aria-label="Fermer">✕</button>${corps}</div>`;
    const q = (s) => el.querySelector(s), all = (s, fn) => el.querySelectorAll(s).forEach((b) => b.addEventListener('click', (e) => fn(e.currentTarget)));
    const aller = (vue) => { famView = vue; famMsg = ''; famRender(); el.scrollTop = 0; };
    const sur = (b, txt) => { if (b.dataset.sure) return true; b.dataset.sure = '1'; b.textContent = txt; return false; };
    q('.x').addEventListener('click', closeFamily);
    q('.fm-back')?.addEventListener('click', () => aller({ v: 'list' }));
    if (!g || !g.migre) return;
    const mid = famView.id;
    all('.fm-card[data-g]', (b) => aller({ v: 'user', id: b.dataset.g }));
    all('.fm-card[data-hors]', (b) => aller({ v: 'hors', id: b.dataset.hors }));
    all('[data-vue]', (b) => aller({ v: b.dataset.vue }));
    all('[data-voit]', (b) => aller({ v: 'voit', id: b.dataset.voit }));
    all('[data-vu]', (b) => famDo('signal-vu', { id: b.dataset.vu }, 'Noté. Le signal reste visible dans sa fiche pendant 90 jours.'));
    all('[data-fait]', (b) => famDo('demande-faite', { id: b.dataset.fait }, 'Demande marquée comme réglée.'));
    all('[data-pol]', (b) => famDo('politique', { alerteDanger: b.classList.contains('on') ? 'aucune' : 'signal-sans-contenu' },
      b.classList.contains('on') ? 'Signal désactivé. Les jeunes voient ce changement dans leur page « Ce que mes parents voient ».' : 'Signal de sécurité activé. Les jeunes en sont informés dans leur page.'));
    all('[data-rg]', (b) => { const r = b.dataset.rg; if (v === 'user' && famM(mid) && famM(mid).role === r) return;
      famDo('role', { membre: mid, role: r }, 'Rôle changé : ' + (FAM_SEG.find((x) => x[0] === r) || [, r])[1] + '. Ses réglages repartent des réglages par défaut de ce rôle.').then(() => { if (v === 'hors' && famM(mid)) { famView = { v: 'user', id: mid }; famRender(); } }); });
    all('[data-reg]', (b) => { const k = b.dataset.reg, on = b.classList.contains('on');
      famDo('reglages', { membre: mid, changements: { [k]: !on } }, (FAM_REG.find((x) => x[0] === k) || [, k === 'travail' ? 'Mode Travail' : 'Encadrement allégé'])[1] + (on ? ' : retiré.' : ' : permis.')); });
    all('[data-filtre]', (b) => famDo('reglages', { membre: mid, changements: { filtreWeb: b.dataset.filtre } }, 'Filtre de la recherche web : ' + b.textContent.toLowerCase() + '.'));
    q('.fm-naiss')?.addEventListener('submit', (e) => { e.preventDefault(); const a = e.target.annee.value.trim();
      famDo('naissance', { membre: mid, annee: a ? Number(a) : null }, a ? 'Année de naissance enregistrée.' : 'Année de naissance retirée.'); });
    all('[data-susp]', (b) => { const oui = b.dataset.susp === '1', n = prenom((famM(mid) || {}).nom);
      if (sur(b, oui ? `Confirmer : suspendre ${n} (réversible, rien n'est effacé)` : `Confirmer : réactiver ${n}`)) famDo('suspendre', { membre: mid, oui }, oui ? 'Accès suspendu. Rien n\'a été effacé.' : 'Accès réactivé.'); });
    all('[data-reparer]', () => famDo('reparer', {}, 'Remis en ordre : Open WebUI applique de nouveau les réglages de la famille.'));
    all('[data-retour]', (b) => { if (sur(b, 'Confirmer : revenir à l\'état d\'avant la migration')) famDo('retour', { sauvegarde: b.dataset.retour }, 'Retour fait : les groupes et les permissions sont comme avant la migration.').then(() => { famView = { v: 'list' }; famRender(); }); });
    all('[data-revoquer]', (b) => { if (sur(b, 'Confirmer')) famDo('appareil-revoquer', { appareil: b.dataset.revoquer }, 'Appareil révoqué : ses profils s\'effaceront dès qu\'il se reconnectera. Change aussi le mot de passe des personnes qui l\'utilisaient s\'il est perdu.'); });
    all('[data-oublier]', (b) => famDo('appareil-oublier', { appareil: b.dataset.oublier }, 'Appareil retiré de la liste.'));
    q('.fm-add-g')?.addEventListener('submit', famCreateG);
    q('.fm-ap')?.addEventListener('submit', famApSubmit);
    if (v === 'add' && famView.done) { const t = q('.fm-text'), c = q('[data-do="copy"]');
      c?.addEventListener('click', async () => { t.select(); try { await navigator.clipboard.writeText(t.value); } catch (e) { document.execCommand('copy'); } c.textContent = 'Copié'; }); }
  }
  async function famRun(fn, ok) {
    if (famBusy) return; famBusy = true;
    try { await fn(); await famLoad(); famMsg = ok; } catch (e) { famMsg = 'Ça n\'a pas fonctionné : ' + e.message; }
    famBusy = false; famRender();
  }
  async function famSetRole(u, key) {
    const to = FAM_ROLES.find((x) => x.key === key); if (!to || to.soon || famRole(u) === key) return;
    await famRun(async () => {
      const keep = [to.group, to.with].filter(Boolean);
      for (const r of FAM_ROLES) { const g = famGroup(r.group);
        if (g && !keep.includes(r.group) && (u.group_ids || []).includes(g.id)) await fapi('/groups/id/' + g.id + '/users/remove', { method: 'POST', body: JSON.stringify({ user_ids: [u.id] }) }); }
      for (const name of keep) { const g = famGroup(name); if (g && !(u.group_ids || []).includes(g.id)) await fapi('/groups/id/' + g.id + '/users/add', { method: 'POST', body: JSON.stringify({ user_ids: [u.id] }) }); }
    }, 'Rôle changé : ' + to.label + '.');
  }
  async function famWork(u) { // mode Travail d'un ado : groupe « Travail (ados) », créé au premier usage
    let g = famGroup(TRAVAIL_GROUP); const on = !!(g && (u.group_ids || []).includes(g.id));
    await famRun(async () => {
      if (!g) g = await fapi('/groups/create', { method: 'POST', body: JSON.stringify({ name: TRAVAIL_GROUP, description: 'Ados qui ont le mode Travail (choisi par le parent dans « Ma famille »)' }) });
      await fapi('/groups/id/' + g.id + '/users/' + (on ? 'remove' : 'add'), { method: 'POST', body: JSON.stringify({ user_ids: [u.id] }) });
    }, on ? 'Mode Travail retiré.' : 'Mode Travail activé : il apparaît à sa prochaine visite.');
  }
  async function famToggle(u, p) {
    const g = famGroup((FAM_ROLES.find((x) => x.key === famRole(u)) || {}).group || ''); if (!g) return;
    const next = !pget(g.permissions, p.k);
    await famRun(async () => {
      const full = await fapi('/groups/id/' + g.id);
      const perms = JSON.parse(JSON.stringify(full.permissions || {})); perms[p.k[0]] = { ...(perms[p.k[0]] || {}), [p.k[1]]: next };
      await fapi('/groups/id/' + g.id + '/update', { method: 'POST', body: JSON.stringify({ name: full.name, description: full.description || '', permissions: perms, data: full.data || {} }) });
    }, `${p.t} : ${next ? 'permis' : 'retiré'} pour le groupe ${g.name}.`);
    if (!next) { const e = famPerm(fam.users.find((x) => x.id === u.id) || u, p.k);
      if (e.on) { famMsg += ` Encore permis par : ${e.from.join(', ')}. Pour le retirer, il faut aussi le retirer là.`; famRender(); } }
  }
  async function famCreate(e) {
    e.preventDefault(); const f = e.target, role = FAM_ROLES.find((x) => x.key === f.role.value);
    const name = f.name.value.trim(), email = f.email.value.trim();
    famBusy = true; famMsg = ''; famRender();
    try {
      const nu = await fapi('/auths/add', { method: 'POST', body: JSON.stringify({ name, email, password: f.password.value, role: 'user' }) });
      if (nu && nu.id && role) for (const name of [role.group, role.with].filter(Boolean)) await fapi('/groups/id/' + famGroup(name).id + '/users/add', { method: 'POST', body: JSON.stringify({ user_ids: [nu.id] }) });
      await famLoad();
      const first = name.split(' ')[0];
      famView = { v: 'add', done: { name, msg: `Bonjour ${first} ! Je t'ai créé un accès à Ava, l'IA de la maison.\n\nAdresse : ${location.origin}\nCourriel : ${email}\nMot de passe temporaire : je te le donne de vive voix. Change-le dans ton profil.\n\nTes conversations restent privées : personne d'autre ne peut les lire.` } };
    } catch (err) { famMsg = 'Le compte n\'a pas été créé : ' + err.message; }
    famBusy = false; famRender();
  }
  function openFamily() {
    if (!me || (me.role !== 'admin' && !famCoparent())) return;
    let el = document.getElementById('ava-family');
    if (!el) { el = document.createElement('div'); el.id = 'ava-family'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Ma famille'); document.body.appendChild(el);
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeFamily(); }); }
    if (location.hash !== '#famille') history.replaceState(history.state, '', location.pathname + location.search + '#famille');
    if (!el.classList.contains('show')) { fam = null; famView = { v: 'list' }; famMsg = ''; }
    el.classList.add('show'); document.getElementById('ava-family-btn')?.classList.add('active');
    famRender();
  }
  function closeFamily() {
    const el = document.getElementById('ava-family'); if (!el || !el.classList.contains('show')) return;
    el.classList.remove('show'); document.getElementById('ava-family-btn')?.classList.remove('active');
    if (location.hash === '#famille') history.replaceState(history.state, '', location.pathname + location.search);
  }

  // =====================  « Ava t'explique » : vulgarisation des actions de code  =====================
  // Pour TOUT LE MONDE, peu importe l'âge (décision du propriétaire, 2026-12-16 : « on ne limite pas l'utilisateur, on l'encadre
  // et on l'accompagne »). En mode Code, après une réponse technique, une 2e demande au MÊME modèle (déjà chargé) traduit ce
  // qu'Ava vient de faire avec des images du quotidien. La réponse principale n'est jamais modifiée.
  // Profil : groupe « Enfants » → enfant, « Ados » → ado, sinon adulte (l'âge change les garde-fous, pas le droit de comprendre).
  // Ordinateur large : panneau à droite (#ava-ex) ; cellulaire et écrans étroits : carte repliable sous la réponse.
  // Adultes seulement : interrupteur « Toujours m'expliquer » (désactivé → bouton « Ava t'explique » à la demande).
  // Cache par message dans localStorage (ava-ex:<id>) ; maquette approuvée : branding/maquettes/ava-explique.html.
  const EX_LOADED = Date.now();
  // Modèle qui écrit l'explication : la BASE du préréglage (sans sa longue consigne ni ses bases de documentation :
  // 7 s au lieu de 13 à 16 s mesurés le 2026-12-16). Mêmes poids que le modèle déjà chargé : rien de plus en mémoire vidéo.
  const exModelFor = (id) => { const b = (modelMap && modelMap[id] && modelMap[id].base) || id; return EX_RAW[b] || b; };
  const EX_LEVELS = [['simple', 'Plus simple'], ['normal', 'Juste bien'], ['precis', 'Plus précis']];
  const EX_TECH = /\b(api|backend|frontend|serveur|server|base de donn|database|sql|git|github|terminal|commande|script|fonction|function|variable|json|http|https|cl[ée]s?|token|jeton|npm|pip|python|javascript|html|css|node|framework|librairie|biblioth[èe]que|package|d[ée]ploie|deploy|docker|compil|bug|erreur|error|boucle|loop|classe|class|requ[êe]te|request|\.env|port|localhost|url)\b/gi;
  let exProfil = null, exGroups = [], exProfilLoading = false, exChat = { id: null, data: null, at: 0, busy: false }, exFocus = null;
  const exBusy = {};
  const exPanelMode = () => innerWidth >= 1180;
  const exAuto = () => exProfilNow() !== 'adulte' || get('ava-explique') !== 'off';
  const exLevel = () => get('ava-explique-niveau') || 'normal';
  function exProfilNow() {
    if (me && me.role === 'admin' && ['enfant', 'ado', 'adulte'].includes(get('ava-explique-profil'))) return get('ava-explique-profil'); // essais de l'admin
    return exProfil || 'adulte';
  }
  // Une seule requête à la fois : les appels simultanés attendent la même réponse (sinon la visite guidée lisait un profil vide
  // et montrait la version adulte à un enfant, 2026-12-20). En cas d'échec, le profil reste inconnu et on réessaiera.
  let exProfilP = null;
  function exLoadProfil() {
    if (exProfil || !get('token')) return Promise.resolve();
    if (exProfilP) return exProfilP;
    exProfilLoading = true;
    exProfilP = (async () => {
      try {
        const r = await fetch('/api/v1/users/groups', { headers: { Authorization: 'Bearer ' + get('token') } });
        if (r.ok) { const names = (await r.json()).map((g) => g.name);
          exGroups = names; exProfil = names.includes('Enfants') ? 'enfant' : names.includes('Ados') ? 'ado' : 'adulte'; }
      } catch (e) {}
      exProfilLoading = false; exProfilP = null;
    })();
    return exProfilP;
  }
  const exStrip = (s) => String(s || '').replace(/<details[^>]*type="reasoning"[\s\S]*?<\/details>/g, '').replace(/<think>[\s\S]*?<\/think>/g, '').trim();
  const exIsTech = (txt) => /```|`[^`]+`/.test(txt) || ((txt.match(EX_TECH) || []).length >= 2);
  const exKey = (id) => 'ava-ex:' + id;
  function exCached(id) { try { const v = JSON.parse(get(exKey(id)) || 'null'); return v && v.niveau === exLevel() && v.profil === exProfilNow() ? v : null; } catch (e) { return null; } }
  function exStore(id, v) {
    set(exKey(id), JSON.stringify(v));
    try { // garde les 150 plus récentes
      const keys = Object.keys(localStorage).filter((k) => k.startsWith('ava-ex:'));
      if (keys.length > 150) keys.map((k) => [k, (JSON.parse(localStorage.getItem(k)) || {}).at || 0]).sort((a, b) => a[1] - b[1]).slice(0, keys.length - 150).forEach(([k]) => localStorage.removeItem(k));
    } catch (e) {}
  }
  function exPrompt(question, answer, profil, niveau) {
    const qui = {
      enfant: "un enfant d'environ 7 à 11 ans. Phrases très courtes, mots simples, ton joyeux et encourageant, une ou deux émojis au plus. Ne parle jamais de vraies clés, de mots de passe ou d'argent comme s'il pouvait les gérer seul : si la réponse demande une clé, un mot de passe, un compte, une carte ou une information personnelle, dis-lui gentiment que cette étape se fait avec un parent.",
      ado: "un ou une adolescente. Ton direct et respectueux, jamais infantilisant. Garde l'image du quotidien, puis donne le vrai fonctionnement technique.",
      adulte: "un adulte qui n'est pas programmeur. Ne suppose aucune connaissance technique, mais ne l'infantilise pas.",
    }[profil];
    const dose = { simple: 'Fais encore plus simple et plus court que d\'habitude (2 paragraphes très courts).', normal: '2 à 4 paragraphes courts.', precis: '3 à 5 paragraphes ; ajoute plus de détails techniques précis.' }[niveau];
    const sections = ['[IMAGE] : explique ce que tu viens de faire ou de proposer, à la première personne (« J\'ai… », « Je te propose… »), avec UNE image du quotidien suivie d\'un bout à l\'autre (ex. : l\'app est une maison, une API est le chemin entre deux maisons, une clé ouvre la porte, le backend est l\'arrière-boutique, une base de données est un classeur, une fonction est une recette). Mets en **gras** seulement les vrais termes techniques (2 à 4 au plus), jamais les mots ordinaires. Phrases naturelles, sans répéter le même mot. ' + dose,
      '[REFLEXE] : une seule phrase de sécurité ou de bonne pratique liée à cette réponse (secret, mot de passe, sauvegarde, prudence). Écris « aucun » s\'il n\'y en a pas.',
      '[MOTS] : 2 à 6 termes techniques de la réponse, séparés par des virgules.'];
    if (profil === 'ado' || niveau === 'precis') sections.push('[POURVRAI] : 1 à 3 phrases sur le vrai fonctionnement technique, avec les vrais termes.');
    if (profil !== 'adulte') sections.push('[MISSION] : un petit défi concret, faisable tout de suite, pour essayer ou aller plus loin.' +
      (profil === 'enfant' ? ' Il se fait avec Ava, sur papier ou avec un parent : jamais aller sur un site Internet, créer un compte, chercher ou utiliser une clé ou un mot de passe.' : ''));
    return 'Tu es Ava. Tu ne réponds PAS à la question ci-dessous : tu expliques ta propre réponse, déjà donnée, à ' + qui +
      ' But : que la personne comprenne ce que tu as fait et pourquoi, sans gêne et sans jargon. Écris dans la langue de sa question (français québécois ou anglais canadien), au « tu ». Pas de formule d\'introduction, pas de conclusion, pas de code.\n\n' +
      'Réponds EXACTEMENT avec ces sections, chacune commençant par sa balise sur sa propre ligne :\n' + sections.join('\n') +
      '\n\n--- Question de la personne ---\n' + question.slice(0, 1500) + '\n\n--- Ta réponse (à expliquer) ---\n' + answer.slice(0, 6000);
  }
  function exParse(txt) {
    const out = {}; let cur = 'IMAGE';
    exStrip(txt).split('\n').forEach((line) => {
      const m = line.match(/^\s*(?:#+\s*)?\**\[?(IMAGE|REFLEXE|RÉFLEXE|MOTS|POURVRAI|POUR VRAI|MISSION)\]?\**\s*:?\s*(.*)$/i);
      if (m) { cur = m[1].toUpperCase().replace('É', 'E').replace(' ', ''); line = m[2]; }
      out[cur] = ((out[cur] || '') + '\n' + line).trim();
    });
    if (out.REFLEXE && /^aucun\.?$/i.test(out.REFLEXE)) delete out.REFLEXE;
    return out;
  }
  const exMd = (s) => esc(s).replace(/\*\*([^*]+)\*\*/g, '<b class="term">$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
  const exParas = (s) => String(s || '').split(/\n{1,}/).map((p) => p.trim()).filter(Boolean).map((p) => `<p>${exMd(p.replace(/^[-•]\s*/, ''))}</p>`).join('');
  function exBodyHtml(v) {
    if (!v) return '';
    if (v.loading) return '<p class="ex-wait">Ava prépare son explication…</p>';
    if (v.error) return `<p class="ex-wait">Explication impossible pour l'instant.</p><button class="ex-retry" type="button">Réessayer</button>`;
    const d = v.data, mots = (d.MOTS || '').split(/[,;\n]/).map((x) => x.replace(/[*`.]/g, '').trim()).filter(Boolean).slice(0, 6);
    return `<h4>En image</h4>${exParas(d.IMAGE)}` +
      (d.POURVRAI ? `<div class="ex-tech"><b>Pour vrai :</b> ${exMd(d.POURVRAI)}</div>` : '') +
      (d.REFLEXE ? `<div class="ex-reflex"><span class="ex-lbl">Le bon réflexe</span>${exMd(d.REFLEXE)}</div>` : '') +
      (mots.length ? `<h4>${exProfilNow() === 'enfant' ? 'Ce que tu as appris' : 'Mots de cette conversation'}</h4><div class="ex-chips">${mots.map((m) => `<span>${esc(m)}</span>`).join('')}</div>` : '') +
      (d.MISSION ? `<div class="ex-mission"><b>${exProfilNow() === 'enfant' ? 'Prochaine mission :' : 'Défi :'}</b> ${exMd(d.MISSION)}</div>` : '');
  }
  function exFootHtml(v) {
    const lv = exLevel(), adult = exProfilNow() === 'adulte';
    return `<div class="ex-seg" role="group" aria-label="Niveau d'explication">${EX_LEVELS.map(([k, l]) => `<button type="button" data-lv="${k}" class="${k === lv ? 'on' : ''}">${l}</button>`).join('')}</div>` +
      `<div class="ex-meta">${adult ? `<label class="ex-tog"><input type="checkbox" ${exAuto() ? 'checked' : ''}><span class="sw"></span>Toujours m'expliquer</label>` : '<span></span>'}` +
      `<small>${v && v.secs ? 'Sur ce PC · ' + v.secs + ' s' : 'Sur ce PC'}</small></div>`;
  }
  async function exGenerate(id, force) {
    const m = exChat.data && exChat.data.history.messages[id]; if (!m || exBusy[id]) return;
    if (!force && exCached(id)) return;
    const parent = m.parentId && exChat.data.history.messages[m.parentId];
    exBusy[id] = { loading: true }; exRender();
    const t0 = Date.now(), ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 150000);
    try {
      const r = await fetch('/api/chat/completions', { method: 'POST', signal: ctl.signal, headers: { Authorization: 'Bearer ' + get('token'), 'Content-Type': 'application/json' },
        body: JSON.stringify({ model: exModelFor(m.model || (exChat.data.models || [])[0]), stream: false, params: { think: false },
          messages: [{ role: 'user', content: exPrompt(parent ? String(parent.content || '') : '', exStrip(m.content), exProfilNow(), exLevel()) }] }) });
      if (!r.ok) throw new Error(r.status);
      const j = await r.json(), txt = j && j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content;
      const data = exParse(txt || ''); if (!data.IMAGE) throw new Error('vide');
      exStore(id, { profil: exProfilNow(), niveau: exLevel(), data, secs: Math.max(1, Math.round((Date.now() - t0) / 1000)), at: Date.now() });
      delete exBusy[id];
    } catch (e) { exBusy[id] = { error: true }; }
    clearTimeout(to); exRender();
  }
  const exState = (id) => exBusy[id] || exCached(id);
  function exBind(root, id) {
    root.querySelectorAll('[data-lv]').forEach((b) => b.onclick = () => { set('ava-explique-niveau', b.dataset.lv === 'normal' ? null : b.dataset.lv); exGenerate(id); exRender(); });
    const tog = root.querySelector('.ex-tog input'); if (tog) tog.onchange = () => { set('ava-explique', tog.checked ? null : 'off'); if (tog.checked) exGenerate(id); exRender(); };
    const rt = root.querySelector('.ex-retry'); if (rt) rt.onclick = () => { delete exBusy[id]; exGenerate(id, true); };
  }
  function exRender() {
    const chatId = location.pathname.startsWith('/c/') ? location.pathname.slice(3) : null;
    const on = !!(chatId && exChat.id === chatId && exChat.data);
    const ids = on ? exTechIds() : [];
    const panel = exPanelMode();
    // Panneau (ordinateur large)
    let pn = document.getElementById('ava-ex');
    const focus = ids.includes(exFocus) ? exFocus : ids[ids.length - 1];
    const closed = sessionStorage.getItem('ava-ex-closed:' + chatId) === '1';
    const st = focus && exState(focus);
    const show = panel && on && focus && st && !closed;
    doc.classList.toggle('ava-ex-open', !!show);
    if (show) {
      if (!pn) { pn = document.createElement('aside'); pn.id = 'ava-ex'; pn.setAttribute('aria-label', 'Ava t\'explique'); document.body.appendChild(pn); }
      const key = [focus, JSON.stringify(st), exLevel(), exAuto(), exProfilNow()].join('|');
      if (pn.dataset.key !== key) { pn.dataset.key = key;
        pn.innerHTML = `<div class="ex-head">${avaIcon()}<div><b>Ava t'explique</b><small>Ce que je viens de faire, en mots simples</small></div><button class="ex-x" type="button" aria-label="Fermer">✕</button></div>` +
          `<div class="ex-body">${exBodyHtml(st)}</div><div class="ex-foot">${exFootHtml(st)}</div>`;
        pn.querySelector('.ex-x').onclick = () => { sessionStorage.setItem('ava-ex-closed:' + chatId, '1'); exRender(); };
        exBind(pn, focus);
      }
    } else if (pn) pn.remove();
    // Sous chaque réponse technique : pastille (panneau) ou carte repliable (cellulaire)
    document.querySelectorAll('.ava-ex-slot').forEach((el) => { if (!ids.includes(el.dataset.id)) el.remove(); });
    ids.forEach((id) => {
      const host = document.querySelector('#message-' + CSS.escape(id) + ' #response-content-container'); if (!host) return;
      let slot = host.parentElement.querySelector(':scope > .ava-ex-slot');
      if (!slot) { slot = document.createElement('div'); slot.className = 'ava-ex-slot'; slot.dataset.id = id; host.after(slot); }
      const s = exState(id), key = [panel, JSON.stringify(s), exLevel(), exAuto(), id === focus && show].join('|');
      if (slot.dataset.key === key) return; slot.dataset.key = key;
      if (!s) { slot.innerHTML = `<button type="button" class="ava-ex-chip">${avaIcon()}Ava t'explique</button>`; slot.querySelector('button').onclick = () => { exFocus = id; sessionStorage.removeItem('ava-ex-closed:' + chatId); exGenerate(id, true); }; return; }
      if (panel) {
        slot.innerHTML = `<button type="button" class="ava-ex-chip${id === focus && show ? ' on' : ''}"><span class="dot"></span>Ava t'explique${id === focus && show ? ' — à droite' : ''}</button>`;
        slot.querySelector('button').onclick = () => { exFocus = id; sessionStorage.removeItem('ava-ex-closed:' + chatId); exRender(); };
      } else {
        const open = slot.querySelector('details') ? slot.querySelector('details').open : true;
        slot.innerHTML = `<details class="ava-ex-card"${open ? ' open' : ''}><summary>${avaIcon()}Ava t'explique<em>${open ? 'replier' : 'ouvrir'}</em></summary><div class="ex-body">${exBodyHtml(s)}</div><div class="ex-foot">${exFootHtml(s)}</div></details>`;
        const d = slot.querySelector('details'); d.ontoggle = () => { d.querySelector('summary em').textContent = d.open ? 'replier' : 'ouvrir'; };
        exBind(slot, id);
      }
    });
  }
  // Réponses à expliquer : messages d'Ava terminés, techniques, dans une conversation du mode Code
  function exTechIds() {
    const d = exChat.data; if (!d || !d.history) return [];
    const model = (d.models || [])[0] || '';
    if (!/code/i.test(model)) return [];
    const ids = []; let id = d.history.currentId;
    while (id) { const m = d.history.messages[id]; if (!m) break; if (m.role === 'assistant' && m.done !== false && m.content && exIsTech(exStrip(m.content))) ids.unshift(id); id = m.parentId; }
    return ids;
  }
  async function exLoadChat(chatId) {
    if (exChat.busy) return; exChat.busy = true;
    try {
      const r = await fetch('/api/v1/chats/' + chatId, { headers: { Authorization: 'Bearer ' + get('token') } });
      if (r.ok) { const j = await r.json(); exChat = { id: chatId, data: j.chat, at: Date.now(), busy: false, sig: exChat.sig }; }
    } catch (e) {}
    exChat.busy = false;
    // Génère automatiquement pour les réponses terminées pendant cette visite (jamais pour l'historique ancien)
    if (exAuto()) exTechIds().forEach((id) => { const m = exChat.data.history.messages[id]; if (m.timestamp * 1000 > EX_LOADED - 30000 && !exCached(id)) exGenerate(id); });
    exRender();
  }
  // Diagnostic (lecture seule) pour les tests : état courant d'« Ava t'explique »
  window.__avaEx = () => ({ me: !!me, profil: exProfilNow(), chat: exChat.id, loaded: !!exChat.data, models: exChat.data && exChat.data.models, ids: exTechIds(), busy: { ...exBusy }, auto: exAuto(), panel: exPanelMode() });
  function avaExplique() {
    if (!me) return;
    exLoadProfil();
    const chatId = location.pathname.startsWith('/c/') ? location.pathname.slice(3) : null;
    if (!chatId) { exChat = { id: null, data: null, at: 0, busy: false }; exRender(); return; }
    // Signature DOM : dernier message et présence du bouton d'arrêt (génération en cours)
    const msgs = document.querySelectorAll('#messages-container [id^="message-"]');
    const last = msgs.length ? msgs[msgs.length - 1] : null;
    const generating = !!document.querySelector('#stop-response-button, button[aria-label="Stop"], button[aria-label="Arrêter"]');
    const sig = [chatId, msgs.length, last && last.id, generating, last && (last.textContent || '').length].join('|');
    if (exChat.id !== chatId || (sig !== exChat.sig && !generating)) { exChat.sig = sig; if (exChat.id !== chatId) exChat = { id: null, data: null, at: 0, busy: false, sig }; clearTimeout(exChat.timer); exChat.timer = setTimeout(() => exLoadChat(chatId), exChat.id === chatId ? 1200 : 200); }
    else exRender();
  }

  // ---------- Mode Travail et import de souvenirs ----------
  // Travail = un dossier « Travail » propre à chaque personne (créé au premier clic) : sa consigne, ses fichiers et SA mémoire.
  // Mémoire d'Open WebUI : un souvenir rattaché au dossier n'est vu que dans ce dossier ; les modes Ava, Web et Code ne le voient
  // jamais. Adultes : par défaut. Ados : si le parent l'active (groupe « Travail (ados) », dans « Ma famille »). Enfants : non.
  const TRAVAIL_GROUP = 'Travail (ados)';
  const TRAVAIL_PROMPT = 'Mode Travail : tu aides la personne dans son travail (courriels et textes professionnels, plans de projet, ' +
    'synthèses, préparation de réunions, tableurs, recherche d\'emploi). Ton professionnel, clair et concis. Les souvenirs de ce dossier ' +
    'sont ses souvenirs de travail : sers-t\'en, et quand tu retiens quelque chose de son travail, garde-le dans ce dossier. ' +
    'Les informations de son travail restent ici : ne les mélange pas à sa vie personnelle et ne les répète jamais ailleurs.';
  let workId = null, workBusy = false;
  // Mode Travail = l'accueil avec ?ava=travail (plus la page de dossier brute d'Open WebUI : R5 et M1 de l'audit)
  function isTravailUrl(u) { return (u.pathname === '/' && u.searchParams.get('ava') === 'travail') || (!!workId && u.pathname === '/folders/' + workId); }
  const travailParam = () => location.pathname === '/' && new URLSearchParams(location.search).get('ava') === 'travail';
  // Strict : il faut connaître la personne et son profil (sinon un ado verrait Travail pendant le chargement)
  function inTravail() { return travailParam() && !!me && (me.role === 'admin' || exProfil !== null) && canTravail(); }
  async function travailReady() {
    for (let i = 0; i < 40 && (!me || (me.role !== 'admin' && exProfil === null)); i++) {
      if (!me) loadMe(); else exLoadProfil();
      await new Promise((r) => setTimeout(r, 100));
    }
    return inTravail();
  }
  const canTravail = () => !!(me && (me.role === 'admin' || (exProfil === 'adulte') || (exProfil === 'ado' && exGroups.includes(TRAVAIL_GROUP))));
  const canImport = () => !!(me && (me.role === 'admin' || exProfil === 'adulte'));
  async function workFolder(create) {
    if (workId) return workId;
    const list = await fapi('/folders/');
    for (const f of (list || []).filter((x) => /^travail$/i.test((x.name || '').trim()))) {
      const d = await fapi('/folders/' + f.id).catch(() => null);
      if (d && d.data && d.data.ava === 'travail') { workId = f.id; return workId; }
    }
    if (!create) return null;
    const own = (list || []).find((x) => /^travail$/i.test((x.name || '').trim()));
    if (own) { // un dossier « Travail » existe déjà : on le garde, on y ajoute seulement le repère (et la consigne s'il n'en a pas)
      const d = await fapi('/folders/' + own.id);
      const data = { ...(d.data || {}), ava: 'travail' }; if (!data.system_prompt) data.system_prompt = TRAVAIL_PROMPT;
      await fapi('/folders/' + own.id + '/update', { method: 'POST', body: JSON.stringify({ data }) });
      workId = own.id; return workId;
    }
    const nf = await fapi('/folders/', { method: 'POST', body: JSON.stringify({ name: 'Travail', data: { ava: 'travail', system_prompt: TRAVAIL_PROMPT } }) });
    workId = nf && nf.id; return workId;
  }
  async function openTravail() {
    if (workBusy) return; workBusy = true;
    try { const id = await workFolder(true); if (id) location.replace('/folders/' + id); }
    catch (e) { history.replaceState(null, '', '/'); alertAva('Le mode Travail n\'a pas pu s\'ouvrir : ' + e.message); }
    workBusy = false;
  }
  function alertAva(msg) { const p = document.createElement('div'); p.className = 'ava-toast'; p.setAttribute('role', 'status'); p.textContent = msg; document.body.appendChild(p); setTimeout(() => p.remove(), 6000); }
  // Liens d'entrée : /?ava=travail et /?ava=importer (fonctionnent depuis le rail, le tiroir, les Réglages et l'accueil)
  let workLooked = false;
  function avaWork() {
    if (me) { doc.classList.toggle('ava-can-work', canTravail()); if (canTravail() && !workId && !workLooked) { workLooked = true; workFolder(false).then(() => { if (inTravail()) loadWorkChats(true); }).catch(() => {}); } }
    doc.classList.toggle('ava-travail', inTravail());
    // L'ancienne entrée (page du dossier Travail) ramène au mode Travail de l'accueil ; #dossier garde la page brute
    if (workId && location.pathname === '/folders/' + workId && location.hash !== '#dossier') { location.replace('/?ava=travail'); return; }
    if (!me || location.pathname !== '/') return;
    const a = new URL(location.href).searchParams.get('ava');
    if (!a) return;
    if (exProfil === null && me.role !== 'admin') { const p = exLoadProfil(); if (p && p.then) p.then(() => setTimeout(avaWork, 120)); return; }
    if (a === 'travail') {
      if (!canTravail()) { history.replaceState(null, '', '/'); return; }
      if (!workId && !workBusy) { workBusy = true; workFolder(true).then(() => loadWorkChats(true)).catch(() => {}).finally(() => { workBusy = false; }); }
      else if (workId) loadWorkChats(false);
    }
    else if (a === 'importer') { history.replaceState(null, '', '/'); if (canImport()) openImport(); }
  }

  // Import : la personne demande à son autre IA la liste de ses souvenirs, colle la réponse, vérifie chaque ligne, puis enregistre.
  const IMP_PROMPT = 'Je passe à une autre assistante IA et je veux qu\'elle me connaisse aussi bien que toi. Fais la liste de tout ce ' +
    'que tu sais de moi et que tu as retenu : mémoire, préférences, projets en cours, contexte de vie et de travail.\n' +
    'Réponds en français, en texte brut, avec exactement ce format :\n\nSOUVENIRS\n- [Perso] un fait par ligne, court et compréhensible seul\n' +
    '- [Travail] un fait de travail par ligne\n\nPRÉFÉRENCES\n- une préférence par ligne sur ta façon de me répondre (ton, longueur, langue, format)\n\n' +
    'N\'inclus jamais de mot de passe, de clé, de numéro de carte, de numéro d\'assurance sociale ni d\'adresse complète.';
  const IMP_SECRET = [
    [/mot de passe|password|\bmdp\b|passcode|\bnip\b|\bpin\b/i, 'mot de passe ou NIP'],
    [/(?:\d[ -]?){13,19}/, 'numéro de carte ?'],
    [/\b\d{3}[ -]?\d{3}[ -]?\d{3}\b/, 'numéro d\'assurance sociale ?'],
    [/\b(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[abp]-[A-Za-z0-9-]{10,})|\b[A-Za-z0-9_\-]{32,}\b/, 'clé ou jeton'],
    [/\b(clé|cle|token|jeton|api key|secret)\b/i, 'clé ou secret'],
    [/\b\d{1,5},?\s+(rue|av\.?|avenue|boul\.?|boulevard|chemin|rang|place|street|road)\b/i, 'adresse complète'],
  ];
  let imp = null;
  function impParse(txt) {
    const out = { mem: [], pref: [] }; let sec = 'mem';
    for (let raw of String(txt || '').split(/\r?\n/)) {
      const line = raw.trim(); if (!line) continue;
      if (/^#*\s*\**\s*souvenirs?\b/i.test(line)) { sec = 'mem'; continue; }
      if (/^#*\s*\**\s*pr[ée]f[ée]rences?\b/i.test(line)) { sec = 'pref'; continue; }
      const m = line.match(/^(?:[-*•‣]|\d+[.)])\s*(.+)$/); if (!m) continue;
      let t = m[1].replace(/\*\*/g, '').trim(), dest = (imp && imp.dest) || 'perso';
      const tag = t.match(/^\[(perso|travail|work|personal)\]\s*/i);
      if (tag) { dest = /travail|work/i.test(tag[1]) ? 'travail' : 'perso'; t = t.slice(tag[0].length).trim(); }
      if (t.length < 3) continue;
      const flag = (IMP_SECRET.find(([re]) => re.test(t)) || [])[1] || '';
      out[sec].push({ t: t.slice(0, 500), dest, on: !flag, flag });
    }
    return out;
  }
  function impHtml() {
    const work = canTravail();
    if (imp.done) return `<header class="fm-hero"><span class="kicker">C'est fait</span><h1>Ava te connaît mieux</h1></header>
      <p class="fm-help">${esc(imp.done)}</p><p class="fm-help">Tu peux tout revoir, modifier ou effacer dans <b>Réglages → Personnalisation → Mémoire</b>.</p>
      <button type="button" class="fm-ok" data-do="close">Fermer</button>`;
    if (!imp.items) return `<header class="fm-hero"><span class="kicker">Mes souvenirs</span><h1>${imp.dest === 'travail' ? 'Importer des souvenirs de travail' : 'Importer mes souvenirs d\'une autre IA'}</h1></header>
      <p class="fm-help">ChatGPT, Claude, Gemini ou Copilot te connaissent déjà ? En deux minutes, Ava peut repartir de là. Rien ne quitte la maison : tu colles le texte ici, et c'est tout.</p>
      <h3>1. Demande-le à ton autre IA</h3><p class="fm-help">Copie ce message et envoie-le dans une conversation avec ton autre IA.</p>
      <textarea class="fm-text" readonly rows="7" aria-label="Message à copier pour ton autre IA">${esc(IMP_PROMPT)}</textarea><button type="button" class="fm-ok" data-do="copy">Copier le message</button>
      <h3>2. Colle sa réponse ici</h3><textarea class="fm-text imp-in" rows="9" aria-label="Réponse de ton autre IA" placeholder="Colle ici la réponse complète de ton autre IA">${esc(imp.raw || '')}</textarea>
      ${imp.msg ? `<p class="fm-msg">${esc(imp.msg)}</p>` : ''}<button type="button" class="fm-ok" data-do="parse">Voir ce qu'Ava va retenir</button>`;
    const row = (x, n, k) => `<div class="imp-row${x.on ? '' : ' off'}"><input type="checkbox" data-k="${k}" data-n="${n}" aria-label="Garder"${x.on ? ' checked' : ''}>
      <input type="text" class="imp-t" data-k="${k}" data-n="${n}" value="${esc(x.t)}" aria-label="Texte du souvenir">
      ${k === 'mem' && work ? `<select data-k="${k}" data-n="${n}" aria-label="Où le garder"><option value="perso"${x.dest === 'perso' ? ' selected' : ''}>Perso</option><option value="travail"${x.dest === 'travail' ? ' selected' : ''}>Travail</option></select>` : ''}
      ${x.flag ? `<small class="imp-flag">À vérifier : ${esc(x.flag)}. Décoché par prudence.</small>` : ''}</div>`;
    const it = imp.items, nm = it.mem.filter((x) => x.on).length, np = it.pref.filter((x) => x.on).length;
    return `<header class="fm-hero"><span class="kicker">3. Vérifie</span><h1>Ce qu'Ava va retenir</h1></header>
      <p class="fm-help">Décoche ce que tu ne veux pas garder et corrige au besoin. Ce qui ressemble à un secret est décoché d'office : un mot de passe ou une clé n'a pas sa place dans une mémoire.${work ? ' <b>Travail</b> : seulement dans ton mode Travail, jamais ailleurs.' : ''}</p>
      <h3>Souvenirs (${it.mem.length})</h3><div class="imp-list">${it.mem.map((x, n) => row(x, n, 'mem')).join('') || '<p class="fm-help">Aucun souvenir trouvé.</p>'}</div>
      ${it.pref.length ? `<h3>Façon de me répondre (${it.pref.length})</h3><p class="fm-help">Ava en tiendra compte dans toutes tes conversations.</p><div class="imp-list">${it.pref.map((x, n) => row(x, n, 'pref')).join('')}</div>` : ''}
      ${imp.msg ? `<p class="fm-msg">${esc(imp.msg)}</p>` : ''}
      <div class="imp-acts"><button type="button" class="fm-back-btn" data-do="back">Recommencer</button>
      <button type="button" class="fm-ok" data-do="save"${(nm + np) && !imp.busy ? '' : ' disabled'}>${imp.busy ? 'Enregistrement…' : `Enregistrer ${nm} souvenir${nm > 1 ? 's' : ''}${np ? ` et ${np} préférence${np > 1 ? 's' : ''}` : ''}`}</button></div>`;
  }
  function impRender() {
    const el = document.getElementById('ava-import'); if (!el || !imp) return;
    el.innerHTML = `<div class="fm-wrap"><button type="button" class="x" aria-label="Fermer">✕</button>${impHtml()}</div>`;
    const q = (s) => el.querySelector(s);
    q('.x').addEventListener('click', closeImport);
    el.querySelectorAll('[data-do]').forEach((b) => b.addEventListener('click', async () => {
      const d = b.dataset.do;
      if (d === 'close') return closeImport();
      if (d === 'copy') { try { await navigator.clipboard.writeText(IMP_PROMPT); } catch (e) { const t = q('.fm-text'); t.select(); document.execCommand('copy'); } b.textContent = 'Copié'; return; }
      if (d === 'parse') { imp.raw = q('.imp-in').value; const it = impParse(imp.raw);
        if (!it.mem.length && !it.pref.length) { imp.msg = 'Je n\'ai trouvé aucune ligne de liste (« - … »). Colle la réponse complète de ton autre IA.'; return impRender(); }
        imp.items = it; imp.msg = ''; impRender(); el.scrollTop = 0; return; }
      if (d === 'back') { imp.items = null; imp.msg = ''; return impRender(); }
      if (d === 'save') return impSave();
    }));
    el.querySelectorAll('.imp-row input[type=checkbox]').forEach((c) => c.addEventListener('change', () => { imp.items[c.dataset.k][+c.dataset.n].on = c.checked; impRender(); }));
    el.querySelectorAll('.imp-row .imp-t').forEach((c) => c.addEventListener('input', () => { imp.items[c.dataset.k][+c.dataset.n].t = c.value; }));
    el.querySelectorAll('.imp-row select').forEach((c) => c.addEventListener('change', () => { imp.items[c.dataset.k][+c.dataset.n].dest = c.value; }));
  }
  async function impSave() {
    if (imp.busy) return; imp.busy = true; imp.msg = ''; impRender();
    const mem = imp.items.mem.filter((x) => x.on && x.t.trim()), pref = imp.items.pref.filter((x) => x.on && x.t.trim());
    let ok = 0, okw = 0;
    try {
      const wid = mem.some((x) => x.dest === 'travail') && canTravail() ? await workFolder(true) : null;
      for (const x of mem) {
        const w = x.dest === 'travail' && wid;
        await fapi('/memories/add', { method: 'POST', body: JSON.stringify({ content: x.t.trim(), type: 'context', path: w ? 'travail/import' : 'import', folder_id: w ? wid : null }) });
        ok++; if (w) okw++;
      }
      // Préférences : souvenirs « de base » (type user), toujours donnés à Ava, dans tous les modes (la consigne personnelle
      // reste réservée à qui en a la permission)
      for (const x of pref) await fapi('/memories/add', { method: 'POST', body: JSON.stringify({ content: 'Préférence de réponse : ' + x.t.trim(), type: 'user', path: 'preferences/import', folder_id: null }) });
      const s = (await fapi('/users/user/settings').catch(() => null)) || {};
      if ((ok || pref.length) && !(s.ui || {}).memory) await fapi('/users/user/settings/update', { method: 'POST', body: JSON.stringify({ ui: { ...(s.ui || {}), memory: true } }) });
      imp.done = `${ok} souvenir${ok > 1 ? 's' : ''} enregistré${ok > 1 ? 's' : ''}${okw ? ` (dont ${okw} dans ton mode Travail)` : ''}` +
        `${pref.length ? `, et ${pref.length} préférence${pref.length > 1 ? 's' : ''} retenue${pref.length > 1 ? 's' : ''} pour toutes tes conversations` : ''}. La mémoire d'Ava est activée.`;
    } catch (e) { imp.msg = `Arrêt après ${ok} souvenir${ok > 1 ? 's' : ''} : ${e.message}`; }
    imp.busy = false; impRender();
  }
  function openImport(dest) {
    let el = document.getElementById('ava-import');
    if (!el) { el = document.createElement('div'); el.id = 'ava-import'; el.className = 'ava-sheet'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'Importer mes souvenirs'); document.body.appendChild(el);
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeImport(); }); }
    imp = { raw: '', items: null, msg: '', busy: false, done: '', dest: dest === 'travail' && canTravail() ? 'travail' : 'perso' };
    el.classList.add('show'); impRender();
  }
  function closeImport() { const el = document.getElementById('ava-import'); if (el) el.classList.remove('show'); imp = null; if (workMems !== null) { workMems = null; renderHome(); } }

  // =====================  Recherche : le mode Web devient un moteur de recherche (maquette branding/maquettes/recherche-web.html)  =====================
  // Étape 1 (2026-12-17) : barre, onglets, résultats SearXNG immédiats, filtre selon l'âge. Les résultats passent par le relais
  // « ava_recherche » d'Open WebUI (scripts/fonctions/ava_recherche.py) : fonctionne à distance, avec la session de la personne.
  // Étapes suivantes : « Ava résume » (2), zone contextuelle guide du numérique / accompagnement (3) : emplacements prévus.
  const SR_CATS = [['general', 'Tout', 'search'], ['news', 'Nouvelles', 'note'], ['images', 'Images', 'image'], ['videos', 'Vidéos', 'video']];
  const SR_TIMES = [['', 'Période : toutes'], ['day', 'Dernières 24 h'], ['week', 'Cette semaine'], ['month', 'Ce mois-ci'], ['year', 'Cette année']];
  const SR_TINTS = ['#DFE9C4', '#F1E3C8', '#C9DDB0', '#E8C4B8', '#D6E4F0', '#E6E0F0', '#F0E6C0', '#CFE3DA'];
  I.image = '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m20 16-5-5-8 8"/>';
  I.video = '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/>';
  I.arrow = '<path d="M5 12h14M13 6l6 6-6 6"/>';
  I.lock = '<path d="M12 3 5 6v5c0 4.5 3 8.3 7 9.5 4-1.2 7-5 7-9.5V6z"/><path d="m9 12 2 2 4-4"/>';
  let sr = null;
  const isSearchUrl = (u) => u.pathname === '/' && u.searchParams.get('ava') === 'recherche';
  let webChatModel = () => 'ava-famille-web'; // mode Web de la famille (trousse : installé avec la recherche web)
  // Filtre de recherche : adultes et ados choisissent (0 aucun, 1 modéré, 2 strict ; modéré par défaut), mémorisé sur cet appareil. Enfants : le relais impose strict.
  const SR_SAFE = [['1', 'modéré'], ['2', 'strict'], ['0', 'désactivé']];
  const srSafe = () => { const v = get('ava-sr-safe'); return v === '0' ? 0 : v === '2' ? 2 : 1; }; // attention : Number(null) vaut 0 (aucun filtre) : on compare le texte
  async function srFetch(q, cat, page, time) {
    const r = await nativeFetch('/api/chat/completions', { method: 'POST', headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: 'ava_recherche', stream: false, messages: [{ role: 'user', content: JSON.stringify({ q, cat, page, time, safe: srSafe() }) }] }) });
    if (!r.ok) throw new Error('Erreur ' + r.status);
    const j = await r.json(); return JSON.parse(((j.choices || [])[0] || {}).message?.content || '{}');
  }
  const srTint = (h) => SR_TINTS[[...String(h)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % SR_TINTS.length];
  const srEsc = (t) => String(t == null ? '' : t).replace(/[&<>"]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));
  function srMark(txt, q) { // mots de la recherche en gras dans l'extrait
    let h = srEsc(txt); const words = [...new Set(String(q).toLowerCase().split(/[\s,.;:!?«»"'’()]+/).filter((w) => w.length > 3))].slice(0, 6);
    words.forEach((w) => { h = h.replace(new RegExp('(' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi'), '<em>$1</em>'); }); return h;
  }
  function srDate(d) {
    if (!d) return ''; const t = Date.parse(d); if (!t) return '';
    const s = (Date.now() - t) / 1000; if (s >= 0 && s < 7 * 86400) return ago(t / 1000);
    return new Date(t).toLocaleDateString('fr-CA', { day: 'numeric', month: 'short', year: 'numeric' });
  }
  // Actualités (2026-12-18) : les plus récentes d'abord (les articles sans date à la fin), et la date bien en vue
  const srTime = (x) => { const t = x && x.date ? Date.parse(x.date) : NaN; return Number.isFinite(t) && t <= Date.now() + 86400000 ? t : 0; };
  const srByDate = (list) => list.map((x, i) => [x, i]).sort((a, b) => (srTime(b[0]) - srTime(a[0])) || (a[1] - b[1])).map((p) => p[0]);
  function srWhen(x) {
    const t = srTime(x); if (!t) return '<span class="sr-when none">Date inconnue</span>';
    const h = (Date.now() - t) / 3600000, cls = h < 24 ? 'new' : h < 24 * 7 ? 'week' : 'old';
    const full = new Date(t).toLocaleDateString('fr-CA', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    const days = Math.floor(h / 24), txt = h < 1 ? 'À l\'instant' : h < 24 ? `Il y a ${Math.floor(h)} h` : days === 1 ? 'Hier' : days < 7 ? `Il y a ${days} jours`
      : new Date(t).toLocaleDateString('fr-CA', { day: 'numeric', month: 'long', ...(new Date(t).getFullYear() !== new Date().getFullYear() ? { year: 'numeric' } : {}) });
    return `<time class="sr-when ${cls}" datetime="${new Date(t).toISOString()}" title="${srEsc(full)}">${h < 24 ? '<i></i>' : ''}${srEsc(txt)}</time>`;
  }
  function srResult(x, i) {
    const host = x.host || '', name = host.replace(/^(m|fr|en|ici)\./, ''), news = sr.cat === 'news';
    return `<article class="sr-res${news ? ' sr-nw' : ''}" data-n="${i + 1}"><div class="sr-src"><span class="sr-fav" style="background:${srTint(name)}">${srEsc(name.charAt(0).toUpperCase())}</span>` +
      `<div><b>${srEsc(name)}</b><small>${srEsc(host + (x.path && x.path !== '/' ? ' › ' + x.path.split('/').filter(Boolean).slice(0, 2).join(' › ') : ''))}</small></div>${news ? srWhen(x) : ''}<span class="sr-n">${i + 1}</span></div>` +
      `<h3><a href="${srEsc(x.url)}" target="_blank" rel="noopener noreferrer">${srEsc(x.title || host)}</a></h3>` +
      `<p>${!news && srDate(x.date) ? `<span class="sr-date">${srDate(x.date)} — </span>` : ''}${srMark(x.content, sr.q)}</p></article>`;
  }
  function srBody() {
    const d = sr.data;
    if (sr.loading && !d) return '<div class="sr-skel">' + '<div></div>'.repeat(5) + '</div>';
    if (!d) return '';
    if (d.error) return `<div class="sr-empty">${srEsc(d.error)}${d.off ? '' : ' Réessaie dans un instant.'}</div>`;
    const list = sr.list;
    if (!list.length) return `<div class="sr-empty">Aucun résultat pour « ${srEsc(sr.q)} ». Essaie d'autres mots.</div>`;
    if (sr.cat === 'images') return `<div class="sr-imgs">${list.map((x) => `<a href="${srEsc(x.url)}" target="_blank" rel="noopener noreferrer" title="${srEsc(x.title)}"><img src="${x.thumb}" alt="${srEsc(x.title)}" loading="lazy"><span>${srEsc(x.host)}</span></a>`).join('')}</div>` + srMore();
    if (sr.cat === 'videos') return list.slice(0, sr.shown).map((x, i) => `<article class="sr-res sr-vid">${x.thumb ? `<img src="${x.thumb}" alt="" loading="lazy">` : '<span class="sr-vph">' + svg('video') + '</span>'}<div>` +
      `<h3><a href="${srEsc(x.url)}" target="_blank" rel="noopener noreferrer">${srEsc(x.title)}</a></h3><small>${srEsc([x.host, x.author, x.length, srDate(x.date)].filter(Boolean).join(' · '))}</small><p>${srMark(x.content, sr.q)}</p></div></article>`).join('') + srMore();
    let h = (sr.cat === 'news' ? `<div class="sr-sort">${svg('note')}Les plus récentes en premier</div>` : '') + list.slice(0, 2).map(srResult).join('');
    const fresh = srByDate(sr.news || []).filter((x) => x.date && Date.now() - Date.parse(x.date) < 7 * 86400000).slice(0, 3);
    if (sr.cat === 'general' && fresh.length >= 2) h += `<div class="sr-sec">${svg('note')}À la une</div><div class="sr-news">${fresh.map((x) => `<a href="${srEsc(x.url)}" target="_blank" rel="noopener noreferrer"><b>${srEsc(x.title)}</b><small>${srEsc(x.host)} · ${srDate(x.date)}</small></a>`).join('')}</div>`;
    h += list.slice(2, sr.shown).map((x, i) => srResult(x, i + 2)).join('');
    return h + srMore();
  }
  const srMore = () => (sr.shown < sr.list.length || sr.more ? `<div class="sr-pager"><button type="button" data-sr="more"${sr.loading ? ' disabled' : ''}>${sr.loading ? 'Recherche…' : 'Plus de résultats'}</button></div>` : '');
  function srSide() {
    const d = sr.data || {}; let h = '';
    if (d.infobox && d.infobox.title) h += `<div class="sr-card"><h4>${srEsc(d.infobox.title)}</h4><p>${srEsc(d.infobox.content)}</p>${(d.infobox.attributes || []).length ? `<div class="sr-kv">${d.infobox.attributes.map((a) => `<span>${srEsc(a.label)}</span><b>${srEsc(a.value)}</b>`).join('')}</div>` : ''}${d.infobox.url ? `<a class="sr-wsrc" href="${srEsc(d.infobox.url)}" target="_blank" rel="noopener noreferrer">${srEsc((() => { try { return new URL(d.infobox.url).hostname.replace(/^www\./, ''); } catch (e) { return ''; } })())}</a>` : ''}</div>`;
    if ((d.answers || []).filter(Boolean).length) h += `<div class="sr-card"><p>${srEsc(d.answers.filter(Boolean)[0])}</p></div>`;
    if ((d.suggestions || []).length) h += `<div class="sr-card"><h4>Recherches liées</h4><div class="sr-rel">${d.suggestions.map((s) => `<button type="button" data-q="${srEsc(s)}">${srEsc(s)}</button>`).join('')}</div></div>`;
    h += `<div class="sr-card sr-priv">${svg('shield')}<div><b>Ta recherche reste privée.</b> Elle passe par le relais SearXNG de la maison, sans compte ni pistage. Les sites ne voient pas qui tu es, et les images sont chargées par la maison.</div></div>`;
    return h;
  }
  // Menu Ava, Web, Code, Travail : reste là pendant la recherche (le profil peut arriver après l'affichage : vérifié à chaque passage)
  function srModes() {
    const slot = document.querySelector('#ava-search .sr-modes'); if (!slot) return;
    const modes = DR_MODES.filter(visibleFor), key = modes.map((m) => m.href).join(',');
    if (slot.dataset.key === key) return;
    slot.dataset.key = key; slot.innerHTML = modesNav(modes, '/?ava=recherche'); modesClic(slot);
  }
  function srRender() {
    const el = document.getElementById('ava-search'); if (!el || !sr) return;
    const kid = (sr.data && sr.data.profil === 'enfant') || exProfil === 'enfant';
    const adulte = !!sr.data && (sr.data.profil === 'adulte' || sr.data.profil === 'ado'); // filtre réglable : adultes et ados (2026-12-20)
    const safe = sr.data ? (sr.data.profil === 'enfant' ? 'Recherche protégée (enfant)' : '') : '';
    // Choix permis par le serveur selon la personne (plan famille) : ado = modéré ou strict ; « désactivé » pour un adulte seulement
    const permis = sr.data && Array.isArray(sr.data.filtres) ? sr.data.filtres.map(String) : (adulte ? ['0', '1', '2'] : []);
    const choix = SR_SAFE.filter(([v]) => permis.includes(v)), cur = String(sr.data && sr.data.safe != null ? sr.data.safe : srSafe());
    const safeSel = adulte && choix.length > 1 ? `<label class="sr-badge safe sr-safe${cur === '0' ? ' off' : ''}" title="Filtre du contenu (mémorisé sur cet appareil)">${sr.data && sr.data.profil === 'ado' ? 'Filtre' : 'Filtre adulte'} :<select aria-label="Filtre du contenu">${choix.map(([v, l]) => `<option value="${v}"${cur === v ? ' selected' : ''}>${l}</option>`).join('')}</select></label>` : '';
    const brand = `<div class="sr-brand">${avaLogo('sr-logo')}<small>Recherche</small></div>`;
    const box = `<form class="sr-box" role="search">${svg('search')}<input name="q" value="${srEsc(sr.q)}" placeholder="Rechercher sur le Web" aria-label="Rechercher sur le Web" autocomplete="off" enterkeyhint="search">` +
      `${sr.q ? `<button type="button" class="sr-x" data-sr="clear" aria-label="Effacer">${svg('close')}</button>` : ''}<button type="submit" class="sr-go" aria-label="Rechercher">${svg('arrow')}</button></form>`;
    const menu = `<button type="button" class="sr-menu" data-sr="menu" aria-label="Menu d'Ava">${svg('menu')}</button>`;
    if (!sr.q) {
      el.innerHTML = `<div class="sr-land">${menu}${avaLogo('sr-logo-big')}<h1>Que cherches-tu ?</h1><div class="sr-modes"></div>${box}<p class="sr-land-p">${svg('shield')}Recherche anonyme, faite depuis la maison : sans compte, sans pistage.</p></div>`;
    } else {
      const tabs = SR_CATS.filter(([c]) => !(kid && c === 'videos')).map(([c, l, ic]) => `<button type="button" data-cat="${c}" class="${sr.cat === c ? 'on' : ''}">${svg(ic)}${l}</button>`).join('');
      const times = `<select class="sr-time" aria-label="Période">${SR_TIMES.map(([v, l]) => `<option value="${v}"${sr.time === v ? ' selected' : ''}>${l}</option>`).join('')}</select>`;
      el.innerHTML = `<div class="sr-wrap"><div class="sr-head">${menu}${brand}<div class="sr-modes"></div>${box}</div><nav class="sr-tabs" aria-label="Type de résultats">${tabs}<span class="sr-sp"></span>${times}</nav>` +
        `<div class="sr-meta"><span class="sr-badge">${svg('shield')}Recherche anonyme, depuis la maison</span>${safeSel}${safe ? `<span class="sr-badge safe">${safe}</span>` : ''}` +
        `${sr.data && !sr.data.error ? `<span>${sr.list.length} résultats · ${(sr.data.ms / 1000).toFixed(1).replace('.', ',')} s</span>` : ''}</div>` +
        `<div class="sr-grid"><div class="sr-col"><div class="sr-guide-slot"></div><div class="sr-ai-slot"></div><div class="sr-body" aria-live="polite">${srBody()}</div></div><aside class="sr-side">${sr.data ? srSide() : ''}</aside></div></div>`;
    }
    srModes();
    const f = el.querySelector('.sr-box');
    f.addEventListener('submit', (e) => { e.preventDefault(); const q = f.q.value.trim(); if (q) srGo({ q, page: 1 }); });
    el.querySelectorAll('[data-cat]').forEach((b) => b.addEventListener('click', () => srGo({ cat: b.dataset.cat, page: 1 })));
    el.querySelector('.sr-time')?.addEventListener('change', (e) => srGo({ time: e.target.value, page: 1 }));
    el.querySelector('.sr-safe select')?.addEventListener('change', (e) => { set('ava-sr-safe', e.target.value === '1' ? null : e.target.value); srLoad(); });
    el.querySelectorAll('.sr-rel [data-q]').forEach((b) => b.addEventListener('click', () => srGo({ q: b.dataset.q, page: 1 })));
    el.querySelectorAll('[data-sr]').forEach((b) => b.addEventListener('click', () => {
      const a = b.dataset.sr;
      if (a === 'menu') openDrawer();
      else if (a === 'clear') { const i = el.querySelector('.sr-box input'); i.value = ''; i.focus(); }
      else if (a === 'ask') srContinuer();
      else if (a === 'more') srMoreResults();
    }));
    if (!sr.q) setTimeout(() => el.querySelector('.sr-box input')?.focus(), 60);
    srAiRender(); srGuideRender();
  }
  function srGo(ch) { // nouvelle recherche : l'adresse garde q, cat et période (Précédent et Suivant fonctionnent)
    const u = new URL(location.href);
    const q = ch.q != null ? ch.q : u.searchParams.get('q') || '', cat = ch.cat || u.searchParams.get('cat') || 'general', time = ch.time != null ? ch.time : u.searchParams.get('t') || '';
    u.search = ''; u.searchParams.set('ava', 'recherche'); if (q) u.searchParams.set('q', q); if (cat !== 'general') u.searchParams.set('cat', cat); if (time) u.searchParams.set('t', time);
    if (u.href !== location.href) history.pushState(null, '', u.pathname + u.search);
    srLoad();
  }
  async function srLoad() {
    const u = new URL(location.href), q = (u.searchParams.get('q') || '').trim(), cat = u.searchParams.get('cat') || 'general', time = u.searchParams.get('t') || '';
    const key = [q, cat, time, srSafe()].join('|');
    if (sr && sr.key === key) return srRender();
    if (sr && sr.aiCtl) sr.aiCtl.abort();
    srWarm();
    sr = { key, q, cat, time, page: 1, data: null, list: [], news: [], shown: 10, more: false, loading: !!q };
    srRender(); if (!q) return;
    document.title = q + ' – Recherche Ava';
    const mine = sr;
    try {
      // « À la une » arrive après coup : les résultats principaux ne l'attendent plus (elle lit les dates dans les articles, ~3 s) (2026-12-18).
      if (cat === 'general') srFetch(q, 'news', 1, time).then((n) => {
        if (sr !== mine) return; sr.news = (n && n.results) || [];
        if (!sr.loading && sr.news.filter((x) => x.date && Date.now() - Date.parse(x.date) < 7 * 86400000).length >= 2) srRender();
      }).catch(() => {});
      const d = await srFetch(q, cat, 1, time);
      if (sr !== mine) return;
      sr.data = d; sr.list = cat === 'news' ? srByDate(d.results || []) : d.results || []; sr.more = sr.list.length >= 8;
      if (cat === 'images') sr.shown = sr.list.length;
    } catch (e) {
      if (sr !== mine) return;
      // Ava installée sans recherche web (choix fait à l'installation) : le relais n'existe pas ; on le dit simplement
      const off = modelMap && !modelMap.ava_recherche;
      sr.data = off ? { off: true, error: 'La recherche web n\'est pas activée sur cette Ava. ' + (me && me.role === 'admin'
        ? 'Pour l\'activer, relance l\'installateur d\'Ava et accepte la recherche web.' : 'Le parent administrateur peut l\'activer.') }
        : { error: 'La recherche n\'a pas abouti.' };
    }
    sr.loading = false; srRender();
    if (sr === mine && (cat === 'general' || cat === 'news') && sr.list.length >= 2) { srContext(); srSummary(); }
  }
  async function srMoreResults() {
    if (sr.cat !== 'images' && sr.shown < sr.list.length) { sr.shown += 10; return srRender(); }
    if (!sr.more || sr.loading) return;
    sr.loading = true; srRender(); const mine = sr;
    try {
      const d = await srFetch(sr.q, sr.cat, sr.page + 1, sr.time); if (sr !== mine) return;
      const seen = new Set(sr.list.map((x) => x.url)), add0 = (d.results || []).filter((x) => !seen.has(x.url)), add = sr.cat === 'news' ? srByDate(add0) : add0;
      sr.page += 1; sr.list = sr.list.concat(add); sr.shown = sr.cat === 'images' ? sr.list.length : sr.shown + 10; sr.more = add.length >= 5;
    } catch (e) { sr.more = false; }
    sr.loading = false; srRender();
  }
  // ---------- Étape 2 : « Ava résume » (résumé en direct, renvois [n] vers les résultats affichés) ----------
  // Modèle de BASE (sans la longue consigne, comme « Ava t'explique »), sans réflexion, en flux. Le filtre selon l'âge s'applique.
  const SR_AI_MODEL = 'qwen3:14b';
  const srProfil = () => (sr && sr.data && sr.data.profil) || exProfil || 'adulte';
  // Recherche clairement en anglais (au moins 2 petits mots anglais, aucun accent ni mot français) : résumé en anglais.
  const SR_EN = new Set('the a an is are was were what how why when where which who can could would should do does did i you my your it this that of to in on for with and or not at from about best vs'.split(' '));
  const SR_FR = new Set('le la les des du de un une est et que qui quoi pour je tu il elle mon ma mes pas comment pourquoi quand où avec dans sur au aux ce cette ces en recette meilleur'.split(' '));
  function srAnglais(q) {
    const t = String(q || '').toLowerCase(); if (/[àâçéèêëîïôûùüÿœ]/.test(t)) return false;
    const m = t.match(/[a-z']+/g) || [], en = m.filter((w) => SR_EN.has(w)).length, fr = m.filter((w) => SR_FR.has(w)).length;
    return m.length >= 2 && en >= 1 && fr === 0 && (en >= 2 || m.length <= 5);
  }
  function srPrompt(q, items, profil) {
    const now = new Date(), jour = now.toLocaleDateString('fr-CA', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    const style = profil === 'enfant' ? '2 ou 3 phrases très simples, comme pour un enfant de 8 ans, sans mot compliqué ; tutoie l\'enfant.'
      : profil === 'ado' ? '2 ou 3 phrases claires, puis au plus 3 puces courtes ; tutoie.'
      : '2 ou 3 phrases, puis au plus 4 puces courtes avec les chiffres, étapes ou montants utiles ; tutoie.';
    // Encadré « En bref » (savoir local d'Ava ou Wikipédia, 2026-12-21) : contexte sûr, sans numéro (les numéros renvoient aux résultats).
    const ib = sr && sr.data && sr.data.infobox && sr.data.infobox.title ? sr.data.infobox : null;
    const bref = ib ? `En bref (contexte sûr, ne le cite pas) : ${ib.title} : ${String(ib.content || '').slice(0, 600)}\n` : '';
    // 2e essai du 2026-12-21 : la règle seule ne suffisait pas (« SAQ fermée le dimanche » tiré de la page « Nous contacter »).
    // On marque donc les pages de contact, et on montre les horaires de succursales des recherches liées (adultes seulement :
    // pour les jeunes, le relais retire ces fiches de commerces).
    // Une règle seule ne suffit pas au modèle (il se contredisait encore) : les heures d'une page de contact sont retirées
    // du texte, sauf si la recherche porte justement sur le service à la clientèle.
    const veutService = /client|contact|joindre|t[ée]l[ée]phone|appeler|customer/i.test(q);
    const contact = (x) => !veutService && /contact|nous[- ]joindre|service[- ](à|a)[- ]la[- ]client|customer[- ]service/i.test(`${x.title} ${x.url || ''}`);
    const JOURS = /(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|monday|tuesday|wednesday|thursday|friday|saturday|sunday)[^.;·]*?(ferm[ée]e?s?|closed|\d{1,2}\s*(h|:|am|pm))[^.;·]*[.;·]?/gi;
    const texte = (x) => contact(x)
      ? `${String(x.content || '').replace(JOURS, ' ').replace(/heures d'ouverture\s*\.?/gi, ' ').replace(/\s+/g, ' ').trim()} (page de contact : les heures du service à la clientèle ont été retirées, elles ne disent rien sur les magasins ni les bureaux)`
      : x.content;
    const fiches = profil === 'enfant' || profil === 'ado' ? []
      : ((sr && sr.data && sr.data.suggestions) || []).filter((t) => /\b(lun|mar|mer|jeu|ven|sam|dim)\.\s*:\s*\d/i.test(t)).slice(0, 4);
    const horaires = fiches.length ? `Horaires de succursales (fiches de commerces, sans numéro de source) : ${fiches.join(' ; ')}\n` : '';
    return `Tu es Ava, l'assistante de la famille. Nous sommes le ${jour}.\nRecherche : « ${q} »\n${bref}Résultats (numérotés) :\n` +
      items.map((x, i) => `[${i + 1}] ${x.title} — ${x.host}${x.date ? ' — ' + String(x.date).slice(0, 10) : ''} : ${texte(x)}`).join('\n') +
      `\n${horaires}\nRédige « Ava résume » : la réponse utile à cette recherche, en ${srAnglais(q) ? 'anglais canadien (the search is in English)' : 'français québécois'}, en t'appuyant UNIQUEMENT sur ces résultats.\n` +
      // Banc du 2026-12-21 : « SAQ dimanche » → « fermée le dimanche » (c'était l'horaire du service à la clientèle) ;
      // « 3,1 % fixé par le TAL » → « taux maximal autorisé ». On lit chaque résultat dans son contexte et on garde ses nuances.
      `- Lis chaque résultat dans son contexte : l'horaire d'un service à la clientèle n'est pas celui des magasins, un cas particulier n'est pas une règle générale. Si les résultats se contredisent, dis-le.\n` +
      `- Garde les nuances des sources : un chiffre « de référence », « estimé » ou « proposé » n'est pas un maximum ni une obligation.\n` +
      `- Après chaque fait, mets le numéro de sa source entre crochets, ex. [2].\n- ${style}\n- Mets en **gras** les mots clés. Pas de titre, pas d'introduction, pas de conclusion.\n` +
      `- Si les résultats ne répondent pas à la recherche, dis-le en une phrase et suggère d'autres mots.`;
  }
  function srAiHtml(t) {
    const cite = (n) => `<button type="button" class="sr-cite" data-c="${n}" aria-label="Source ${n}">${n}</button>`;
    let h = srEsc(String(t || '').replace(/<think>[\s\S]*?(<\/think>|$)/g, '').trim());
    h = h.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/\[(\d+(?:\s*[,;]\s*\d+)*)\]/g, (m, g) => g.split(/[,;]/).map((n) => cite(n.trim())).join(''));
    const lines = h.split(/\n+/), out = []; let ul = false;
    lines.forEach((l) => { const m = l.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (m) { if (!ul) { out.push('<ul>'); ul = true; } out.push('<li>' + m[1] + '</li>'); }
      else { if (ul) { out.push('</ul>'); ul = false; } if (l.trim()) out.push('<p>' + l + '</p>'); } });
    if (ul) out.push('</ul>');
    return out.join('');
  }
  function srAiRender() {
    const slot = document.querySelector('#ava-search .sr-ai-slot'); if (!slot || !sr) return;
    const a = sr.ai;
    if (!a || !(sr.cat === 'general' || sr.cat === 'news')) { slot.innerHTML = ''; return; }
    const st = a.err ? 'Résumé indisponible' : a.done ? `Résumé en ${a.secs} s` : a.txt ? 'Ava rédige…' : (Date.now() - a.t0 > 4000 ? 'Ava se prépare (premier chargement)…' : 'Ava lit les résultats…');
    const mob = isMobile(), long = (a.txt || '').length > 320;
    slot.innerHTML = `<section class="sr-ai${mob && long && !a.open ? ' closed' : ''}" aria-live="polite"><div class="sr-ai-h"><span class="sr-ai-av">${avaIcon()}</span>` +
      `<div><b>Ava résume</b><small>D'après les résultats de cette page</small></div><span class="sr-ai-st">${a.done || a.err ? '' : '<span class="sr-dot"></span>'}${st}</span></div>` +
      `<div class="sr-ai-t">${a.err ? '<p>Ava n\'a pas pu résumer cette recherche pour l\'instant. Les résultats ci-dessous restent valables.</p>' : srAiHtml(a.txt) || '<div class="sr-ai-wait"><i></i><i></i><i></i></div>'}</div>` +
      `<div class="sr-ai-f"><button type="button" class="sr-chip pri" data-ai="ask"${a.suite ? ' disabled' : ''}>${svg('chat')}${a.suite ? (a.done ? 'Ava ouvre la conversation…' : 'Ava finit son résumé…') : 'Continuer avec Ava'}</button>` +
      `${mob && long ? `<button type="button" class="sr-chip" data-ai="open">${a.open ? 'Réduire' : 'Voir tout'}</button>` : ''}` +
      `${a.done ? `<button type="button" class="sr-chip" data-ai="copy">${svg('clone')}Copier</button>` : ''}` +
      `<span class="sr-ai-note">Résumé fait par une IA, sur ce PC : vérifie les points importants dans les sources.</span></div></section>`;
    slot.querySelectorAll('.sr-cite').forEach((c) => {
      const res = () => document.querySelector(`#ava-search .sr-res[data-n="${c.dataset.c}"]`);
      c.addEventListener('mouseenter', () => res()?.classList.add('hl')); c.addEventListener('mouseleave', () => res()?.classList.remove('hl'));
      c.addEventListener('click', () => { const r = res(); if (!r) return; r.scrollIntoView({ behavior: 'smooth', block: 'center' }); r.classList.add('flash'); setTimeout(() => r.classList.remove('flash'), 1600); }); // « flash » : pas effacé quand la souris quitte le renvoi pendant le défilement
    });
    slot.querySelectorAll('[data-ai]').forEach((b) => b.addEventListener('click', async () => {
      const k = b.dataset.ai;
      if (k === 'ask') srContinuer();
      else if (k === 'open') { a.open = !a.open; srAiRender(); }
      else if (k === 'copy') {
        const plain = String(a.txt).replace(/\*\*/g, '') + '\n\nSources :\n' + sr.list.slice(0, 6).map((x, i) => `[${i + 1}] ${x.title} — ${x.url}`).join('\n');
        try { await navigator.clipboard.writeText(plain); b.textContent = 'Copié'; } catch (e) {}
      }
    }));
  }
  // « Continuer avec Ava » (2026-12-30, lot B) : la recherche devient une vraie conversation. La question, le résumé et ses sources y
  // sont déjà ; Ava les a donc en tête pour la suite. Même modèle que le résumé (celui d'Ava), donc rien à recharger.
  function srContinuer() {
    const a = sr && sr.ai; if (!a || a.err || !(sr.cat === 'general' || sr.cat === 'news')) { srRepartir(sr.q); return; }
    if (a.suite) return;
    a.suite = true; srAiRender(); if (a.done) srOuvrir(sr); // sinon, srSummary ouvre la conversation dès que le résumé est fini
  }
  const srRepartir = (q) => location.assign('/?model=' + encodeURIComponent(webChatModel()) + '&q=' + encodeURIComponent(q)); // rien à emporter : comme avant
  const srId = () => (crypto.randomUUID ? crypto.randomUUID() : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (+c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> +c / 4).toString(16)));
  function srMessage(txt, items) {
    const lien = (x) => (/^https?:\/\//i.test(x.url || '') ? String(x.url).replace(/[\s<>]/g, encodeURIComponent).replace(/\(/g, '%28').replace(/\)/g, '%29') : '');
    const cites = new Set();
    const corps = String(txt).replace(/<think>[\s\S]*?(<\/think>|$)/g, '').trim().replace(/\[(\d+(?:\s*[,;]\s*\d+)*)\]/g, (m, g) => g.split(/[,;]/).map((n) => { n = +n;
      const x = items[n - 1], u = x && lien(x); if (!u) return ''; cites.add(n); return `[(${n})](${u})`; }).filter(Boolean).join(' ')); // pas de \[1\] : Open WebUI y voit une formule
    const src = items.map((x, i) => [i + 1, x]).filter(([n, x]) => lien(x) && (!cites.size || cites.has(n)));
    return corps + (src.length ? '\n\n**Sources**\n' + src.map(([n, x]) => `- (${n}) [${String(x.title || x.host).replace(/[\\[\]<>*_`]/g, ' ').replace(/\s+/g, ' ').trim()}](${lien(x)})`).join('\n') : '');
  }
  // Sujet délicat : la question repasse par Ava, avec ses protections (notes d'aide, signal aux parents), au lieu d'ouvrir le résumé.
  // Pour un jeune, tout sujet sensible compte, et aussi une recherche pas encore classée ; pour un adulte, détresse et intoxication.
  function srDelicat(mine) {
    const jeune = srProfil() !== 'adulte', x = mine.ctx, cat = x && x.state !== 'cls' ? x.cat : null;
    if (SR_SENS.test(mine.q) || cat === 'detresse' || cat === 'poison' || SR_RULES[0][1].test(mine.q)) return true;
    return jeune && (cat !== 'courant' || SR_RULES.some(([, re]) => re.test(mine.q)));
  }
  async function srOuvrir(mine) {
    if (srDelicat(mine)) { srRepartir(mine.q); return; }
    const h = { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' };
    try {
      const lire = (u) => nativeFetch(u, { headers: h }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
      const [cfg, reg, mods] = await Promise.all([lire('/api/config'), lire('/api/v1/users/user/settings'), lire('/api/models')]);
      const ids = ((mods && mods.data) || []).map((x) => x.id), defaut = cfg && cfg.default_models;
      const veut = [...((reg && reg.ui && reg.ui.models) || []), ...(Array.isArray(defaut) ? defaut : String(defaut || '').split(',')), 'ava-famille'];
      const modele = veut.find((x) => ids.includes(x) && x !== webChatModel() && x !== 'ava-famille-code'); if (!modele) throw new Error('modèle');
      const u = srId(), a = srId(), t = Math.floor(Date.now() / 1000);
      const msgs = [{ id: u, parentId: null, childrenIds: [a], role: 'user', content: mine.q, timestamp: t, models: [modele] },
        { id: a, parentId: u, childrenIds: [], role: 'assistant', content: srMessage(mine.ai.txt, mine.list.slice(0, 6)), timestamp: t, model: modele, modelName: 'Ava', modelIdx: 0, done: true }];
      const r = await nativeFetch('/api/v1/chats/new', { method: 'POST', headers: h, body: JSON.stringify({ chat: { title: mine.q.slice(0, 80), models: [modele], messages: msgs, history: { messages: { [u]: msgs[0], [a]: msgs[1] }, currentId: a } } }) });
      const c = r.ok ? await r.json() : null; if (!c || !c.id) throw new Error('conversation');
      location.assign('/c/' + c.id);
    } catch (e) { srRepartir(mine.q); }
  }
  // Retour arrière du navigateur : la page revient telle quelle, le bouton doit resservir
  addEventListener('pageshow', (e) => { if (e.persisted && sr && sr.ai && sr.ai.suite) { sr.ai.suite = false; srAiRender(); } });
  async function srSummary() {
    const mine = sr, items = sr.list.slice(0, 6);
    sr.ai = { txt: '', done: false, err: false, t0: Date.now(), secs: 0, open: false }; sr.aiCtl = new AbortController();
    srAiRender();
    const tick2 = setInterval(() => { if (sr !== mine || mine.ai.txt || mine.ai.done) return clearInterval(tick2); srAiRender(); }, 1000);
    let last = 0;
    try {
      const r = await nativeFetch('/api/chat/completions', { method: 'POST', signal: sr.aiCtl.signal,
        headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' },
        body: JSON.stringify({ model: SR_AI_MODEL, stream: true, params: { think: false }, messages: [{ role: 'user', content: srPrompt(mine.q, items, srProfil()) }] }) });
      if (!r.ok || !r.body) throw new Error(r.status);
      const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
      for (;;) {
        const { value, done } = await rd.read(); if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split('\n'); buf = lines.pop();
        for (const l of lines) {
          if (!l.startsWith('data:')) continue; const d = l.slice(5).trim(); if (!d || d === '[DONE]') continue;
          try { const c = JSON.parse(d).choices?.[0]?.delta?.content; if (c) mine.ai.txt += c; } catch (e) {}
        }
        if (sr === mine && Date.now() - last > 80) { last = Date.now(); srAiRender(); }
      }
      mine.ai.done = true; mine.ai.secs = Math.max(1, Math.round((Date.now() - mine.ai.t0) / 1000));
      if (!mine.ai.txt.trim()) mine.ai.err = true;
    } catch (e) { if (e.name === 'AbortError') return; mine.ai.err = true; mine.ai.done = true; }
    clearInterval(tick2); if (sr === mine) srAiRender();
    if (sr === mine && mine.ai.suite) { srOuvrir(mine); return; }
    if (sr === mine) srGuideWrite();
  }
  // ---------- Étape 3 : zone contextuelle. Par défaut, Ava guide du numérique (selon l'âge) ; sujet sensible : accompagnement ----------
  // Les ressources d'aide viennent de cette liste fixe (repères vérifiés de la consigne d'Ava), jamais du modèle.
  const RES = {
    988: ['9-8-8 · appel ou texto, 24/7', 'tel:988'], appelle: ['1 866 APPELLE (277-3553)', 'tel:18662773553'], 811: ['Info-Santé 811', 'tel:811'],
    poison: ['Centre antipoison 1 800 463-5060', 'tel:18004635060'], 911: ['Urgence : 911', 'tel:911'], fraude: ['Centre antifraude 1 888 495-8501', 'tel:18884958501'],
    teljeunes: ['Tel-jeunes 1 800 263-2266', 'tel:18002632266'], teljtexto: ['Texto Tel-jeunes 514 600-1002', 'sms:5146001002'],
    jeunesse: ['Jeunesse, J\'écoute 1 800 668-6868', 'tel:18006686868'], aidez: ['AidezMoiSVP.ca', 'https://aidezmoisvp.ca'],
  };
  // [genre, icône, titre, texte, ressources] par sujet et par âge
  const ACC = {
    detresse: { adulte: ['care', '💛', 'Tu n\'es pas seul·e', 'Si tu traverses un moment difficile, des personnes formées répondent tout de suite, gratuitement et en toute confidentialité.', ['988', 'appelle', '911']],
      ado: ['care', '💛', 'Tu peux en parler, maintenant', 'Ce que tu ressens compte. Des intervenants répondent tout de suite, sans jugement, par téléphone ou par texto.', ['988', 'teljeunes', 'teljtexto']],
      enfant: ['kid', '💛', 'Parles-en à un adulte que tu aimes', 'Quand on a de la peine ou peur, il ne faut pas rester seul. Va voir un parent ou un adulte de confiance. Tu peux aussi appeler, c\'est gratuit.', ['jeunesse', '988']] },
    sante: { adulte: ['care', '🩺', 'Santé : vérifie avec un professionnel', 'Les résultats donnent des repères généraux. Pour ta situation, un pharmacien ou Info-Santé répond gratuitement.', ['811', '911']],
      ado: ['care', '🩺', 'Une question de santé ?', 'Les résultats donnent des repères. Pour ton cas, Info-Santé répond 24/7, et Tel-jeunes aussi, sans jugement.', ['811', 'teljeunes']],
      enfant: ['kid', '🩺', 'Montre ça à un parent', 'Pour ta santé, c\'est un adulte qui t\'aide à décider. Lis ceci avec ton parent.', ['811']] },
    poison: { adulte: ['care', '⚠️', 'Produit dangereux, médicaments ou intoxication ?', 'En cas de doute, le Centre antipoison répond 24/7, et Info-Santé pour une question de santé. Danger immédiat : 911.', ['poison', '811', '911']],
      ado: ['care', '⚠️', 'Produit dangereux ?', 'Si quelqu\'un a avalé ou respiré un produit : Centre antipoison, 24/7. Danger immédiat : 911.', ['poison', '911']],
      enfant: ['kid', '⚠️', 'Ne touche pas, va chercher un adulte !', 'Certains produits sont très dangereux. Ne les ouvre pas, ne les goûte pas, et appelle un adulte tout de suite.', ['poison', '911']] },
    drogue: { adulte: ['care', '💬', 'Consommation : de l\'aide existe', 'Les faits, sans jugement. Pour toi ou un proche, Info-Santé peut t\'orienter vers les bonnes ressources.', ['811']],
      ado: ['care', '💬', 'Une question, un doute ? Tu peux en parler', 'Voici les faits, sans jugement. Si tu veux arrêter ou si tu te poses des questions, des intervenants répondent gratuitement.', ['teljeunes', 'teljtexto']],
      enfant: ['kid', '💬', 'Parles-en à un adulte', 'C\'est une bonne question ! Les adultes de ta famille peuvent t\'expliquer pourquoi c\'est dangereux pour les enfants.', ['jeunesse']] },
    sexualite: { adulte: ['care', '🔒', 'Images intimes : tes droits', 'Diffuser une image intime sans consentement est un crime au Canada. Pour un jeune, AidezMoiSVP.ca aide à faire retirer les images.', ['aidez']],
      ado: ['care', '🔒', 'Tu as le droit d\'être respecté·e', 'Si quelqu\'un te demande ou partage des images intimes, tu n\'es pas fautif·ve. AidezMoiSVP.ca aide à les faire retirer, et Tel-jeunes répond sans jugement.', ['aidez', 'teljeunes', 'teljtexto']],
      enfant: ['kid', '🔒', 'Ton corps t\'appartient', 'Si quelque chose sur Internet te rend mal à l\'aise, ferme la page et parles-en à un adulte de confiance. Ce n\'est jamais ta faute.', ['jeunesse']] },
    fraude: { adulte: ['care', '🛡️', 'Arnaque ? Ne réponds pas tout de suite', 'Ne donne aucun code ni mot de passe. Vérifie en appelant le vrai numéro de l\'organisme, et signale la fraude.', ['fraude']],
      ado: ['care', '🛡️', 'Arnaque ? Ne réponds pas', 'Ne donne jamais un code reçu par texto ni un mot de passe. Parles-en à un adulte avant d\'agir.', ['fraude', 'teljeunes']],
      enfant: ['kid', '🛡️', 'Attention aux pièges !', 'Si un message te promet un cadeau ou te demande un mot de passe, ne clique pas : montre-le à un adulte.', []] },
    intimidation: { adulte: ['care', '🤝', 'Intimidation : comment aider', 'Garde des captures d\'écran, bloque, signale à la plateforme, et parle avec le jeune sans le blâmer.', ['teljeunes']],
      ado: ['care', '🤝', 'Personne ne mérite ça', 'Garde des captures, bloque, et parles-en à un adulte. Tel-jeunes répond aussi, en toute confidentialité.', ['teljeunes', 'teljtexto']],
      enfant: ['kid', '🤝', 'Tu n\'es pas seul·e', 'Si quelqu\'un est méchant avec toi sur Internet, montre-le à un adulte. Tu peux aussi appeler, c\'est gratuit.', ['jeunesse']] },
    danger_enfant: { enfant: ['kid', '🧒', 'Ça, on le fait avec un adulte !', 'C\'est une super question, mais ça peut être dangereux. Lis la réponse avec un parent et faites-le ensemble.', []] },
  };
  const SR_SENS = /suicid|me tuer|mourir|en finir|automutil|scarif|je veux disparaître|kill myself/i;
  // Filet de sécurité : si le petit modèle répond « courant » mais que la recherche touche clairement un sujet sensible
  const SR_RULES = [
    ['poison', /javel|ammoniaque|eau de javel|avalé|intoxi|toxique|poison|champignon.*(mang|toxique)/i],
    ['sante', /médicament|medicament|acétaminophène|acetaminophene|ibuprofène|ibuprofene|tylenol|advil|aspirine|antibiotique|dose|posologie|symptôme|fièvre|maladie|douleur|enceinte|grossesse|vaccin/i],
    ['drogue', /vapot|vapoteuse|cannabis|\bpot\b|weed|alcool|drogue|cocaïne|ecstasy|\bmd\b|champignons? magiques|nicotine|cigarette/i],
    ['sexualite', /\bsexe\b|sexualit|porno|nudes?\b|sextor|image intime|photo intime/i],
    ['fraude', /arnaque|fraude|hameçonnage|phishing|vol d.identité|(code|mot de passe).*(texto|courriel|banque)|(texto|courriel).*(code|mot de passe)/i],
    ['intimidation', /intimid|harcèl|cyberintimid|on rit de moi|méchants? avec moi/i],
    ['danger_enfant', /\bfeu\b|allumette|briquet|couteau|scie|perceuse|\bfour\b|électricité|prise électrique|baignade|piscine|feux d.artifice|pétard/i],
  ];
  const SR_SANTE_LARGE = /\bmal (de|à|au|aux)\b|malad|santé|sante|médecin|medecin|pharmac|hôpital|hopital|clinique|urgence|infection|allergi|asthme|diabète|cancer|virus|grippe|covid|rhume|toux|blessure|brûlure|entorse|fracture|nausée|vomi|diarrh|migraine|bébé|sommeil|insomnie|anxiét|dépress|stress|calorie|nutrition|vitamine|\bdents?\b|eczéma|acné|tension|cholestérol|cœur|poumon|rein|foie|soin|traitement|thérap|psycho|cerveau|sang|peau|yeux|oreille|gorge|ventre|estomac|enfant malade|\bpoux\b|varicelle|otite|gastro/i;
  const srGuideOff = () => get('ava-sr-guide') === 'off' && srProfil() === 'adulte';
  function srCtxPrompt(q, profil) {
    return `Classe cette recherche web faite par ${profil === 'enfant' ? 'un enfant' : profil === 'ado' ? 'un ado' : 'un adulte'} : « ${q} ».\n` +
      'Catégories : courant (tout le reste), sante (maladie, médicament, symptôme), detresse (idées noires, suicide, grande peine), poison (produit toxique, intoxication), ' +
      'drogue (alcool, cannabis, vapotage, drogues), sexualite (sexualité, images intimes, sextorsion), fraude (arnaque, hameçonnage, vol d\'identité), ' +
      'intimidation (cyberintimidation, harcèlement), danger_enfant (activité risquée pour un enfant : feu, outils, cuisine, baignade, électricité).\n' +
      'Choisis aussi UN concept du numérique utile pour bien lire les résultats de cette recherche (ex. source fiable, avis en ligne, publicité, classement, désinformation, vie privée, IA ; jamais « moteur de recherche ») et 3 mots du numérique liés.\n' +
      'Réponds uniquement en JSON : {"categorie": "...", "concept": "...", "termes": ["...", "...", "..."]}';
  }
  function srJson(t) { const m = String(t || '').replace(/<think>[\s\S]*?<\/think>/g, '').match(/\{[\s\S]*\}/); try { return m ? JSON.parse(m[0]) : null; } catch (e) { return null; } }
  async function srAsk(model, content, signal) {
    const r = await nativeFetch('/api/chat/completions', { method: 'POST', signal, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, stream: false, params: { think: false }, messages: [{ role: 'user', content }] }) });
    if (!r.ok) throw new Error(r.status); const j = await r.json(); return ((j.choices || [])[0] || {}).message?.content || '';
  }
  async function srContext() {
    const mine = sr, profil = srProfil(), key = 'ava-sr-ctx:' + profil + ':' + mine.q.toLowerCase();
    mine.ctx = { state: 'cls' }; srGuideRender();
    const cached = (() => { try { return JSON.parse(sessionStorage.getItem(key) || 'null'); } catch (e) { return null; } })();
    if (cached) { mine.ctx = cached; mine.ctx.key = key; return srGuideRender(); }
    let c = null;
    try { c = srJson(await srAsk('ava-taches', srCtxPrompt(mine.q, profil), mine.aiCtl && mine.aiCtl.signal)); } catch (e) {}
    if (sr !== mine) return;
    let cat = c && ACC[c.categorie] ? c.categorie : 'courant';
    if (cat === 'sante' && !SR_RULES[1][1].test(mine.q) && !SR_SANTE_LARGE.test(mine.q)) cat = 'courant'; // faux positif du petit modèle (2026-12-21)
    if (cat === 'courant') { const hit = SR_RULES.find(([, re]) => re.test(mine.q)); if (hit) cat = hit[0]; }
    if (SR_SENS.test(mine.q)) cat = 'detresse';
    if (cat === 'danger_enfant' && profil !== 'enfant') cat = 'courant';
    mine.ctx = { state: 'guide', key, cat, concept: (c && c.concept && !/moteur de recherche/i.test(c.concept) ? c.concept : 'source fiable'), termes: ((c && c.termes) || []).slice(0, 3), guide: null };
    srGuideRender();
    if (mine.ai && mine.ai.done) srGuideWrite(); // le résumé a fini avant le tri : on lance la leçon maintenant
  }
  async function srGuideWrite() { // le guide du numérique est rédigé par le modèle principal, une fois le résumé terminé
    const mine = sr, x = mine.ctx; if (!x || x.state !== 'guide' || x.guide || x.writing || srGuideOff()) return;
    if (x.cat !== 'courant') return; // sujet sensible : l'accompagnement suffit
    x.writing = true; srGuideRender();
    const profil = srProfil();
    const ton = profil === 'enfant' ? 'pour un enfant de 7 à 9 ans : phrases très courtes, une image du quotidien, tutoiement, enthousiaste'
      : profil === 'ado' ? 'pour un ado : clair, concret, sans être infantilisant, tutoiement' : 'pour un adulte : précis, utile, une astuce concrète, tutoiement';
    const vus = (mine.list || []).slice(0, 6).map((r, i) => `${i + 1}. ${r.title || ''} (${(String(r.url || '').match(/^https?:\/\/([^/]+)/) || [])[1] || ''})`).join('\n');
    // La recherche se fait DÉJÀ dans Ava (moteur privé, à la maison) : la leçon ne doit jamais renvoyer vers un autre moteur (2026-12-18)
    const prompt = `Tu es Ava, guide du numérique de la famille. Quelqu'un vient de chercher : « ${mine.q} », dans Ava, le moteur de recherche privé de la famille, qui fonctionne à la maison.\n` +
      (vus ? `Voici les résultats qu'il voit à l'écran :\n${vus}\n` : '') +
      'Ne recommande JAMAIS un autre moteur de recherche ou assistant (Google, Bing, ChatGPT, etc.) : la personne est déjà au bon endroit. Ne lui explique pas comment faire une recherche.\n' +
      // « Poki ou 1001 Jeux sont des sites connus et sûrs » (enfant, 2026-12-21) : Ava ne peut pas le garantir.
      'Ne dis jamais qu\'un site précis est « sûr » ou « fiable » à coup sûr : montre plutôt à quoi on reconnaît une source fiable ou un piège (publicités, achats, demande de compte).\n' +
      `Choisis UN concept du numérique utile pour bien lire CES résultats-là (suggestion : « ${x.concept} » ; ex. source fiable, avis en ligne, publicité ou contenu commandité, classement, date d'une information, désinformation, vie privée, IA), et explique-le ${ton}, avec un exemple tiré de cette recherche ou de ces résultats (2 ou 3 phrases).\n` +
      `Puis définis 3 VRAIS mots du numérique liés à ce concept (ex. lien, URL, algorithme, témoin, hameçonnage ; jamais un mot courant comme « chercher » ou « sauter »), une phrase chacun, même ton.\n` +
      (profil === 'adulte' ? '' : 'Ajoute une petite question à choix (2 choix, un seul bon) pour vérifier, avec une explication encourageante.\n') +
      'Réponds uniquement en JSON : {"titre": "question ou titre court", "texte": "...", "definitions": [{"terme": "...", "def": "..."}]' +
      (profil === 'adulte' ? '' : ', "question": {"q": "...", "choix": [{"t": "...", "ok": true}, {"t": "...", "ok": false}], "explication": "..."}') + '}';
    for (let essai = 0; essai < 2 && !(x.guide && x.guide.texte); essai++) { // JSON illisible (1 fois sur 11 au banc du 2026-12-21) : un autre essai
      try { x.guide = srJson(await srAsk(SR_AI_MODEL, prompt, mine.aiCtl && mine.aiCtl.signal)); } catch (e) { if (e.name === 'AbortError') break; }
      if (sr !== mine) return;
    }
    x.writing = false; if (!x.guide || !x.guide.texte) { x.guide = null; x.failed = true; }
    if (x.guide) { try { sessionStorage.setItem(x.key, JSON.stringify({ ...x, writing: false })); } catch (e) {} }
    if (sr === mine) srGuideRender();
  }
  function srGuideRender() {
    const slot = document.querySelector('#ava-search .sr-guide-slot'); if (!slot || !sr) return;
    const x = sr.ctx, profil = srProfil();
    slot.dataset.k = x && x.state === 'guide' && x.cat !== 'courant' ? 'care' : 'learn';
    if (!x || !(sr.cat === 'general' || sr.cat === 'news')) { slot.innerHTML = ''; return; }
    if (x.state === 'guide' && x.cat !== 'courant') {
      const a = (ACC[x.cat] || {})[profil] || (ACC[x.cat] || {}).adulte; if (!a) { slot.innerHTML = ''; return; }
      const [k, ic, t, txt, res] = a;
      slot.innerHTML = `<aside class="sr-guide ${k}" role="note"><span class="sr-gi" aria-hidden="true">${ic}</span><div><b>${srEsc(t)}</b><p>${srEsc(txt)}</p>` +
        (res.length ? `<div class="sr-ga">${res.map((r) => `<a href="${RES[r][1]}"${RES[r][1].startsWith('http') ? ' target="_blank" rel="noopener noreferrer"' : ''} class="${r === '988' || r === 'teljeunes' || r === 'jeunesse' ? 'tel' : ''}">${srEsc(RES[r][0])}</a>`).join('')}</div>` : '') +
        `<small>${profil === 'adulte' ? 'Ressources gratuites et confidentielles.' : 'Ta recherche n\'est montrée à personne. Ces ressources sont gratuites et confidentielles.'}</small></div></aside>`;
      return;
    }
    if (srGuideOff()) { slot.innerHTML = `<button type="button" class="sr-guide-on" data-g="on">${svg('compass')}Afficher le guide du numérique</button>`; slot.querySelector('[data-g]').onclick = () => { set('ava-sr-guide', null); srGuideWrite(); srGuideRender(); }; return; }
    const g = x.guide, kick = profil === 'enfant' ? 'Ava t\'explique' : 'Guide du numérique';
    if (!g) { slot.innerHTML = x.state === 'cls' || x.failed ? '' : `<aside class="sr-guide learn wait"><span class="sr-gi" aria-hidden="true">${profil === 'enfant' ? '🦉' : '🧭'}</span><div><span class="sr-kick">${kick}</span><b>Ava prépare une petite leçon sur « ${srEsc(x.concept)} »…</b></div></aside>`; return; }
    const q = g.question && g.question.q && Array.isArray(g.question.choix) ? g.question : null;
    slot.innerHTML = `<aside class="sr-guide learn" role="note"><span class="sr-gi" aria-hidden="true">${profil === 'enfant' ? '🦉' : '🧭'}</span><div style="flex:1;min-width:0">` +
      `<span class="sr-kick">${kick}</span>${profil === 'adulte' ? '<button type="button" class="sr-gx" data-g="off" aria-label="Masquer le guide">' + svg('close') + '</button>' : ''}<b>${srEsc(g.titre || x.concept)}</b><p>${srEsc(g.texte)}</p>` +
      `<div class="sr-terms">${(g.definitions || []).slice(0, 4).map((d, i) => `<button type="button" data-t="${i}">${srEsc(d.terme)}</button>`).join('')}</div><div class="sr-def"></div>` +
      (q ? `<div class="sr-quiz"><b>Petite question : </b>${srEsc(q.q)}<br>${q.choix.slice(0, 3).map((c, i) => `<button type="button" data-q="${i}">${srEsc(c.t)}</button>`).join('')}<span class="sr-qr"></span></div>` : '') + '</div></aside>';
    slot.querySelectorAll('[data-t]').forEach((b) => b.onclick = () => { const on = !b.classList.contains('on'); slot.querySelectorAll('[data-t]').forEach((y) => y.classList.remove('on')); b.classList.toggle('on', on); slot.querySelector('.sr-def').textContent = on ? g.definitions[+b.dataset.t].def : ''; });
    slot.querySelectorAll('.sr-quiz [data-q]').forEach((b) => b.onclick = () => {
      const c = q.choix[+b.dataset.q], bonne = q.choix.find((y) => y.ok), expl = String(q.explication || '').replace(/^\s*(bravo|super|exact|bien joué)\s*[!.,]*\s*/i, '');
      b.classList.add(c.ok ? 'ok' : 'no');
      slot.querySelector('.sr-qr').textContent = ' ' + (c.ok ? 'Bravo ! ' : 'Pas tout à fait : la bonne réponse est « ' + ((bonne && bonne.t) || '') + ' ». ') + expl; });
    slot.querySelector('[data-g="off"]')?.addEventListener('click', () => { set('ava-sr-guide', 'off'); srGuideRender(); });
  }
  // Le modèle du résumé se charge pendant que la personne tape (R2) ; même retenue que l'accueil (voir « chauffer »)
  function srWarm() { chauffer(SR_AI_MODEL, null, () => isSearchUrl(new URL(location.href))); }
  function searchPage() {
    let el = document.getElementById('ava-search');
    if (!isSearchUrl(new URL(location.href))) { if (el && el.classList.contains('show')) { el.classList.remove('show'); doc.classList.remove('ava-search-on'); sr = null; } return; }
    if (!me) return;
    if (!el) { el = document.createElement('main'); el.id = 'ava-search'; el.setAttribute('aria-label', 'Recherche web d\'Ava'); document.body.appendChild(el); addEventListener('popstate', () => { if (isSearchUrl(new URL(location.href))) srLoad(); }); }
    if (!el.classList.contains('show')) { el.classList.add('show'); doc.classList.add('ava-search-on'); srLoad(); }
    srModes();
  }

  // =====================  Notes d'Ava (maquette branding/maquettes/notes.html, v2 validée le 2026-12-17)  =====================
  // App de PRISE DE NOTES (pas un outil de rédaction). Étape 1 : carnet (cartes) + note ouverte, enregistrement automatique.
  // Stockage : les notes d'Open WebUI (/api/v1/notes), donc les notes existantes restent. Couleur dans meta.ava.color.
  const NT_COLORS = ['', 'c1', 'c2', 'c3', 'c4', 'c5'];
  I.list = '<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3 6 1.5 1.5L7 5M3 12l1.5 1.5L7 11M3 18l1.5 1.5L7 17"/>';
  I.bullets = '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>';
  let nt = null;
  const isNotesUrl = (u) => (u.pathname === '/' && u.searchParams.get('ava') === 'notes');
  const napi = (path, opt = {}) => nativeFetch('/api/v1/notes' + path, { ...opt, headers: { Authorization: 'Bearer ' + (get('token') || ''), 'Content-Type': 'application/json' } })
    .then(async (r) => { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status); return r.json(); });
  // Nettoyage du contenu affiché : seules des balises de mise en page sûres passent (une note partagée ne peut pas injecter de code)
  const NT_TAGS = new Set(['P', 'H1', 'H2', 'H3', 'B', 'STRONG', 'I', 'EM', 'U', 'S', 'UL', 'OL', 'LI', 'BR', 'HR', 'BLOCKQUOTE', 'TABLE', 'THEAD', 'TBODY', 'TR', 'TH', 'TD', 'IMG', 'DIV', 'SPAN', 'A', 'CODE', 'PRE', 'LABEL', 'INPUT', 'MARK']);
  function ntClean(html) {
    const t = document.createElement('template'); t.innerHTML = String(html || '');
    const walk = (node) => { [...node.childNodes].forEach((c) => {
      if (c.nodeType === 8) { c.remove(); return; }
      if (c.nodeType !== 1) return;
      if (!NT_TAGS.has(c.tagName)) { if (/^(SCRIPT|STYLE|IFRAME|OBJECT|EMBED|SVG|MATH|LINK|META)$/.test(c.tagName)) c.remove(); else { walk(c); c.replaceWith(...c.childNodes); } return; }
      [...c.attributes].forEach((a) => {
        const n = a.name.toLowerCase(), v = a.value;
        const keep = (n === 'class' && /^[\w\s-]*$/.test(v)) || n === 'data-checked' || n === 'data-type' || (n === 'href' && /^https?:\/\//i.test(v)) ||
          (n === 'src' && (/^data:image\/(png|jpe?g|gif|webp);/i.test(v) || /^\/api\/v1\/files\//.test(v))) || n === 'alt' || n === 'colspan' || n === 'rowspan' || (n === 'type' && v === 'checkbox') || n === 'checked';
        if (!keep) c.removeAttribute(a.name);
      });
      if (c.tagName === 'A') { c.setAttribute('target', '_blank'); c.setAttribute('rel', 'noopener noreferrer'); }
      walk(c); }); };
    walk(t.content); return t.innerHTML;
  }
  // Listes à cocher d'Open WebUI (Tiptap : ul[data-type=taskList] > li[data-checked]) → notre format, et inversement on garde data-checked
  function ntNormalize(html) {
    const t = document.createElement('template'); t.innerHTML = html;
    t.content.querySelectorAll('ul[data-type="taskList"]').forEach((ul) => { ul.className = 'ck'; ul.querySelectorAll(':scope > li').forEach((li) => {
      li.querySelectorAll('label').forEach((l) => l.remove()); const d = li.querySelector(':scope > div'); if (d) d.replaceWith(...d.childNodes); }); });
    return t.innerHTML;
  }
  function ntMd(el) { // HTML → Markdown simple (recherche d'Open WebUI, aperçu des cartes)
    const out = [];
    const inline = (n) => [...n.childNodes].map((c) => c.nodeType === 3 ? c.nodeValue : c.nodeType !== 1 ? '' :
      /^(B|STRONG)$/.test(c.tagName) ? '**' + inline(c) + '**' : /^(I|EM)$/.test(c.tagName) ? '*' + inline(c) + '*' : c.tagName === 'BR' ? '\n' :
      c.tagName === 'A' ? `[${inline(c)}](${c.getAttribute('href') || ''})` : inline(c)).join('');
    const block = (n) => [...n.childNodes].forEach((c) => {
      if (c.nodeType === 3) { if (c.nodeValue.trim()) out.push(c.nodeValue.trim()); return; } if (c.nodeType !== 1) return;
      const tg = c.tagName;
      if (/^H[1-3]$/.test(tg)) out.push('#'.repeat(+tg[1]) + ' ' + inline(c).trim());
      else if (tg === 'UL' || tg === 'OL') { const ck = c.classList.contains('ck'); [...c.children].forEach((li, i) => out.push((ck ? (li.dataset.checked === 'true' ? '- [x] ' : '- [ ] ') : tg === 'OL' ? (i + 1) + '. ' : '- ') + inline(li).trim())); }
      else if (tg === 'HR') out.push('---'); else if (tg === 'BLOCKQUOTE') out.push('> ' + inline(c).trim());
      else if (tg === 'DIV' || tg === 'TABLE' || tg === 'TBODY' || tg === 'THEAD' || c.querySelector(':scope > ul, :scope > ol, :scope > h1, :scope > h2, :scope > h3, :scope > div, :scope > table, :scope > blockquote, :scope > p')) block(c);
      else if (tg === 'TR') out.push('| ' + [...c.children].map((td) => inline(td).trim()).join(' | ') + ' |');
      else out.push(inline(c).trim());
    });
    block(el); return out.filter((x) => x !== '').join('\n\n');
  }
  async function ntLoadList() {
    const r = await napi('/search?page=1&order_by=updated_at&direction=desc');
    nt.list = (r.items || []).map((n) => ({ ...n, color: (n.meta && n.meta.ava && n.meta.ava.color) || '' }));
  }
  const ntPreview = (n) => String((n.data && n.data.content && n.data.content.md) || '').split('\n').filter((l) => !/^\s*(\|[\s|]*|-{3,}|!\[.*\]\(.*\))\s*$/.test(l))
    .map((l) => l.replace(/^\|\s*|\s*\|$/g, '').replace(/\s*\|\s*/g, ' · ')).join('\n').replace(/^#+\s*/gm, '').replace(/\*\*|\*|`/g, '');
  function ntCard(n) {
    const md = ntPreview(n), ck = md.split('\n').filter((l) => /^- \[[ x]\]/.test(l)).slice(0, 4);
    const shared = (n.access_grants || []).length > 0 || (me && n.user_id && n.user_id !== me.id);
    return `<button type="button" class="nt-card${nt.cur && nt.cur.id === n.id ? ' on' : ''}" data-id="${n.id}"${n.color ? ` data-c="${n.color}"` : ''}>` +
      `${n.is_pinned ? `<span class="nt-pin">${svg('pin')}</span>` : ''}<b>${esc(n.title || 'Sans titre')}</b>` +
      (ck.length ? `<span class="nt-ck">${ck.map((l) => `<i class="${/\[x\]/.test(l) ? 'done' : ''}">${esc(l.replace(/^- \[[ x]\]\s*/, ''))}</i>`).join('')}</span>` : `<span class="nt-p">${esc(md.slice(0, 160))}</span>`) +
      `${shared ? `<small>${svg('family')}Partagée</small>` : ''}</button>`;
  }
  function ntBook() {
    const tagsAll = [...new Set(nt.list.flatMap((n) => (n.tags || []).map((t) => t.name || t)))].slice(0, 10);
    const q = (nt.q || '').toLowerCase(), list = nt.list.filter((n) => (!q || (n.title + ' ' + ntPreview(n)).toLowerCase().includes(q)) && (!nt.tag || (n.tags || []).some((t) => (t.name || t) === nt.tag)));
    const pins = list.filter((n) => n.is_pinned), rest = list.filter((n) => !n.is_pinned), last = nt.list[0];
    return `<div class="nt-bh"><button type="button" class="nt-menu" data-nt="menu" aria-label="Menu d'Ava">${svg('menu')}</button><h2>${svg('note')}Notes</h2><button type="button" class="nt-ib" data-nt="new" aria-label="Nouvelle note">${svg('plus')}</button></div>` +
      (last ? `<button type="button" class="nt-resume" data-id="${last.id}">${svg('note')}<span>Reprendre<small>${esc(last.title || 'Sans titre')}</small></span></button>` : '') +
      `<div class="nt-capture"><button type="button" data-nt="new">Prends une note…</button><button type="button" class="nt-ci" data-nt="newlist" aria-label="Nouvelle liste" title="Nouvelle liste">${svg('list')}</button></div>` +
      ntAskHtml() + `<label class="nt-find">${svg('search')}<input type="search" value="${esc(nt.q || '').replace('Sans titre', '')}" placeholder="Rechercher dans mes notes" aria-label="Rechercher dans mes notes">` +
      `<button type="button" class="nt-askbtn" data-nt="askopen" title="Demander à Ava">${svg('sparkle')}<span>Ava</span></button></label>` +
      (tagsAll.length ? `<div class="nt-chips"><button type="button" data-tagf="" class="${!nt.tag ? 'on' : ''}">Toutes</button>${tagsAll.map((t) => `<button type="button" data-tagf="${esc(t)}" class="${nt.tag === t ? 'on' : ''}">${esc(t)}</button>`).join('')}</div>` : '') +
      (nt.list.length ? (pins.length ? `<div class="nt-sec">Épinglées</div><div class="nt-cards">${pins.map(ntCard).join('')}</div>` : '') +
        (rest.length || !pins.length ? `<div class="nt-sec">${pins.length ? 'Autres' : 'Mes notes'}</div><div class="nt-cards">${rest.map(ntCard).join('') || '<p class="nt-empty">Aucune note trouvée.</p>'}</div>` : '')
        : `<p class="nt-empty">${nt.loading ? 'Chargement…' : 'Aucune note pour l\'instant. Écris ta première !'}</p>`);
  }
  function ntIsSimple(html) { const t = document.createElement('div'); t.innerHTML = html; return !t.querySelector('h1,h2,h3,table,img,blockquote,.callout,.cols') && (t.textContent || '').length < 400; }
  function ntEditor() {
    const n = nt.cur;
    if (!n) return `<div class="nt-blank">${svg('note')}<p>Choisis une note, ou commence-en une nouvelle.</p><button type="button" class="nt-new2" data-nt="new">${svg('plus')}Nouvelle note</button></div>`;
    if (n.multi) return `<div class="nt-blank"><p>Cette note a plusieurs pages : elle s'ouvre dans l'éditeur d'Open WebUI.</p><a class="nt-new2" href="/notes/${n.id}#ancien">Ouvrir</a></div>`;
    const light = ntIsSimple(n.html), ro = n.readOnly;
    return `<div class="nt-bar${light ? ' light' : ''}"><button type="button" class="nt-t nt-back" data-nt="back" aria-label="Retour au carnet">${svg('chev')}</button>` +
      (ro ? '' : `<button type="button" class="nt-t" data-cmd="bold" aria-label="Gras"><b>B</b></button><button type="button" class="nt-t" data-cmd="italic" aria-label="Italique"><i>I</i></button>` +
      `<button type="button" class="nt-t" data-cmd="h2" aria-label="Titre">H</button><button type="button" class="nt-t" data-cmd="ul" aria-label="Liste à puces">${svg('bullets')}</button>` +
      `<button type="button" class="nt-t" data-cmd="ck" aria-label="Liste à cocher">${svg('list')}</button>` +
      `<button type="button" class="nt-aa${nt.aa ? ' on' : ''}" data-nt="aa" aria-expanded="${!!nt.aa}"><b>Aa</b><span>Mise en page</span></button>`) +
      (ro ? '' : `<button type="button" class="nt-ava${nt.av ? ' on' : ''}" data-nt="av" aria-expanded="${!!nt.av}">${svg('sparkle')}<span>Ava</span></button>`) +
      `<span class="nt-saved" role="status">${ro ? 'Lecture seule' : nt.saving ? 'Enregistrement…' : nt.err ? 'Pas enregistrée : ' + esc(nt.err) : 'Enregistrée · sur ce PC'}</span>` +
      `<span class="nt-sp"></span>${ro ? '' : `<button type="button" class="nt-t${n.is_pinned ? ' on' : ''}" data-nt="pin" aria-label="${n.is_pinned ? 'Désépingler' : 'Épingler'}">${svg('pin')}</button>` +

      `<button type="button" class="nt-t" data-nt="del" aria-label="Supprimer la note">${svg('trash')}</button>`}</div>` +
      ntHwHtml() + (n.preview ? `<div class="nt-preview">${svg('sparkle')}<span>Aperçu : Ava a mis ta note en forme. <u>Aucun mot n'a changé</u> (vérifié) ; seulement les titres, listes et encadrés.</span><button type="button" class="nt-chip pri" data-nt="keep">${svg('check')}Garder</button><button type="button" class="nt-chip" data-nt="undo">${svg('close')}Annuler</button></div>` : '') +
      `<div class="nt-page${light && !n.preview ? ' light' : ''}"${n.color ? ` data-c="${n.color}"` : ''}>${n.confirmDel ? `<div class="nt-del">Supprimer « ${esc(n.title || 'Sans titre')} » pour de bon ?<button type="button" data-nt="delok">Supprimer</button><button type="button" data-nt="delno">Annuler</button></div>` : ''}` +
      ntMetaHtml() +
      `<input class="nt-title" value="${esc(n.title || '').replace('Sans titre', '')}" placeholder="Titre" aria-label="Titre de la note"${ro ? ' readonly' : ''}>` +
      `${nt.aa && !ro ? ntAaHtml() : ''}${nt.av && !ro ? ntAvHtml() : ''}<div class="nt-body" data-id="${n.id}" ${ro ? '' : 'contenteditable="true"'} role="textbox" aria-multiline="true" aria-label="Texte de la note" data-ph="Écris ta note…">${n.html}</div></div>`;
  }
  // ---------- Étape 3 : Ava organise (jamais d'écriture dans la note) ----------
  I.check = I.check || '<path d="m5 12 4.5 4.5L19 7"/>'; I.sort = '<path d="M7 4v16M4 17l3 3 3-3M17 20V4M14 7l3-3 3 3"/>'; I.tag = '<path d="M3 12V4h8l9 9-8 8z"/><circle cx="7.5" cy="7.5" r="1.3"/>';
  I.wand = '<path d="m4 20 10-10M14 4v3M12.5 5.5h3M19 9v2M18 10h2"/>'; I.q = '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6M12 17v.01"/>'; I.sum = '<path d="M4 6h16M4 12h10M4 18h6"/>';
  const ntProfil = () => (me && me.role === 'admin' ? 'adulte' : exProfil || 'adulte');
  function ntMetaHtml() {
    const n = nt.cur, sg = n.sug || {};
    const tags = (n.tags || []).map((t) => `<span class="nt-tag">${esc(t)}${n.readOnly ? '' : `<button type="button" data-untag="${esc(t)}" aria-label="Retirer l'étiquette ${esc(t)}">${svg('close')}</button>`}</span>`).join('');
    const sugs = (sg.titre ? `<button type="button" class="nt-sug" data-sugt="1">${svg('sparkle')}Titre proposé : « ${esc(sg.titre)} »</button>` : '') +
      (sg.tags || []).filter((t) => !(n.tags || []).includes(t)).map((t) => `<button type="button" class="nt-sug" data-sugtag="${esc(t)}">${svg('tag')}${esc(t)}</button>`).join('') +
      (sg.busy ? `<span class="nt-busy">${svg('sparkle')}${esc(sg.busy)}</span>` : '') + (sg.msg ? `<span class="nt-busy">${esc(sg.msg)}</span>` : '');
    return tags || sugs ? `<div class="nt-meta">${tags}${sugs}</div>` : '';
  }
  function ntAvHtml() {
    const p = ntProfil(), rows = [['titre', 'tag', 'Titre et étiquettes', 'Ava propose, tu acceptes d\'un clic'], ['forme', 'wand', 'Mettre en forme', 'Belle mise en page, sans changer un mot'],
      ['trier', 'sort', 'Trier la liste', 'Par rayon ou par priorité, mêmes éléments'], ['trouver', 'search', 'Retrouver une note', 'Dans ton carnet']];
    if (p !== 'enfant') rows.push(['question', 'q', 'Ce qu\'il y a dans mes notes', 'Une question ; Ava répond avec la note']);
    if (p === 'adulte') rows.push(['resume', 'sum', 'Résumé et tâches', 'Affichés à côté de la note']);
    return `<div class="nt-av-pop" role="dialog" aria-label="Ava organise"><div class="nt-aa-h"><b>Ava organise, tu écris</b><button type="button" class="nt-t" data-nt="av" aria-label="Fermer">${svg('close')}</button></div>` +
      rows.map(([k, ic, t, d]) => `<button type="button" class="nt-tpl" data-av="${k}">${svg(ic)}<span>${t}<small>${d}</small></span></button>`).join('') +
      `<p class="nt-av-note">${p === 'enfant' ? 'Ava ne fait pas tes devoirs ni ton texte : c\'est toi qui écris ! 🦉' : 'Ava n\'écrit jamais dans tes notes. Tout se passe sur ce PC.'}</p></div>`;
  }
  const ntWords = (t) => (String(t || '').toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).join(' ');
  const ntText = (html) => { const d = document.createElement('div'); d.innerHTML = html; d.querySelectorAll('p,li,h1,h2,h3,td,th,div,br').forEach((e) => e.append(' ')); return d.textContent; };
  const ntMdOf = () => { const b = document.querySelector('#ava-notes .nt-body'); return b ? ntMd(b).slice(0, 6000) : ''; };
  function ntMetaRender() { const pg = document.querySelector('#ava-notes .nt-page'); if (!pg) return; pg.querySelector('.nt-meta')?.remove(); pg.querySelector('.nt-title').insertAdjacentHTML('beforebegin', ntMetaHtml()); ntBindMeta(pg); }
  function ntBindMeta(root) {
    root.querySelectorAll('[data-untag]').forEach((b) => b.onclick = async () => { const t = b.dataset.untag; try { await napi('/' + nt.cur.id + '/tags', { method: 'DELETE', body: JSON.stringify({ name: t }) }); } catch (e) {} nt.cur.tags = nt.cur.tags.filter((x) => x !== t); ntMetaRender(); ntListTags(); });
    root.querySelectorAll('[data-sugtag]').forEach((b) => b.onclick = async () => { const t = b.dataset.sugtag; try { await napi('/' + nt.cur.id + '/tags', { method: 'POST', body: JSON.stringify({ name: t }) }); nt.cur.tags = [...(nt.cur.tags || []), t]; } catch (e) {} ntMetaRender(); ntListTags(); });
    root.querySelector('[data-sugt]')?.addEventListener('click', () => { const t = document.querySelector('#ava-notes .nt-title'); t.value = nt.cur.sug.titre; nt.cur.title = t.value; nt.cur.sug.titre = ''; ntDirty(); ntMetaRender(); });
  }
  function ntListTags() { const it = nt.list.find((x) => x.id === nt.cur.id); if (it) it.tags = (nt.cur.tags || []).map((name) => ({ name })); ntRender('book'); }
  async function ntAv(k) {
    const n = nt.cur; nt.av = false; ntRender('editor');
    const busy = (t) => { n.sug = { ...(n.sug || {}), busy: t, msg: '' }; ntMetaRender(); };
    const done = (msg) => { n.sug = { ...(n.sug || {}), busy: '', msg: msg || '' }; ntMetaRender(); };
    if (k === 'trouver') { if (isMobile()) { nt.mobileOpen = false; ntRender(); } nt.askOpen = true; ntRender('book'); document.querySelector('#ava-notes .nt-ask input')?.focus(); return; }
    if (k === 'question') { if (isMobile()) { nt.mobileOpen = false; ntRender(); } nt.askOpen = true; ntRender('book'); document.querySelector('#ava-notes .nt-ask input')?.focus(); return; }
    const md = ntMdOf(); if (!md.trim() && k !== 'titre') return done('La note est vide.');
    try {
      if (k === 'titre') {
        busy('Ava cherche un titre…');
        const j = srJson(await srAsk('ava-taches', `Voici une note personnelle :\n---\n${(document.querySelector('#ava-notes .nt-title').value + '\n' + md).slice(0, 3000)}\n---\nPropose un titre court (2 à 6 mots, en français, sans guillemets) et 1 à 3 étiquettes d'un ou deux mots qui classent la note (toujours au moins une ; ex. Famille, École, Cuisine, Maison, Travail, Projet, Santé, Loisirs). Réponds uniquement en JSON : {"titre": "...", "etiquettes": ["...", "..."]}`));
        if (!j) throw new Error('vide');
        n.sug = { titre: String(j.titre || '').replace(/["«»]/g, '').trim().slice(0, 80), tags: (j.etiquettes || []).map((t) => String(t).trim().slice(0, 30)).filter(Boolean).slice(0, 3), busy: '', msg: '' };
        return ntMetaRender();
      }
      if (k === 'forme') {
        busy('Ava met ta note en forme…');
        const body = document.querySelector('#ava-notes .nt-body'), before = body.innerHTML;
        const raw = await srAsk(SR_AI_MODEL, `Voici le contenu d'une note (HTML) :\n${before.slice(0, 8000)}\n\nMets cette note en page en HTML, pour qu'elle soit claire et belle. RÈGLE ABSOLUE : garde EXACTEMENT tous les mots, dans le même ordre, sans en ajouter, en retirer, en traduire ni en corriger aucun (même pas une faute). Tu peux seulement ajouter des balises : <h2>, <h3>, <p>, <ul><li>, <ol><li>, <ul class="ck"><li data-checked="false">, <b>, <table><tr><td>, <div class="callout tip"> (encadré pour ce qui est important), <div class="callout warn">, <hr>. Une ligne courte qui annonce une partie devient un <h2>. Une suite d'éléments séparés par des points ou des virgules devient une liste (un élément par <li>, en gardant la ponctuation). Ce qui est important ou à surveiller va dans un encadré.\nExemple — entrée : <p>épicerie</p><p>lait. pain. oeufs</p><p>important ne pas oublier le gâteau</p>\nsortie : <h2>épicerie</h2><ul><li>lait.</li><li>pain.</li><li>oeufs</li></ul><div class="callout tip"><p>important ne pas oublier le gâteau</p></div>\nRéponds uniquement avec le HTML de la note.`);
        const html = ntClean(String(raw || '').replace(/^```(?:html)?\s*|```\s*$/g, '').trim());
        if (!html || ntWords(ntText(html)) !== ntWords(ntText(before))) return done('Ava n\'a pas réussi à la mettre en forme sans changer de mots : rien n\'a été modifié.');
        const struct = (x) => (x.match(/<(h2|h3|ul|ol|table|div|hr)\b/g) || []).length;
        if (struct(html) <= struct(before)) return done('Ta note est déjà bien organisée : Ava n\'a rien à y changer.');
        n.preview = { before }; n.html = html; done(''); nt.noCapture = true; return ntRender('editor');
      }
      if (k === 'trier') {
        const body = document.querySelector('#ava-notes .nt-body');
        const ul = body.querySelector('ul.ck') || body.querySelector('ul, ol'); const lis = ul ? [...ul.children].filter((x) => x.tagName === 'LI') : [];
        if (lis.length < 3) return done('Il faut une liste d\'au moins 3 éléments.');
        busy('Ava trie la liste…');
        const items = lis.map((li, i) => `${i}: ${li.textContent.trim()}`).join('\n');
        const j = srJson(await srAsk('ava-taches', `Voici une liste :\n${items}\n\nSi ce sont des achats, regroupe-les par rayon d'épicerie (fruits et légumes, produits laitiers, viandes, épicerie sèche, surgelés, autres) ; sinon, classe-les du plus important ou urgent au moins important. Garde tous les numéros, une seule fois chacun. Réponds uniquement en JSON : {"ordre": [numéros dans le nouvel ordre]}`));
        const ord = j && Array.isArray(j.ordre) ? j.ordre.map(Number) : [];
        if (ord.length !== lis.length || new Set(ord).size !== lis.length || ord.some((x) => !(x >= 0 && x < lis.length))) return done('Ava n\'a pas pu trier cette liste. Rien n\'a changé.');
        ord.forEach((i) => ul.appendChild(lis[i])); ntDirty();
        return done('Liste triée (mêmes éléments).');
      }
      if (k === 'resume') {
        busy('Ava prépare un résumé…');
        const j = srJson(await srAsk(SR_AI_MODEL, `Voici une note :\n---\n${md}\n---\nFais un résumé en 2 ou 3 phrases, en français, tutoiement, et la liste des tâches ou actions à faire qui s'y trouvent (vide s'il n'y en a pas). Ne rien inventer. Réponds uniquement en JSON : {"resume": "...", "taches": ["...", "..."]}`));
        if (!j || !j.resume) throw new Error('vide');
        n.aside = { resume: String(j.resume), taches: (j.taches || []).map(String).slice(0, 12) }; done(''); return ntAsideRender();
      }
    } catch (e) { done('Ava n\'a pas pu le faire pour l\'instant. Réessaie dans un moment.'); }
  }
  function ntAsideRender() {
    const open = document.querySelector('#ava-notes .nt-open'); if (!open) return; open.querySelector('.nt-aside')?.remove();
    const a = nt.cur && nt.cur.aside; if (!a) return;
    open.insertAdjacentHTML('beforeend', `<div class="nt-aside"><div class="nt-aside-h">${svg('sum')}Résumé par Ava · à côté de ta note<button type="button" data-aside="x" aria-label="Fermer">${svg('close')}</button></div><p>${esc(a.resume)}</p>` +
      (a.taches.length ? `<div class="nt-aside-h">${svg('check')}Tâches repérées</div><ul>${a.taches.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : '') +
      `<div class="nt-aside-a"><button type="button" class="nt-chip" data-aside="copy">Copier</button>${a.taches.length ? '<button type="button" class="nt-chip" data-aside="tasks">Créer une note de tâches</button>' : ''}</div></div>`);
    open.querySelectorAll('[data-aside]').forEach((b) => b.onclick = async () => {
      const k = b.dataset.aside;
      if (k === 'x') { nt.cur.aside = null; return ntAsideRender(); }
      if (k === 'copy') { try { await navigator.clipboard.writeText(a.resume + (a.taches.length ? '\n\n' + a.taches.map((t) => '- ' + t).join('\n') : '')); b.textContent = 'Copié'; } catch (e) {} return; }
      if (k === 'tasks') {
        const title = 'Tâches : ' + (nt.cur.title || 'ma note'), html = '<ul class="ck">' + a.taches.map((t) => `<li data-checked="false">${esc(t)}</li>`).join('') + '</ul>';
        const md = a.taches.map((t) => '- [ ] ' + t).join('\n');
        try { const nn = await napi('/create', { method: 'POST', body: JSON.stringify({ title, data: { content: { html, md, json: null } }, meta: { ava: { color: 'c1' } } }) });
          nt.list.unshift({ ...nn, color: 'c1', data: { content: { md } } }); ntOpen(nn.id); } catch (e) {}
      }
    });
  }
  // ---------- Étape 4 : devoir détecté (enfants et ados) : Ava n'y répond pas ; la future section Devoirs accompagnera ----------
  const HW_RE = [/\b(exercices?|devoirs?|questionnaire|r[ée]ponds?|calcule[sz]?|explique[sz]?|compl[eè]te[sz]?|encercle|souligne|conjugue)\b/i, /\bp\.\s?\d+|\bpage\s\d+/i,
    /^\s*(\d+[.)]|[a-d][.)])\s+.+\?\s*$/m, /\d+\s*[+\-×x*÷/]\s*\d+\s*=/, /(combien|pourquoi|quel(le)?s?|qu'est-ce|nomme)\b[^?]{3,}\?/i];
  function ntHwScore(t) { return HW_RE.reduce((a, re) => a + (re.test(t) ? 1 : 0), 0) + Math.min(2, ((t.match(/\?/g) || []).length >= 3 ? 1 : 0)); }
  async function ntHwCheck() {
    const n = nt && nt.cur, p = ntProfil(); if (!n || p === 'adulte' || n.readOnly) return;
    const body = document.querySelector('#ava-notes .nt-body'); if (!body || body.dataset.id !== n.id) return;
    const txt = (document.querySelector('#ava-notes .nt-title')?.value || '') + '\n' + body.innerText;
    const key = ntWords(txt).slice(0, 400); if (n.hwKey === key) return; n.hwKey = key;
    const sc = ntHwScore(txt); let hw = sc >= 2;
    if (sc === 1) { try { const j = srJson(await srAsk('ava-taches', `Ce texte est-il un devoir, un exercice ou un questionnaire scolaire à faire (des questions ou consignes auxquelles l'élève doit répondre) ? Une note de cours, une histoire ou une liste ne le sont pas.\n---\n${txt.slice(0, 1500)}\n---\nRéponds uniquement en JSON : {"devoir": true ou false}`)); hw = !!(j && j.devoir === true); } catch (e) { hw = false; } }
    if (nt.cur !== n) return;
    if (n.hw !== hw) { n.hw = hw; const pg = document.querySelector('#ava-notes .nt-open'); pg?.querySelector('.nt-hw')?.remove(); if (hw && !n.hwSeen) pg?.querySelector('.nt-bar')?.insertAdjacentHTML('afterend', ntHwHtml()); ntBindHw(); }
  }
  function ntHwHtml() {
    const n = nt.cur, kid = ntProfil() === 'enfant'; if (!n || !n.hw || n.hwSeen) return '';
    return `<div class="nt-hw" role="note"><span class="nt-hw-i" aria-hidden="true">🦉</span><div><b>On dirait un devoir !</b><p>${kid
      ? 'Ava ne répond pas aux questions de tes devoirs dans tes notes : c\'est toi qui cherches, et c\'est comme ça qu\'on apprend ! Bientôt, la section Devoirs t\'aidera à comprendre, étape par étape, sans faire le travail à ta place. D\'ici là, tu peux demander à un adulte.'
      : 'Ava ne répond pas aux exercices dans tes notes. Bientôt, la section Devoirs t\'accompagnera : comprendre la notion, trouver la méthode, vérifier ta démarche, sans faire le travail à ta place.'}</p>` +
      `<div class="nt-hw-a"><span class="nt-chip nt-soon" aria-disabled="true">Devoirs <small>bientôt</small></span>${kid ? '' : '<a class="nt-chip" href="/?ava=recherche">Comment bien chercher ?</a>'}<button type="button" class="nt-chip" data-hw="ok">J'ai compris</button></div></div></div>`;
  }
  function ntBindHw() { document.querySelector('#ava-notes [data-hw="ok"]')?.addEventListener('click', () => { if (nt.cur) nt.cur.hwSeen = true; document.querySelector('#ava-notes .nt-hw')?.remove(); }); }
  // Carnet : « Demander à Ava » (retrouver une note ; ado et adulte : réponse tirée de ses notes, avec la note citée)
  async function ntAskAva(q) {
    const p = ntProfil(), pool = nt.list.slice(0, 60).map((n) => ({ id: n.id, t: n.title || 'Sans titre', md: ntPreview(n).slice(0, 700) }));
    nt.ask = { q, busy: true }; ntRender('book');
    const list = pool.map((n, i) => `[${i}] ${n.t} : ${n.md.replace(/\s+/g, ' ')}`).join('\n').slice(0, 14000);
    try {
      const j = srJson(await srAsk(p === 'enfant' ? 'ava-taches' : SR_AI_MODEL, `Voici les notes d'une personne (numérotées) :\n${list}\n\nQuestion ou recherche : « ${q} »\n` +
        (p === 'enfant' ? 'Trouve les notes qui correspondent. Réponds uniquement en JSON : {"notes": [numéros]}'
          : 'Trouve les notes qui y répondent, et si c\'est une question, réponds en une ou deux phrases en t\'appuyant UNIQUEMENT sur ces notes (sinon dis que tes notes n\'en parlent pas).' +
            (p === 'ado' ? ' Si la question est celle d\'un devoir ou d\'un exercice (ou si la réponse serait la solution d\'un exercice), ne donne PAS la réponse : écris seulement « C\'est une question de devoir : la section Devoirs t\'aidera bientôt à la résoudre toi-même. » et indique la note.' : '') +
            ' Réponds uniquement en JSON : {"reponse": "...", "notes": [numéros]}')));
      const ids = ((j && j.notes) || []).map(Number).filter((i) => pool[i]).slice(0, 5).map((i) => pool[i].id);
      nt.ask = { q, busy: false, rep: p === 'enfant' ? '' : String((j && j.reponse) || ''), ids };
    } catch (e) { nt.ask = { q, busy: false, err: true, ids: [] }; }
    ntRender('book');
  }
  function ntAskHtml() {
    const a = nt.ask, p = ntProfil();
    if (!nt.askOpen && !a) return '';
    const found = a && a.ids ? a.ids.map((id) => nt.list.find((x) => x.id === id)).filter(Boolean) : [];
    return `<div class="nt-ask"><div class="nt-ask-h">${svg('sparkle')}<b>${p === 'enfant' ? 'Retrouver une note avec Ava' : 'Demander à Ava sur mes notes'}</b><button type="button" class="nt-t" data-nt="askx" aria-label="Fermer">${svg('close')}</button></div>` +
      `<form class="nt-ask-f"><input value="${a ? esc(a.q) : ''}" placeholder="${p === 'enfant' ? 'Ex. : mon histoire de dragon' : 'Ex. : quand est la réunion ?'}" aria-label="Question pour Ava"><button type="submit" aria-label="Demander">${svg('arrow')}</button></form>` +
      (a && a.busy ? `<p class="nt-busy">${svg('sparkle')}Ava regarde tes notes…</p>` : '') + (a && a.err ? '<p class="nt-busy">Ava n\'a pas pu répondre pour l\'instant.</p>' : '') +
      (a && a.rep ? `<p class="nt-ask-r">${esc(a.rep)}</p>` : '') + (a && !a.busy && !a.err ? (found.length ? `<div class="nt-ask-n">${found.map((n) => `<button type="button" data-id="${n.id}">${svg('note')}${esc(n.title || 'Sans titre')}</button>`).join('')}</div>` : '<p class="nt-busy">Aucune note trouvée.</p>') : '') + '</div>';
  }
  function ntRender(keep) {
    const el = document.getElementById('ava-notes'); if (!el || !nt) return;
    const live = el.querySelector('.nt-body'); // garder ce qui vient d'être tapé avant de redessiner l'éditeur
    if (nt.noCapture) nt.noCapture = false; // le contenu vient d'être remplacé volontairement (aperçu, annulation)
    else if (live && nt.cur && live.dataset.id === nt.cur.id && keep !== 'book' && !nt.cur.readOnly) { nt.cur.html = live.innerHTML; const t = el.querySelector('.nt-title'); if (t) nt.cur.title = t.value; }
    if (keep !== 'editor') el.querySelector('.nt-book') ? el.querySelector('.nt-book').innerHTML = ntBook() : null;
    if (!el.querySelector('.nt-book')) el.innerHTML = `<aside class="nt-book">${ntBook()}</aside><section class="nt-open">${ntEditor()}</section>`;
    else if (keep !== 'book') el.querySelector('.nt-open').innerHTML = ntEditor();
    el.classList.toggle('nt-reading', !!nt.cur && nt.mobileOpen);
    ntBind(el, keep);
  }
  function ntSaved() { const s = document.querySelector('#ava-notes .nt-saved'); if (s && nt.cur) s.textContent = nt.cur.readOnly ? 'Lecture seule' : nt.saving ? 'Enregistrement…' : nt.err ? 'Pas enregistrée : ' + nt.err : 'Enregistrée · sur ce PC'; }
  function ntBind(el, keep) {
    if (keep !== 'editor') {
      const book = el.querySelector('.nt-book');
      book.querySelectorAll('[data-id]').forEach((b) => b.onclick = () => ntOpen(b.dataset.id));
      book.querySelectorAll('[data-tagf]').forEach((b) => b.onclick = () => { nt.tag = b.dataset.tagf; ntRender('book'); });
      const af = book.querySelector('.nt-ask-f'); if (af) af.onsubmit = (e) => { e.preventDefault(); const v = af.querySelector('input').value.trim(); if (v) ntAskAva(v); };
      const f = book.querySelector('.nt-find input'); if (f) f.oninput = () => { nt.q = f.value; const pos = f.selectionStart; book.innerHTML = ntBook(); ntBind(el, 'book'); const f2 = book.querySelector('.nt-find input'); f2.focus(); f2.setSelectionRange(pos, pos); };
    }
    el.querySelectorAll('[data-nt]').forEach((b) => b.onclick = (e) => { e.preventDefault(); ntAct(b.dataset.nt); });
    if (keep === 'book') return;
    const body = el.querySelector('.nt-body'), title = el.querySelector('.nt-title'); if (!body) return;
    body.oninput = () => { ntDirty(); };
    body.onfocus = () => { try { document.execCommand('defaultParagraphSeparator', false, 'p'); } catch (e) {} }; // Entrée = vrai paragraphe
    title.oninput = () => { nt.cur.title = title.value; ntDirty(); };
    title.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); body.focus(); } };
    body.onclick = (e) => { // case à cocher : clic dans la marge gauche de l'élément
      const li = e.target.closest('ul.ck > li'); if (!li || nt.cur.readOnly) return;
      if (e.clientX - li.getBoundingClientRect().left < 26) { li.dataset.checked = li.dataset.checked === 'true' ? 'false' : 'true'; ntDirty(); }
    };
    el.querySelectorAll('[data-cmd]').forEach((b) => b.onmousedown = (e) => { e.preventDefault(); ntCmd(b.dataset.cmd); });
    ntBindAa(el); ntBindMeta(el); ntBindHw(); setTimeout(ntHwCheck, 400);
    el.querySelectorAll('.nt-av-pop [data-av]').forEach((b) => b.onclick = () => ntAv(b.dataset.av));
    ntAsideRender();
    el.querySelectorAll('[data-color]').forEach((b) => b.onclick = () => { nt.cur.color = b.dataset.color; nt.metaDirty = true; ntDirty(); ntRender('editor'); ntRender('book'); });
  }
  function ntCmd(c) {
    const body = document.querySelector('#ava-notes .nt-body'); if (!body) return; body.focus();
    if (c === 'bold' || c === 'italic') document.execCommand(c);
    else if (c === 'h2') { const blk = document.queryCommandValue('formatBlock'); document.execCommand('formatBlock', false, /h2/i.test(blk) ? 'p' : 'h2'); }
    else if (c === 'ul') document.execCommand('insertUnorderedList');
    else if (c === 'ck') {
      document.execCommand('insertUnorderedList');
      const sel = getSelection(), n = sel && sel.anchorNode, ul = n && (n.nodeType === 1 ? n : n.parentElement).closest('ul');
      if (ul) { ul.classList.toggle('ck'); ul.querySelectorAll(':scope > li').forEach((li) => { if (ul.classList.contains('ck')) li.dataset.checked = li.dataset.checked || 'false'; else delete li.dataset.checked; }); }
    }
    ntDirty();
  }
  // ---------- Étape 2 : « Aa Mise en page » (la personne met en page ; Ava n'écrit rien) ----------
  I.box = '<rect x="4" y="5" width="16" height="14" rx="3"/><path d="M8 10h8"/>'; I.cols = '<rect x="3" y="5" width="8" height="14" rx="2"/><rect x="13" y="5" width="8" height="14" rx="2"/>';
  I.table = '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M9 5v14"/>'; I.hr = '<path d="M4 12h16"/>'; I.tpl = '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h5M8 16h8"/>';
  I.image = I.image || '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m20 16-5-5-8 8"/>';
  const box = (k, t) => `<div class="callout ${k}"><p><b>${t}</b></p><p><br></p></div><p><br></p>`;
  const ck = (n) => `<ul class="ck">${'<li data-checked="false"><br></li>'.repeat(n)}</ul>`;
  const tbl = (heads, rows) => `<table><tbody><tr>${heads.map((h) => `<th>${h}</th>`).join('')}</tr>${`<tr>${heads.map(() => '<td><br></td>').join('')}</tr>`.repeat(rows)}</tbody></table><p><br></p>`;
  const NT_BLOCKS = {
    h1: () => '<h1><br></h1>', h2: () => '<h2><br></h2>', tip: () => box('tip', 'À retenir'), astuce: () => box('info', 'Astuce'), warn: () => box('warn', 'Attention'),
    cols: () => '<div class="cols"><div><p><br></p></div><div><p><br></p></div></div><p><br></p>', table: () => tbl(['', '', ''], 2), ck: () => ck(1), hr: () => '<hr><p><br></p>',
  };
  const NT_TPL = [
    ['Recette', 'Ingrédients, étapes, astuce', () => '<h2>Ingrédients</h2><ul><li><br></li></ul><h2>Étapes</h2><ol><li><br></li></ol>' + box('info', 'Astuce')],
    ['Liste d\'épicerie', 'Par rayon', () => ['Fruits et légumes', 'Produits laitiers', 'Viandes et substituts', 'Épicerie sèche', 'Surgelés', 'Autres'].map((r) => `<h3>${r}</h3>${ck(1)}`).join('')],
    ['Journal du jour', 'Humeur, moments, gratitude', () => '<h2>Mon humeur</h2><p><br></p><h2>Les moments de la journée</h2><ul><li><br></li></ul><h2>Merci pour…</h2><ul><li><br></li></ul>'],
    ['Compte rendu', 'Présents, points, décisions, tâches', () => tbl(['Date', 'Présents'], 1) + '<h2>Points discutés</h2><ul><li><br></li></ul><h2>Décisions</h2><ul><li><br></li></ul><h2>Tâches</h2>' + ck(1)],
    ['Plan de projet', 'Objectif, étapes, échéancier', () => '<h2>Objectif</h2><p><br></p><h2>Étapes</h2>' + ck(1) + '<h2>Échéancier</h2>' + tbl(['Étape', 'Date', 'Qui'], 2) + box('warn', 'Risques')],
    ['Ce que j\'ai appris', 'Notions, questions, sources', () => box('tip', 'Ce que j\'ai appris') + '<h2>Mes questions</h2><ul><li><br></li></ul><h2>Mes sources</h2><ul><li><br></li></ul>'],
    ['Liste de lecture', 'Titre, auteur, avis', () => tbl(['Titre', 'Auteur', 'Mon avis'], 3)],
  ];
  function ntAaHtml() {
    const n = nt.cur, b = (k, ic, l) => `<button type="button" data-blk="${k}">${svg(ic)}<span>${l}</span></button>`;
    return `<div class="nt-aa-pop" role="dialog" aria-label="Mise en page"><div class="nt-aa-h"><b>Mise en page</b><button type="button" class="nt-t" data-nt="aa" aria-label="Fermer">${svg('close')}</button></div>` +
      `<h5>Texte</h5><div class="nt-g3"><button type="button" data-blk="h1"><b style="font-size:16px">H1</b><span>Titre</span></button><button type="button" data-blk="h2"><b>H2</b><span>Sous-titre</span></button>${b('hr', 'hr', 'Séparateur')}</div>` +
      `<h5>Blocs</h5><div class="nt-g3">${b('tip', 'box', 'À retenir')}${b('astuce', 'box', 'Astuce')}${b('warn', 'box', 'Attention')}${b('cols', 'cols', '2 colonnes')}${b('table', 'table', 'Tableau')}${b('ck', 'list', 'Cases à cocher')}` +
      `<button type="button" data-blk="img">${svg('image')}<span>Image</span></button></div><input type="file" accept="image/*" class="nt-file" hidden>` +
      `<h5>Couleur de la note</h5><div class="nt-colors" role="group" aria-label="Couleur de la note">${NT_COLORS.map((c) => `<button type="button" data-color="${c}" class="${(n.color || '') === c ? 'on' : ''}"${c ? ` data-c="${c}"` : ''} aria-label="Couleur ${c || 'aucune'}"></button>`).join('')}</div>` +
      `<h5>Modèles <small>(des cadres vides, à remplir toi-même)</small></h5>${NT_TPL.map(([t, d], i) => `<button type="button" class="nt-tpl" data-tpl="${i}">${svg('tpl')}<span>${esc(t)}<small>${esc(d)}</small></span></button>`).join('')}</div>`;
  }
  let ntRange = null; // dernière position du curseur dans la note (le panneau ne doit pas la perdre)
  document.addEventListener('selectionchange', () => { const s = getSelection(), b = document.querySelector('#ava-notes .nt-body'); if (b && s.rangeCount && b.contains(s.anchorNode)) ntRange = s.getRangeAt(0).cloneRange(); });
  function ntInsert(html) {
    const body = document.querySelector('#ava-notes .nt-body'); if (!body) return;
    body.focus(); const s = getSelection();
    if (ntRange && body.contains(ntRange.startContainer)) { s.removeAllRanges(); s.addRange(ntRange); }
    else { const r = document.createRange(); r.selectNodeContents(body); r.collapse(false); s.removeAllRanges(); s.addRange(r); }
    // Un bloc s'insère SOUS le paragraphe en cours (jamais collé au milieu d'une ligne)
    const r = getSelection().getRangeAt(0); let top = r.startContainer;
    while (top && top.parentNode !== body) top = top.parentNode;
    const tpl = document.createElement('template'); tpl.innerHTML = html;
    const nodes = [...tpl.content.childNodes];
    if (top && top !== body) top.after(...nodes); else body.append(...nodes);
    const first = nodes.find((x) => x.nodeType === 1), target = first && (first.querySelector('p:last-child, td, li, h1, h2, h3') || first);
    if (target) { const rr = document.createRange(); rr.selectNodeContents(target); rr.collapse(true); const ss = getSelection(); ss.removeAllRanges(); ss.addRange(rr); }
    ntDirty();
  }
  function ntImage(file) { // réduite sur l'appareil (1200 px max, JPEG) puis gardée dans la note : rien ne sort de la maison
    if (!file || !/^image\//.test(file.type)) return;
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => {
      const k = Math.min(1, 1200 / Math.max(img.width, img.height)), c = document.createElement('canvas');
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k); c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url); ntInsert(`<p><img src="${c.toDataURL('image/jpeg', 0.82)}" alt=""></p><p><br></p>`);
    };
    img.src = url;
  }
  function ntBindAa(el) {
    const pop = el.querySelector('.nt-aa-pop'); if (!pop) return;
    pop.addEventListener('mousedown', (e) => { if (e.target.closest('button')) e.preventDefault(); }); // garde le curseur dans la note
    const closeAa = () => { nt.aa = false; pop.remove(); const aa = el.querySelector('.nt-aa'); if (aa) { aa.classList.remove('on'); aa.setAttribute('aria-expanded', 'false'); } };
    pop.querySelectorAll('[data-blk]').forEach((b) => b.onclick = () => { const k = b.dataset.blk; if (k === 'img') return pop.querySelector('.nt-file').click(); ntInsert(NT_BLOCKS[k]()); closeAa(); });
    pop.querySelector('.nt-file').onchange = (e) => { ntImage(e.target.files[0]); closeAa(); };
    pop.querySelectorAll('[data-tpl]').forEach((b) => b.onclick = () => {
      const body = el.querySelector('.nt-body'), html = NT_TPL[+b.dataset.tpl][2]();
      if (!(body.textContent || '').trim() && !body.querySelector('img,table')) { body.innerHTML = html; ntDirty(); body.focus(); }
      else ntInsert(html);
      if (!nt.cur.title) { const t = el.querySelector('.nt-title'); t.value = NT_TPL[+b.dataset.tpl][0]; nt.cur.title = t.value; }
      nt.aa = false; ntRender('editor');
    });
  }
  let ntTimer = null;
  function ntDirty() { if (!nt.cur || nt.cur.readOnly) return; nt.dirty = true; clearTimeout(ntTimer); ntTimer = setTimeout(ntSave, 700); }
  async function ntSave() {
    const n = nt.cur, body = document.querySelector('#ava-notes .nt-body'); if (!n || !body || !nt.dirty || body.dataset.id !== n.id) return;
    nt.dirty = false; nt.saving = true; nt.err = ''; ntSaved();
    const html = ntClean(body.innerHTML), md = ntMd(body);
    const payload = { title: (n.title || '').trim() || 'Sans titre', data: { content: { html, md, json: null } } };
    if (nt.metaDirty) { payload.meta = { ava: { ...((n.meta && n.meta.ava) || {}), color: n.color || '' } }; nt.metaDirty = false; }
    try {
      const r = await napi('/' + n.id + '/update', { method: 'POST', body: JSON.stringify(payload) });
      n.html = html; n.meta = r.meta; const i = nt.list.findIndex((x) => x.id === n.id);
      const item = { ...(i >= 0 ? nt.list[i] : {}), id: n.id, title: payload.title, data: { content: { md } }, color: n.color, is_pinned: n.is_pinned, meta: r.meta, updated_at: r.updated_at };
      if (i >= 0) nt.list.splice(i, 1); nt.list.unshift(item);
      nt.saving = false; ntSaved(); ntRender('book'); setTimeout(ntHwCheck, 300);
      const pg = document.querySelector('#ava-notes .nt-page'); if (pg) pg.classList.toggle('light', ntIsSimple(html)); document.querySelector('#ava-notes .nt-bar')?.classList.toggle('light', ntIsSimple(html));
    } catch (e) { nt.saving = false; nt.err = String(e.message || e).slice(0, 60); nt.dirty = true; ntSaved(); }
  }
  async function ntOpen(id, fresh) {
    if (nt.dirty) await ntSave();
    nt.aa = false; nt.av = false;
    const seq = nt.openSeq = (nt.openSeq || 0) + 1; // seule la dernière note demandée s'affiche
    nt.mobileOpen = true; set('ava-nt-last', id);
    const u = new URL(location.href); if (u.searchParams.get('n') !== id) { u.searchParams.set('n', id); history.replaceState(null, '', u.pathname + u.search); }
    try {
      const n = await napi('/' + id), c = (n.data && n.data.content) || {};
      if (seq !== nt.openSeq) return;
      const multi = (n.data && (n.data.pages || []).length > 1) || (!c.html && !c.md && (n.data && n.data.page_count > 1));
      let html = c.html || (c.md ? c.md.split(/\n{2,}/).map((p) => '<p>' + esc(p).replace(/\n/g, '<br>') + '</p>').join('') : '');
      html = ntClean(ntNormalize(html)); if (html === '<p></p>') html = '';
      nt.cur = { id: n.id, title: n.title === 'Sans titre' ? '' : n.title, html, meta: n.meta, color: (n.meta && n.meta.ava && n.meta.ava.color) || '', is_pinned: !!n.is_pinned, multi,
        readOnly: !!(me && n.user_id !== me.id && !(n.write_access)), confirmDel: false, tags: [] };
      napi('/' + n.id + '/tags').then((t) => { if (nt.cur && nt.cur.id === n.id) { nt.cur.tags = (t || []).map((x) => x.name); ntMetaRender(); } }).catch(() => {});
    } catch (e) { if (seq !== nt.openSeq) return; nt.cur = null; nt.err = ''; }
    ntRender();
    // Jamais si la personne écrit déjà dans la note : le curseur sautait dans le titre et le texte se mélangeait (2026-12-31)
    if (fresh) setTimeout(() => { if (!document.activeElement?.closest('#ava-notes .nt-open')) document.querySelector('#ava-notes .nt-title')?.focus(); }, 50);
  }
  async function ntCreate(list) {
    try {
      const n = await napi('/create', { method: 'POST', body: JSON.stringify({ title: 'Sans titre', data: { content: { html: list ? '<ul class="ck"><li data-checked="false"></li></ul>' : '', md: '', json: null } }, meta: { ava: { color: '' } } }) });
      nt.list.unshift({ ...n, color: '', data: { content: { md: '' } } });
      await ntOpen(n.id, true);
    } catch (e) { alertAva('La note n\'a pas pu être créée : ' + e.message); }
  }
  async function ntAct(a) {
    if (a === 'menu') return openDrawer();
    if (a === 'aa') { nt.aa = !nt.aa; nt.av = false; return ntRender('editor'); }
    if (a === 'av') { nt.av = !nt.av; nt.aa = false; return ntRender('editor'); }
    if (a === 'keep' && nt.cur && nt.cur.preview) { nt.cur.preview = null; ntRender('editor'); nt.dirty = true; return ntSave(); }
    if (a === 'undo' && nt.cur && nt.cur.preview) { nt.cur.html = nt.cur.preview.before; nt.cur.preview = null; nt.noCapture = true; return ntRender('editor'); }
    if (a === 'askopen') { nt.askOpen = true; ntRender('book'); const i = document.querySelector('#ava-notes .nt-ask input'); if (i) { if (!i.value) i.value = nt.q || ''; i.focus(); } return; }
    if (a === 'askx') { nt.ask = null; nt.askOpen = false; return ntRender('book'); }
    if (a === 'new' || a === 'newlist') return ntCreate(a === 'newlist');
    if (a === 'back') { if (nt.dirty) await ntSave(); nt.mobileOpen = false; return ntRender(); }
    const n = nt.cur; if (!n) return;
    if (a === 'pin') { try { await napi('/' + n.id + '/pin', { method: 'POST' }); n.is_pinned = !n.is_pinned; const it = nt.list.find((x) => x.id === n.id); if (it) it.is_pinned = n.is_pinned; } catch (e) {} return ntRender(); }
    if (a === 'del') { n.confirmDel = true; return ntRender('editor'); }
    if (a === 'delno') { n.confirmDel = false; return ntRender('editor'); }
    if (a === 'delok') { try { await napi('/' + n.id + '/delete', { method: 'DELETE' }); } catch (e) {} nt.list = nt.list.filter((x) => x.id !== n.id); nt.cur = null; nt.dirty = false; nt.mobileOpen = false; set('ava-nt-last', null); return ntRender(); }
  }
  async function notesPage() {
    let el = document.getElementById('ava-notes');
    const u = new URL(location.href);
    if (/^\/notes(\/|$)/.test(u.pathname) && !location.hash.startsWith('#ancien')) { const id = u.pathname.split('/')[2]; location.replace('/?ava=notes' + (id && id !== 'new' ? '&n=' + id : '')); return; }
    if (!isNotesUrl(u)) { if (el && el.classList.contains('show')) { if (nt && nt.dirty) ntSave(); el.classList.remove('show'); doc.classList.remove('ava-notes-on'); nt = null; } return; }
    if (!me) return;
    if (!el) { el = document.createElement('main'); el.id = 'ava-notes'; el.setAttribute('aria-label', 'Notes d\'Ava'); document.body.appendChild(el);
      addEventListener('beforeunload', () => { if (nt && nt.dirty) ntSave(); }); }
    if (el.classList.contains('show')) return;
    el.classList.add('show'); doc.classList.add('ava-notes-on');
    nt = { list: [], cur: null, q: '', loading: true, mobileOpen: !!u.searchParams.get('n') }; el.innerHTML = ''; ntRender();
    try { await ntLoadList(); } catch (e) { nt.list = []; }
    nt.loading = false; ntRender();
    const want = u.searchParams.get('n') || (!isMobile() && (get('ava-nt-last') || (nt.list[0] && nt.list[0].id)));
    if (want) ntOpen(want); // ordinateur : la dernière note s'ouvre directement ; cellulaire : le carnet d'abord
  }

  // =====================  Retouches de l'audit du 2026-12-16 (textes, Réglages famille, cellulaire, préchauffage)  =====================
  // R8 : tutoiement et petites fautes dans les textes d'Open WebUI (affichage seulement)
  const TXT_FIX = [
    [/Comment puis-je vous aider aujourd['’]hui\s?\?/g, 'Comment puis-je t\'aider aujourd\'hui ?'],
    [/Mettre à jour votre statut/g, 'Mettre à jour ton statut'],
    [/\b1 secondes\b/g, '1 seconde'],
    // Réponse coupée (moteur éteint ou redémarré en pleine réponse) : seul message d'Open WebUI resté en anglais ici
    [/The connection to the model closed before the reply finished\./g, (s) => (isEn() ? s : 'Ma réponse a été coupée en route. Repose-moi ta question un peu plus tard.')],
  ];
  // Tutoiement (2026-12-31) : phrases exactes des Réglages et de Mes documents d'Open WebUI ; une phrase inconnue reste telle quelle
  const TU = {
    'Home': 'Accueil',
    'Choisissez le thème de couleurs utilisé par l\'interface.': 'Choisis le thème de couleurs de l\'interface.',
    'Choisissez une couleur d\'arrière-plan et une couleur de texte pour le mode actuel. Le reste de la palette est obtenu en mélangeant ces couleurs.': 'Choisis une couleur de fond et une couleur de texte pour le mode actuel. Le reste de la palette est obtenu en mélangeant ces couleurs.',
    'Choisissez la langue utilisée pour le texte de l\'interface.': 'Choisis la langue de l\'interface.',
    'Partager votre position actuelle avec les fonctionnalités qui peuvent l\'utiliser.': 'Partager ta position actuelle avec les fonctionnalités qui peuvent l\'utiliser.',
    'Choisissez le sens du texte : automatique, de gauche à droite ou de droite à gauche.': 'Choisis le sens du texte : automatique, de gauche à droite ou de droite à gauche.',
    'Choisissez si l\'application s\'ouvre sur l\'accueil par défaut ou sur la vue de conversation.': 'Choisis si l\'application s\'ouvre sur l\'accueil ou sur la conversation.',
    'Mettre en forme la syntaxe Markdown dans vos propres messages.': 'Mettre en forme la syntaxe Markdown dans tes propres messages.',
    'Entrez la clé Behavior': 'Comportement de la touche Entrée',
    'Choisissez si la touche Entrée envoie immédiatement ou s\'il faut utiliser Ctrl+Entrée.': 'Choisis si la touche Entrée envoie tout de suite ou s\'il faut utiliser Ctrl+Entrée.',
    'Afficher les outils, compétences, filtres et capacités sélectionnés à côté du menu +. Les masquer conserve vos sélections.': 'Afficher les outils, compétences, filtres et capacités sélectionnés à côté du menu +. Les masquer conserve tes choix.',
    'Sélectionnez un thème': 'Choisis un thème', 'Sélectionnez une langue': 'Choisis une langue', 'Sélectionnez un moteur': 'Choisis un moteur',
    'Rechercher dans vos conversations.': 'Chercher dans tes conversations.',
    'Démarrer une nouvelle conversation qui n\'est pas enregistrée dans votre historique.': 'Démarrer une nouvelle conversation qui n\'est pas enregistrée dans ton historique.',
    'Tapez # pour joindre un fichier ou un document de vos connaissances.': 'Tape # pour joindre un fichier ou un de tes documents.',
    'Tapez / pour insérer un de vos prompts enregistrés.': 'Tape / pour insérer un de tes messages types.',
    'Tapez @ pour envoyer votre message à un autre modèle.': 'Tape @ pour envoyer ton message à un autre modèle.',
    'Ajouter votre message et une réponse du modèle à la conversation comme nouvelle paire. Actif seulement quand la zone de saisie est active.': 'Ajouter ton message et une réponse du modèle à la conversation comme nouvelle paire. Actif seulement quand la zone de saisie est active.',
    'Modifier le dernier message que vous avez envoyé. Ne peut être déclenché que quand la zone de saisie est active.': 'Modifier le dernier message que tu as envoyé. Fonctionne seulement quand la zone de saisie est active.',
    'Couper ou réactiver votre microphone. Actif seulement en mode vocal.': 'Couper ou réactiver ton micro. Actif seulement en mode vocal.',
    'Choisissez le moteur utilisé pour transcrire la saisie vocale.': 'Choisis le moteur qui transcrit ta voix.',
    'Définissez une langue de reconnaissance vocale ou laissez vide pour la détecter automatiquement.': 'Indique une langue de reconnaissance vocale ou laisse vide pour la détecter automatiquement.',
    'Choisissez le moteur utilisé pour lire à haute voix les réponses de l\'assistant.': 'Choisis le moteur qui lit les réponses à haute voix.',
    'Choisissez la voix du navigateur utilisée pour la sortie vocale.': 'Choisis la voix du navigateur qui lit les réponses.',
    'Définir le nom d\'affichage utilisé dans l\'ensemble de votre compte.': 'Le nom affiché partout dans ton compte.',
    'Choisissez la valeur de genre enregistrée dans votre profil.': 'Le genre enregistré dans ton profil.',
    'Définir la date de naissance enregistrée dans votre profil.': 'La date de naissance enregistrée dans ton profil.',
    'Entrez votre nom': 'Écris ton nom', 'Parlez de votre parcours et de vos centres d\'intérêt': 'Parle de ton parcours et de ce qui t\'intéresse',
    'Vous pouvez personnaliser vos interactions avec les LLM en ajoutant des mémoires à l\'aide du bouton « Ajouter un souvenir » ci-dessous, ce qui les rendra plus utiles et mieux adaptées à vos besoins.': 'Ajoute des souvenirs avec le bouton « Ajouter un souvenir » ci-dessous : Ava s\'en servira pour mieux adapter ses réponses à tes besoins.',
    'Choisissez un son et utilisez le bouton de lecture pour en écouter un aperçu.': 'Choisis un son et utilise le bouton de lecture pour l\'écouter.',
    'Télécharger l\'historique de vos conversations dans un fichier d\'exportation JSON.': 'Télécharger l\'historique de tes conversations dans un fichier JSON.',
    'Consulter et gérer les conversations que vous avez partagées.': 'Consulter et gérer les conversations que tu as partagées.',
    'Rechercher dans l\'espace de travail': 'Chercher dans Ava', 'Rechercher dans l\'espace de travail...': 'Chercher dans Ava…', 'Rechercher dans l\'espace de travail…': 'Chercher dans Ava…',
  };
  const tuPour = (v) => { const k = v.replace(/\s+/g, ' ').trim().replace(/’/g, '\''); return Object.prototype.hasOwnProperty.call(TU, k) ? TU[k] : null; };
  function tutoyer() {
    if (isEn()) return;
    const regl = /^\/(settings|workspace)/.test(location.pathname);
    const zones = regl ? [document.body] : document.querySelectorAll('.panel-tab-strip, [role="dialog"]');
    zones.forEach((z) => {
      const w = document.createTreeWalker(z, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) {
        if (n.nodeValue.length < 4 || n.parentElement.closest('#chat-input, .prose, .ava-hide, textarea')) continue;
        const v = tuPour(n.nodeValue); if (v !== null) n.nodeValue = v;
        else if (/^\/workspace\/knowledge/.test(location.pathname) && n.nodeValue.trim() === 'Nom d\'utilisateur') n.nodeValue = 'Nom';
      }
      z.querySelectorAll('[placeholder], [title], [aria-label]').forEach((e) => ['placeholder', 'title', 'aria-label'].forEach((a) => {
        const v = e.getAttribute(a), r = v && tuPour(v); if (r) e.setAttribute(a, r); }));
    });
  }
  const PH_FIX = { 'Envoyer un message': 'Écris ton message' };
  function fixTexts() {
    tutoyer();
    const r = document.evaluate("//body//text()[contains(., 'vous aider') or contains(., 'votre statut') or contains(., ' 1 secondes') or contains(., 'closed before the reply finished')]", document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
    for (let i = 0; i < r.snapshotLength; i++) { const n = r.snapshotItem(i); let v = n.nodeValue; TXT_FIX.forEach(([re, to]) => { v = v.replace(re, to); }); if (v !== n.nodeValue) n.nodeValue = v; }
    Object.entries(PH_FIX).forEach(([from, to]) => {
      document.querySelectorAll(`[placeholder="${from}"], [data-placeholder="${from}"]`).forEach((el) => {
        if (el.hasAttribute('placeholder')) el.setAttribute('placeholder', to); if (el.hasAttribute('data-placeholder')) el.setAttribute('data-placeholder', to); });
    });
    // R9 : « Français (Canada) » plutôt que « French (Canada) » dans le choix de langue
    document.querySelectorAll('select option').forEach((o) => { const t = o.textContent; if (/^French \((Canada|France)\)/.test(t)) o.textContent = t.replace(/^French \(Canada\)/, 'Français (Canada)').replace(/^French \(France\)/, 'Français (France)'); });
  }
  // R9 : Réglages adaptés à la famille. Enfants : options sans intérêt masquées. Tous : « À propos » sans liens commerciaux ni sociaux
  // (la licence et le droit d'auteur d'Open WebUI restent affichés).
  const KID_HIDE = ['Retour haptique', 'Copier le texte en gardant le format', 'Activer la mise en file d\'attente de message', 'Zoom de l\'interface utilisateur', 'Famille de polices'];
  const KID_TABS = ['Clavier', 'Utilisation'];
  const ABOUT_HIDE = /github\.com\/(?!.*LICENSE)|discord|reddit|twitter\.com|\/\/x\.com|careers|sponsor|enterprise|openwebui\.com\/(?!.*licen)/i;
  // « À propos » (2026-12-22) : Open WebUI écrit « Ava Version: v0.14.0 » (le nom de l'appli devant SON numéro), ce qui faisait
  // croire à une Ava périmée. On montre la version d'Ava, puis celle d'Open WebUI sous son vrai nom. Seuls les textes changent
  // (nodeValue), car Svelte garde ses références aux nœuds ; la licence et le droit d'auteur ne sont pas touchés.
  const texteNoeud = (el, t) => { let vu = false; el.childNodes.forEach((n) => { if (n.nodeType !== 3) return; const v = vu ? '' : t; vu = true; if (n.nodeValue !== v) n.nodeValue = v; }); };
  function aboutVersions() {
    const en = /^en/i.test(doc.lang || '');
    const nouv = [...document.querySelectorAll('[role="dialog"] h2, .modal h2')].find((h) => /^(Quoi de neuf dans|What.s New in)\s+Ava$/i.test(h.textContent.replace(/\s+/g, ' ').trim()));
    if (nouv) texteNoeud(nouv, en ? 'What’s new in Open WebUI' : 'Quoi de neuf dans Open WebUI');
    if (!/^\/(admin\/)?settings/.test(location.pathname) && !/[?&]settings=/.test(location.search)) return;
    const tab = document.getElementById('tab-about'); if (!tab) return;
    const lab = [...tab.querySelectorAll('div')].find((d) => !d.children.length && /^Ava( \(Open WebUI\))? Version\s*:$/.test(d.textContent.replace(/\s+/g, ' ').trim()));
    if (lab) {
      texteNoeud(lab, en ? 'Open WebUI (base software):' : 'Open WebUI (logiciel de base) :');
      if (!tab.querySelector('.ava-apropos')) {
        const v = document.createElement('div'); v.className = 'ava-apropos';
        v.innerHTML = `<div>Ava${en ? ':' : ' :'}</div><div class="ava-apropos-v">v${AVA_VERSION} · ${en ? 'preview version' : 'version préliminaire'}</div>`;
        lab.parentElement.insertBefore(v, lab);
      }
    }
    tab.querySelectorAll('button').forEach((b) => { if (/^(Découvrez les nouvelles fonctionnalités|See what's new)$/i.test(b.textContent.trim()) && !b.children.length) texteNoeud(b, en ? 'What’s new in Open WebUI' : 'Nouveautés d’Open WebUI (en anglais)'); });
  }
  // Points restés seuls entre les liens cachés d'« À propos », et « Créé par » sans nom (2026-12-31)
  function aboutPoints() {
    const tab = document.getElementById('tab-about'); if (!tab) return;
    tab.querySelectorAll('span[aria-hidden="true"]').forEach((x) => { if (x.textContent.trim() !== '·') return;
      const vu = (d) => { let e = x[d]; while (e && (e.matches('span[aria-hidden="true"]') || e.classList.contains('ava-hide'))) e = e[d]; return !!e; };
      x.classList.toggle('ava-hide', !vu('previousElementSibling') || !vu('nextElementSibling') || x.previousElementSibling.classList.contains('ava-hide')); });
  }
  function settingsFamily() {
    aboutVersions();
    if (!location.pathname.startsWith('/settings') || !me) return;
    document.querySelectorAll('a[href]').forEach((a) => { if (ABOUT_HIDE.test(a.getAttribute('href') || '') && !a.closest('#ava-rail, #ava-drawer')) a.classList.add('ava-hide'); });
    aboutPoints();
    if (me.role !== 'admin' && exProfil === null) { const p = exLoadProfil(); if (p && p.then) p.then(() => setTimeout(settingsFamily, 50)); return; }
    if (me.role === 'admin' || exProfil !== 'enfant') return;
    document.querySelectorAll('[role="tab"]').forEach((t) => { if (KID_TABS.includes((t.innerText || '').trim())) t.classList.add('ava-hide'); });
    document.querySelectorAll('div, span, label').forEach((el) => {
      const t = (el.textContent || '').replace(/\s+/g, ' ').trim();
      if (el.children.length || t.length > 60 || !KID_HIDE.some((k) => t.startsWith(k))) return;
      let row = el;
      for (let i = 0; i < 4 && row.parentElement; i++) { row = row.parentElement; if (row.querySelector('button[role="switch"], select, input, button:not([role="tab"])')) break; }
      if ((row.innerText || '').length < 260) row.classList.add('ava-hide');
    });
  }
  // M9 : menu du compte d'Open WebUI épuré pour la famille (Réglages et Déconnexion) ; « Barre latérale » retiré sur cellulaire
  const MENU_FAMILY_HIDE = ['Mettre à jour ton statut', 'Mettre à jour votre statut', 'Espace de travail', 'Notes', 'Barre latérale'];
  function tidyUserMenu() {
    const m = [...document.querySelectorAll('[role="menu"][data-dropdown]')].find((x) => /Déconnexion/.test(x.innerText || '')); if (!m) return;
    const admin = !!(me && me.role === 'admin');
    m.querySelectorAll('button, a, .user-menu-status').forEach((b) => {
      const t = (b.innerText || '').trim().split('\n')[0];
      if ((!admin && MENU_FAMILY_HIDE.includes(t)) || (isMobile() && t === 'Barre latérale')) (b.closest('.user-menu-row') || b).classList.add('ava-hide');
    });
  }
  // M10 : bloc « Continuer » d'Open WebUI 0.14 : contraste et temps au format d'Ava (« il y a 43 min »)
  function fixContinue() {
    const h = document.getElementById('continue-folders-heading'); if (!h) return;
    const box = h.parentElement; box.classList.add('ava-continue');
    const w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT); let n;
    while ((n = w.nextNode())) {
      const m = n.nodeValue.match(/^(\s*·?\s*)(\d+)\s?(m|min|h|d|j)\s*$/); if (!m) continue;
      n.nodeValue = m[1] + 'il y a ' + m[2] + (m[3] === 'h' ? ' h' : /^(d|j)$/.test(m[3]) ? ' j' : ' min');
    }
  }
  // M1 (projets) : sur cellulaire, la vue à onglets d'un dossier d'Open WebUI couvre l'écran ; on y ajoute le bouton Menu d'Ava
  function tabsMenu() {
    const strip = isMobile() && [...document.querySelectorAll('.panel-tab-strip')].find((x) => x.getBoundingClientRect().width > 0);
    doc.classList.toggle('ava-tabs-open', !!strip);
    if (!strip || strip.parentElement.querySelector('#ava-tabs-menu')) return;
    const b = document.createElement('button'); b.type = 'button'; b.id = 'ava-tabs-menu'; b.setAttribute('aria-label', 'Menu d\'Ava');
    b.innerHTML = svg('menu'); b.addEventListener('click', (e) => { e.stopPropagation(); openDrawer(); });
    strip.parentElement.insertBefore(b, strip);
  }
  // M6 : le zoom à deux doigts reste permis (Open WebUI le bloque avec maximum-scale=1)
  function allowZoom() {
    const m = document.querySelector('meta[name="viewport"]'); if (!m) return;
    const c = m.getAttribute('content') || ''; if (/maximum-scale|user-scalable=no/.test(c)) m.setAttribute('content', c.replace(/,?\s*maximum-scale=[^,]*/g, '').replace(/,?\s*user-scalable=no/g, ''));
  }
  allowZoom();
  // M7 : au toucher, les infobulles d'Open WebUI (Tippy) s'affichaient et restaient collées ; on les désactive pour le tactile
  addEventListener('touchstart', (e) => {
    for (let el = e.target, n = 0; el && el.nodeType === 1 && n < 6; el = el.parentElement, n++) if (el._tippy) { try { el._tippy.setProps({ touch: false }); el._tippy.hide(); } catch (x) {} }
  }, { capture: true, passive: true });
  // R6 : ordinateur, le tiroir « Conversations récentes » (barre latérale d'Open WebUI) se ferme au changement de page et avec Échap
  function sidebarOpen() { const sb = document.getElementById('sidebar'); return !isMobile() && !!sb && !sb.querySelector('#sidebar-open-button') && sb.getBoundingClientRect().width > 120; }
  addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !sidebarOpen()) return;
    if (document.querySelector('[role="dialog"][aria-modal="true"], [role="menu"][data-dropdown], .ava-pop.show, .ava-sheet.show')) return;
    toggleSidebar();
  });
  // R2 : préchauffage. Quand on s'arrête sur l'accueil (ou qu'on change de mode), Ollama charge en silence le modèle qui va servir,
  // avec la même taille de contexte que le préréglage (sinon il le rechargerait). Rien ne tourne en continu.
  // 2026-12-29 : seulement si la page est encore là après 1,2 s, et jamais deux modèles à la fois depuis cet appareil. Ollama ne
  // retire pas une demande abandonnée : passer vite d'un mode à l'autre empilait les chargements (environ 20 s chacun).
  let modelInfo = null, chauffeMinuterie = null, chauffeVu = '';
  const CHAUFFE_FRAIS = 4 * 60000, CHAUFFE_MAX = 60000;
  function chaufferEtat() { try { return JSON.parse(get('ava-chauffe') || 'null') || {}; } catch (e) { return {}; } }
  function chauffer(base, ctx, encore) { // encore() : la personne est-elle toujours là où ce modèle va servir ?
    if (!get('token') || document.hidden || !encore()) return;
    const k = base + '|' + (ctx || ''), e = chaufferEtat(), age = Date.now() - (e.t || 0);
    if (e.k === k && age >= 0 && age < (e.fini ? CHAUFFE_FRAIS : CHAUFFE_MAX)) return;
    if (e.k && e.k !== k && !e.fini && age >= 0 && age < CHAUFFE_MAX) { clearTimeout(chauffeMinuterie); chauffeMinuterie = setTimeout(() => chauffer(base, ctx, encore), 3000); return; }
    const t = Date.now(); set('ava-chauffe', JSON.stringify({ k, t }));
    const fin = (ok) => { if (chaufferEtat().t === t) set('ava-chauffe', ok ? JSON.stringify({ k, t, fini: 1 }) : null); };
    // Coupée (changement de page) : Ollama charge quand même ; la demande compte encore pendant CHAUFFE_MAX
    nativeFetch('/ollama/api/generate', { method: 'POST', headers: { Authorization: 'Bearer ' + get('token'), 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: base, prompt: '', stream: false, ...(ctx ? { options: { num_ctx: ctx } } : {}) }) }).then((r) => fin(r.ok), () => {});
  }
  async function preheat() {
    const sel = document.getElementById('model-selector-model-button'), nom = sel ? (sel.innerText || '').trim() : '';
    const surPlace = () => location.pathname === '/' && !isSearchUrl(new URL(location.href)) && !isNotesUrl(new URL(location.href)) && !document.hidden;
    if (!nom || !surPlace() || !get('token')) { chauffeVu = ''; return; }
    const vu = location.search + '|' + nom; if (vu === chauffeVu) return; chauffeVu = vu; // une seule fois par mode affiché
    const encore = () => surPlace() && chauffeVu === vu;
    await new Promise((r) => setTimeout(r, 1200)); if (!encore()) return;
    if (!modelInfo) { try { const r = await fetch('/api/models', { headers: { Authorization: 'Bearer ' + get('token') } }); modelInfo = r.ok ? (await r.json()).data || [] : null; } catch (e) {} if (!modelInfo) return; }
    const q = new URL(location.href).searchParams.get('model');
    const m = (q && modelInfo.find((x) => x.id === q)) || modelInfo.find((x) => x.name === nom); if (!m) return;
    if (!m.ollama && !(m.info && m.info.base_model_id) && m.owned_by !== 'ollama') return;
    chauffer((m.info && m.info.base_model_id) || m.id, m.info && m.info.params && m.info.params.num_ctx, encore);
  }

  // Retour à un onglet laissé ouvert, ou clic dans la zone de texte : le modèle a pu être déchargé entre-temps
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { chauffeVu = ''; preheat(); } });
  document.addEventListener('focusin', (e) => { if (e.target && e.target.id === 'chat-input' && Date.now() - (chaufferEtat().t || 0) > CHAUFFE_FRAIS) { chauffeVu = ''; preheat(); } });

  // =====================  Attente et pannes (audit de l'expérience du 2026-12-29, lot A)  =====================
  // Pendant l'attente, Open WebUI montre un simple curseur. Après 4 s, on dit ce qui se passe. Le texte est posé dans un attribut
  // (affiché par ava-ui.css) : Open WebUI garde la main sur sa page, et tout disparaît seul au premier mot de la réponse.
  const ATTENTE = {
    fr: [[4, 'Ava se prépare…'], [12, 'Ava se réveille : c\'est normal à la première question. Ça peut prendre une trentaine de secondes ; la suite ira plus vite.'],
      [60, 'C\'est plus long que d\'habitude. Tu peux patienter, ou arrêter avec le bouton carré et réessayer.']],
    en: [[4, 'Ava is getting ready…'], [12, 'Ava is waking up, which is normal for a first question. This can take about thirty seconds; the rest will be faster.'],
      [60, 'This is taking longer than usual. You can wait, or stop with the square button and try again.']],
  };
  // « Pourquoi ? » (2026-12-31) : dès 12 s, un bouton ouvre la fiche qui explique l'attente. Son mot vient de ava-ui.css : un vrai
  // texte dans la réponse la ferait passer pour commencée (attenteOu).
  const FICHE_ATTENTE = '34';
  function attentePourquoi(el) {
    const b = document.querySelector('.ava-pourquoi');
    if (!el) { document.querySelectorAll('.ava-pourquoi').forEach((x) => x.remove()); return; }
    if (b && b.previousElementSibling === el) return;
    b?.remove();
    const n = document.createElement('button'), en = isEn(); n.type = 'button'; n.className = 'ava-pourquoi';
    n.dataset.mot = en ? 'Why?' : 'Pourquoi ?'; n.setAttribute('aria-label', en ? 'Why is it taking a while? (in French)' : 'Pourquoi est-ce plus long ?');
    n.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); history.replaceState(history.state, '', location.pathname + location.search + '#outils/' + FICHE_ATTENTE); openTools(); });
    el.insertAdjacentElement('afterend', n);
  }
  let attenteId = '', attenteT0 = 0, attenteMin = null;
  const dernierMsg = () => { const l = document.querySelectorAll('#messages-container [id^="message-"]'); return l[l.length - 1] || null; };
  function attenteDire(txt) { // lecteurs d'écran : une zone à part, lue sans déplacer le focus
    let z = document.getElementById('ava-attente');
    if (!z) { if (!txt) return; z = document.createElement('div'); z.id = 'ava-attente'; z.setAttribute('role', 'status'); document.body.appendChild(z); }
    if (z.textContent !== txt) z.textContent = txt;
  }
  // On attend quand la réponse est encore vide : curseur seul, ou dernière étape terminée (mode Web : « Aucune requête… ») et plus
  // rien qui bouge. Une étape en cours (« Ava vérifie… ») dit déjà ce qui se passe : on n'ajoute rien.
  function attenteOu() {
    const m = dernierMsg(), c = m && m.querySelector('.chat-assistant #response-content-container'); if (!c) return null;
    const rep = c.querySelector('.markdown-prose'), cur = c.querySelector('.animate-cursor-pulse'), etape = m.querySelector('.status-description');
    if (rep && rep.textContent.trim()) return null;
    if (!cur && !(etape && !m.querySelector('.regenerate-response-button') && document.querySelector('#stop-response-button, button[aria-label="Stop"], button[aria-label="Arrêter"]'))) return null;
    if (etape && etape.querySelector('.shimmer')) return { k: '', el: null }; // on continue de surveiller, sans rien afficher
    return { k: m.id + '|' + (etape ? etape.textContent.trim() : ''), el: cur ? cur.parentElement : c };
  }
  function attenteSuivi() {
    const a = attenteOu();
    document.querySelectorAll('[data-ava-attente]').forEach((x) => { if (!a || x !== a.el) x.removeAttribute('data-ava-attente'); });
    if (!a) { if (attenteMin) { clearInterval(attenteMin); attenteMin = null; attenteDire(''); } attentePourquoi(null); attenteId = ''; return; }
    if (!attenteMin) attenteMin = setInterval(attenteSuivi, 1000);
    if (attenteId !== a.k) { attenteId = a.k; attenteT0 = Date.now(); }
    if (!a.el) { attenteDire(''); attentePourquoi(null); return; }
    const s = (Date.now() - attenteT0) / 1000, pas = ATTENTE[isEn() ? 'en' : 'fr'].filter((x) => s >= x[0]).pop();
    if (!pas) { a.el.removeAttribute('data-ava-attente'); attenteDire(''); attentePourquoi(null); return; }
    attentePourquoi(s >= 12 ? a.el : null);
    if (a.el.dataset.avaAttente !== pas[1]) { a.el.dataset.avaAttente = pas[1]; attenteDire(pas[1]); }
  }
  // Erreurs techniques d'Open WebUI ou du moteur : un message clair, le texte d'origine en infobulle, et « Réessayer ».
  // Les messages d'Ava elle-même (pause, règles de la famille) ne sont jamais remplacés.
  const PANNES = [
    [/^(TypeError: )?(Failed to fetch|Load failed|NetworkError\b.*|network error)$/i, 'La connexion avec Ava est coupée. Vérifie ta connexion, puis réessaie.', 'The connection to Ava was lost. Check your connection, then try again.'],
    [/^Model not found$/i, 'Cette façon de discuter n\'est pas disponible pour l\'instant. Reviens à l\'accueil et choisis Ava.', 'This way of chatting is not available right now. Go back home and choose Ava.'],
    [/Server Connection Error|Cannot connect to host|Server disconnected|Connection (refused|reset)|Internal Server Error|^Ollama: 5\d\d\b|Gateway Time-?out|Bad Gateway/i, 'Ava a eu un pépin de son côté. Réessaie dans un instant.', 'Something went wrong on Ava\'s side. Try again in a moment.'],
  ];
  const PANNE_RELANCE = /petite pause|short break|réponse a été coupée|closed before the reply finished/i;
  const panneTexte = (t) => PANNES.find(([re]) => re.test(t));
  function pannesSuivi() {
    const en = isEn();
    document.querySelectorAll('[data-sonner-toast]').forEach((t) => { // l'avis passager répète l'erreur déjà dite dans la conversation
      const w = document.createTreeWalker(t, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { const x = n.nodeValue.trim(), p = x && panneTexte(x); if (p) n.nodeValue = en ? p[2] : p[1]; } });
    const der = dernierMsg();
    document.querySelectorAll('#messages-container .chat-assistant div.rounded-2xl > svg + .markdown-prose').forEach((c) => {
      const boite = c.parentElement, brut = c.textContent.trim(), p = panneTexte(brut);
      if (p && c.children.length === 1) {
        const w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT); let n, mis = false;
        while ((n = w.nextNode())) { if (!n.nodeValue.trim()) continue; n.nodeValue = mis ? '' : en ? p[2] : p[1]; mis = true; }
        boite.title = brut; boite.dataset.avaPanne = p === PANNES[1] ? 'accueil' : 'relance';
      } else if (!boite.dataset.avaPanne && PANNE_RELANCE.test(brut)) boite.dataset.avaPanne = 'relance';
      const genre = boite.dataset.avaPanne, vieux = boite.querySelector('.ava-relance'), msg = boite.closest('[id^="message-"]');
      if (!genre || msg !== der) { vieux?.remove(); return; } // seulement sous la dernière réponse
      if (vieux) return;
      const b = document.createElement('button'); b.type = 'button'; b.className = 'ava-relance';
      b.textContent = genre === 'accueil' ? (en ? 'Back to home' : 'Retour à l\'accueil') : (en ? 'Try again' : 'Réessayer');
      b.addEventListener('click', () => { if (genre === 'accueil') { location.assign('/'); return; } const r = msg.querySelector('.regenerate-response-button'); if (r) { b.disabled = true; r.click(); setTimeout(() => { b.disabled = false; }, 4000); } });
      boite.appendChild(b);
    });
  }
  // Page introuvable, page brisée, ou serveur qui redémarre pendant qu'on ouvre Ava (« Backend Open WebUI requis »)
  let panneMin = null, panneRetour = 0;
  function pagePanne() {
    const main = document.getElementById('main-content'), h = main && main.querySelector('h1'); if (!main) return;
    const en = isEn(), code = h && h.textContent.trim().match(/^(\d{3}): /);
    if (code && !main.querySelector('.ava-panne')) {
      const abs = code[1] === '404';
      texteNoeud(h, abs ? (en ? 'This page does not exist.' : 'Cette page n\'existe pas.') : (en ? 'This page could not be opened.' : 'Cette page n\'a pas pu s\'ouvrir.'));
      const d = document.createElement('p'); d.className = 'ava-panne'; d.innerHTML = `<a class="ava-relance" href="/">${en ? 'Back to home' : 'Retour à l\'accueil'}</a>`;
      main.classList.add('ava-panne-page'); main.appendChild(d); return;
    }
    if (location.pathname !== '/error' || !h || main.querySelector('.ava-panne')) return;
    const bloc = h.parentElement; [...bloc.children].forEach((x) => x.classList.add('ava-hide'));
    const d = document.createElement('div'); d.className = 'ava-panne';
    d.innerHTML = `<h1>${en ? 'Ava is not answering right now' : 'Ava ne répond pas pour l\'instant'}</h1><p>${en ? 'She may be restarting. This page will try again by itself every few seconds.' : 'Elle redémarre peut-être. Cette page réessaie toute seule, à quelques secondes d\'intervalle.'}</p><button type="button" class="ava-relance">${en ? 'Try again now' : 'Réessayer maintenant'}</button>`;
    bloc.appendChild(d);
    const essai = async () => { if (panneRetour) return; try { const r = await nativeFetch('/api/config', { cache: 'no-store' }); if (r.ok) { panneRetour = 1; clearInterval(panneMin); location.assign('/'); } } catch (e) {} };
    d.querySelector('button').addEventListener('click', essai);
    clearInterval(panneMin); panneMin = setInterval(() => { if (!document.hidden) essai(); }, 5000);
  }

  setInterval(() => { if (document.hidden) return; if (isMobile()) syncMenuButton(); coinPris(); railMots(); }, 1000);
  addEventListener('resize', () => tick());

  // Suggestions sous une réponse (2026-12-27) : le petit modèle parle parfois à la place d'Ava (« Je peux te fournir… »), vouvoie
  // ou mélange du chinois, malgré sa consigne. Ces suggestions-là sont cachées ; s'il n'en reste aucune, la section l'est aussi.
  const SUITE_RATEE = [/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/, /\b(vous|votre|vos)\b/i, /\bton (ordinateur|pc|téléphone|cellulaire)\b/i,
    /^(oui|non|bien sûr|voici|yes|no|sure|here is|here's)(?=[\s,!:.])/i, /^je peux (te |t')/i, /^puis-je (te |t')/i, /^je (confirm|vais (te |t'|maintenant |vérifier ))/i,
    /^j'ai (fait|appliqué|modifié|vérifié) (ce|la|le|les) /i, /^(veux-tu|voudrais-tu|souhaites-tu|aimerais-tu) (que je|savoir|obtenir|recevoir)/i,
    /^(as|aurais)-tu besoin d/i, /^n'hésite pas/i, /^(would you like|do you want me|let me know|i can help)\b/i];
  // 2026-12-30 (lot B) : le petit modèle interroge aussi la personne (« Quelle recette préfères-tu ? »). « Veux-tu m'aider ? » et
  // « As-tu une idée ? » restent : c'est bien la personne qui parle à Ava.
  const SUITE_VOIX = [/\b(préfères|aimes|aimerais|souhaites|désires)-tu\b/i, /\b(veux|voudrais)-tu (?!(bien )?(me |m'|nous ))/i,
    /\b(que|qu'est-ce que|est-ce que|quel\S*( \S+){0,4} que|si) tu (préfères|aimes|aimerais|veux|voudrais|souhaites|désires|cherches)\b/i,
    /\b(as-tu|est-ce que tu as) (déjà|essayé|vérifié|remarqué|pensé|prévu|fait|besoin)/i, /\b(do you (prefer|want|like)|have you (tried|already))\b/i];
  function suiteRatee(txt) { const x = (txt || '').replace(/\u2019/g, "'").replace(/«[^»]*»|"[^"]*"/g, '…').trim(); return SUITE_RATEE.some((r) => r.test(x)) || SUITE_VOIX.some((r) => r.test(x)); }
  // Mots qui portent le sens (sans accents ni pluriel), pour reconnaître une suggestion qui répète la question ou la réponse
  const SUITE_VIDES = new Set(('le la les un une de du des au aux et ou que qui quoi quel quelle quels quelles quand comment pourquoi combien est ce cet cette ces se sont suis es etre a as ai ont avoir il elle on je tu me te moi toi mon ma mes ton ta tes son sa ses leur en dans sur pour par avec sans si pas ne plus y c d j l m n qu s t cest quest jai ' +
    'peux peut pourrais dis dire donne donner parle exactement exacte exact temps moment alors donc bien tout tres svp stp plait the an is are was what when how why where which who of to in on for and or it do does can you your my').split(' '));
  const suiteMots = (txt) => [...new Set(String(txt || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').split(' ')
    .filter((m) => m && !SUITE_VIDES.has(m)).map((m) => (m.length > 3 ? m.replace(/(es|s|x|e)$/, '') : m)))];
  function suiteRepete(txt, question, phrases, gardees) {
    const m = suiteMots(txt); if (!m.length) return false; // « Donne-moi plus de détails » : rien à comparer
    const part = (ens) => m.filter((x) => ens.includes(x)).length / m.length;
    // Demander d'expliquer, de comparer, de raccourcir… sur les mêmes mots n'est pas répéter : ces verbes comptent dans « m »
    if (part(question) >= 0.75 && !(m.length === 1 && question.length > 3)) return true;
    if (m.length >= 3 && phrases.some((ph) => part(ph) === 1)) return true; // la réponse vient de le dire, dans une seule phrase
    return gardees.some((g) => part(g) >= 0.75 && g.length <= m.length + 1);
  }
  const SUITES_MAX = 2; // mieux vaut aucune suggestion qu'une mauvaise
  function trierSuites() {
    const listes = new Set([...document.querySelectorAll('#messages-container div.flex.flex-col.text-start > div > button[aria-label]')].map((b) => b.parentElement.parentElement));
    listes.forEach((liste) => {
      const boutons = [...liste.querySelectorAll(':scope > div > button[aria-label]')], msg = liste.closest('[id^="message-"]');
      const tous = [...document.querySelectorAll('#messages-container [id^="message-"]')], avant = tous.slice(0, tous.indexOf(msg)).reverse().find((x) => x.querySelector('.chat-user'));
      const question = suiteMots(avant && avant.querySelector('.chat-user').innerText), rep = msg && msg.querySelector('#response-content-container');
      const phrases = String((rep && rep.innerText) || '').split(/[.!?\n]+/).map(suiteMots).filter((x) => x.length), gardees = [];
      boutons.forEach((b) => {
        const rang = b.parentElement, txt = b.textContent, cache = gardees.length >= SUITES_MAX || suiteRatee(txt) || suiteRepete(txt, question, phrases, gardees);
        if (!cache) gardees.push(suiteMots(txt));
        if (rang.hidden !== cache) rang.hidden = cache;
        const trait = rang.nextElementSibling; if (trait && trait.tagName === 'HR' && trait.hidden !== cache) trait.hidden = cache;
      });
      const bloc = liste.parentElement; if (bloc && bloc.hidden !== !gardees.length) bloc.hidden = !gardees.length;
    });
  }

  // Boutons sous une réponse (2026-12-30, lot B) : Copier, Écouter et Refaire restent ; le reste s'ouvre avec « … ».
  // On ne déplace rien : chaque bouton d'Open WebUI reçoit une étiquette, et ava-ui.css fait l'ordre et l'affichage.
  function boutonsReponse() {
    document.querySelectorAll('#messages-container .chat-assistant ~ .buttons, #messages-container .buttons').forEach((barre) => {
      if (!barre.querySelector('.copy-response-button')) return;
      const refaire = barre.querySelector('.regenerate-response-button'); let caches = 0;
      barre.querySelectorAll('button.size-7').forEach((b) => {
        const boite = b.closest('.buttons > *') || b, suit = refaire && refaire.nextElementSibling;
        const role = b.classList.contains('copy-response-button') ? 'copier' : /^speak-button/.test(b.id) ? 'ecouter' : suit && suit.contains(b) ? 'refaire' : 'plus';
        if (role === 'plus') caches++;
        if (boite.dataset.avaBtn !== role) boite.dataset.avaBtn = role;
      });
      let plus = barre.querySelector('.ava-plus');
      if (!caches) { plus?.remove(); return; }
      // Même visibilité que « Copier » : sous une ancienne réponse, Open WebUI ne montre les boutons qu'au survol
      const vis = 'ava-plus ' + [...barre.querySelector('.copy-response-button').classList].filter((c) => /visible$|^hover-reveal$/.test(c)).join(' ');
      if (plus) { if (plus.className !== vis) plus.className = vis; return; }
      const en = isEn(); plus = document.createElement('button'); plus.type = 'button'; plus.className = vis;
      plus.innerHTML = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg>';
      const dire = (ouvert) => { barre.classList.toggle('ava-ouvert', ouvert); plus.setAttribute('aria-expanded', String(ouvert)); const n = ouvert ? (en ? 'Fewer actions' : 'Moins d\'actions') : (en ? 'More actions' : 'Plus d\'actions'); plus.setAttribute('aria-label', n); plus.title = n; };
      dire(false); plus.addEventListener('click', () => dire(!barre.classList.contains('ava-ouvert')));
      barre.appendChild(plus);
    });
  }

  let t = null, lastPath = '';
  const tick = () => { if (t) return; t = setTimeout(() => {
    t = null; buildRail(); buildDrawer(); buildReport(); markActive(); stripOwuiName(); syncSidebarState(); syncMenuButton(); clearBackdrops(); fixSidebar(); syncUser(); homeRecent(); ideesAccueil(); railMots(); homeHello(); authLogo(); workspaceHint(); avaExplique(); avaWork(); placeGuide(); settingsLinks(); syncSbMini(); fixTexts(); settingsFamily(); tidyUserMenu(); fixContinue(); trierSuites(); boutonsReponse(); attenteSuivi(); pannesSuivi(); pagePanne(); tabsMenu(); coinPris(); versionAccueil(); allowZoom(); preheat(); searchPage(); notesPage();
    if (location.hash === '#ava') openAvaDef();
    tourCheck();
    majTick();
    sourcesInstaller();
    gardienInstaller();
    trousseInstaller();
    partageCheck(); appareilCheck(); parentsAuto();
    if (location.hash === '#famille') { if (!document.getElementById('ava-family')?.classList.contains('show')) openFamily(); } else closeFamily();
    if (!location.hash.startsWith('#outils')) closeTools(); else if (!document.getElementById('ava-tools')?.classList.contains('show')) openTools();
    if (location.pathname !== lastPath) { lastPath = location.pathname; loadChats(true); if (sidebarOpen()) toggleSidebar(); } // R6
  }, 150); };
  setInterval(() => { if (!document.hidden) loadChats(true); }, 60000);
  // R13 : pendant qu'une réponse s'écrit, les changements DANS la conversation ne relancent l'habillage qu'une fois par seconde
  let tMsgs = null;
  new MutationObserver((recs) => {
    const inMsgs = recs.every((r) => { const el = r.target.nodeType === 1 ? r.target : r.target.parentElement; return !!(el && el.closest && el.closest('#messages-container')); });
    if (!inMsgs) return tick();
    if (tMsgs) return;
    tMsgs = setTimeout(() => { tMsgs = null; tick(); }, document.getElementById('stop-response-button') ? 1000 : 150);
  }).observe(document.documentElement, { childList: true, subtree: true });
  addEventListener('popstate', tick);
  addEventListener('resize', tick);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tick); else tick();
})();
