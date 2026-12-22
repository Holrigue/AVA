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
