"""Relevé des ouvertures 3 Vallées -> etat-du-jour/AAAA-MM-JJ.json (ne modifie aucun autre fichier).
Usage : python3 -I releve.py [fichier_sortie [etat_application]]"""
import json, re, subprocess, sys, unicodedata, html
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
import pathlib
R = str(pathlib.Path(__file__).resolve().parent) + '/'
B = 'https://www.les3vallees.com/fr/live/ouverture-des-pistes-et-remontees/'
S = ['val-thorens', 'meribel', 'les-menuires', 'courchevel']
PAGE = {'Val Thorens': 'val-thorens', 'Méribel': 'meribel', 'Les Menuires': 'les-menuires',
        'Saint-Martin-de-Belleville': 'les-menuires', 'Orelle': 'val-thorens', 'Brides-les-Bains': 'meribel',
        **{s: 'courchevel' for s in ('Courchevel', 'Courchevel Village', 'Courchevel Le Praz', 'Courchevel Moriond', 'La Tania')}}
# Remontées absentes de horaires-3V.json : id -> (page, nom du site)
REMONTEES = {'r_or1_orelle': ('val-thorens', "Télécabine d'Orelle"), 'r_or3_rosael': ('val-thorens', 'Rosaël'),
             'r_or4_peyron': ('val-thorens', 'Peyron'), 'r_or5_bouchet': ('val-thorens', 'Bouchet'),
             'r_or_marmottons': ('val-thorens', 'Tapis des Marmottons')}
# Pistes dont le nom du site dépend du tronçon : id -> nom du site
PISTES = {'p_vt_fond': 'Fond Haut', 'p_vt_fond_bas': 'Fond Bas'}
FILL = {'#00A0FF': 'bleue'}

# Variantes d'écriture évidentes entre domaine-3V.json et le site : (page, nom, couleur) -> noms du site
ALIAS = {(s, n, c): v for s, n, c, v in [
    ('meribel', 'Boulevard de la Loze', 'bleue', ['Boulevard Loze']), ('meribel', 'Bouvreuil', 'bleue', ['Bouvreuil Bleue']),
    ('meribel', 'Chardonneret', 'bleue', ['Chardonneret Bleue']), ('meribel', 'Lac de la Chambre', 'bleue', ['Lac de la Chambre Bleue']),
    ('meribel', 'Combe Laitelet', 'rouge', ['Combe du laitelet']), ('meribel', 'Couloir Tournier', 'noire', ['Couloir Tournier Vertical Xperience']),
    ('meribel', 'Mauduit 2 / Mauduit 3', 'rouge', ['Mauduit - 2', 'Mauduit - 3']),
    ('les-menuires', 'Alpage', 'rouge', ['Alpage Haut', 'Alpage Bas']), ('les-menuires', 'Bd Giraud', 'bleue', ['BD Girauds']),
    ('les-menuires', 'Bd de la Becca', 'bleue', ['Bd Becca']), ('les-menuires', 'Bd de la Masse', 'verte', ['BD Masse']),
    ('les-menuires', 'Bd de la Tête', 'bleue', ['BD Tête']), ('les-menuires', 'Bd des Échauds', 'bleue', ['BD Echauds']),
    ('les-menuires', 'Bd du Doron', 'verte', ['Bd Doron']), ('les-menuires', 'Bd du France', 'bleue', ['BD France']),
    ('les-menuires', 'Boulevard du Sunny', 'bleue', ['BD Sunny']), ('les-menuires', 'Bettex', 'bleue', ['Bettex Haut', 'Bettex Bas']),
    ('les-menuires', 'Chemin des Vallons', 'bleue', ['Chemin Vallons']), ('les-menuires', 'Gros Tougne', 'bleue', ['Gros Tougne Haut', 'Gros Tougne Bas']),
    ('les-menuires', 'La Violette', 'verte', ['Violette Haut', 'Violette Bas']), ('les-menuires', 'Les Enverses', 'bleue', ['Enverses']),
    ('les-menuires', 'Loy', 'bleue', ['BD Loy']), ('les-menuires', 'Léo Lacroix', 'noire', ['Léo Lacroix Haut', 'Léo Lacroix Bas']),
    ('les-menuires', 'Pylônes', 'noire', ['Les Pylônes']), ('les-menuires', 'Pâturages', 'bleue', ['Paturages Haut', 'Paturages Bas']),
    ('val-thorens', "La croix d'Antide", 'verte', ["Croix d'Antide"]), ('val-thorens', 'Combe Rosaël', 'noire', ['Combe de Rosaël']),
    ('val-thorens', 'Arolles', 'noire', ['Arolle']), ('val-thorens', 'Goitschel', 'noire', ['Marielle Goitschel']),
    ('val-thorens', 'Les ours', 'bleue', ['Ours']), ('val-thorens', 'Les vires', 'rouge', ['Vires']),
    ('val-thorens', 'Traversée de Montaulever', 'bleue', ['Traversée Montaulever VT']),
    ('courchevel', "L'Éclipse", 'noire', ['Eclipse']), ('courchevel', 'Lac Creux', 'bleue', ['Lac des Creux']),
    ('courchevel', 'Murettes', 'rouge', ['Murette']), ('courchevel', 'Petites Bosses', 'verte', ['Petite Bosse']),
    ('courchevel', 'Renard', 'verte', ['Renards']),
    ('courchevel', 'Pyramides 1 et 2', None, ['Pyramides 1', 'Pyramides 2']), ('courchevel', 'Loze A et B', None, ['Loze A', 'Loze B'])]}

def norm(s):
    s = unicodedata.normalize('NFD', html.unescape(s).lower().replace('œ', 'oe'))
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r'\bboulevard\b', 'bd', s)
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())

def page(s):
    p = subprocess.run(['curl', '-sSL', '-m', '40', '-D', '-', B + s], capture_output=True, text=True)
    t = p.stdout
    if p.returncode or 'prl__state-track-item' not in t:
        return s, None, {'erreur': (p.stderr or 'page sans liste')[:300]}
    age = re.search(r'(?im)^age:\s*(\d+)', t)
    items = []
    for b in t.split('prl__state-track-item')[1:]:
        n = re.search(r'label-container">\s*<span>(.*?)</span>', b, re.S)
        g = re.search(r'class="tag tag--[^"]*">\s*(.*?)\s*</span>', b, re.S)
        h = re.search(r'label-schedule">\s*(\d\d:\d\d)\s+(\d\d:\d\d)', b)
        c = re.search(r'<circle[^>]*fill="(#\w+)"', b)
        if n:
            items.append({'nom': html.unescape(n[1]).strip().rstrip('.'), 'statut': html.unescape(g[1]) if g else 'inconnu',
                          'ouverture': h[1] if h else None, 'fermeture': h[2] if h else None,
                          'fill': c[1].upper() if c else None,
                          'tapis': 'M216.3 192.6' in b.split('label-container', 1)[0]})
    return s, items, {'releve_le': datetime.now(ZoneInfo('Europe/Paris')).isoformat(timespec='seconds'),
                      'age_cache_s': int(age[1]) if age else None, 'elements': len(items)}

def main():
    d = json.load(open(R + 'domaine-3V.json'))
    hor = json.load(open(R + 'horaires/horaires-3V.json'))['horaires']
    with ThreadPoolExecutor(4) as e: res = list(e.map(page, S))
    now = datetime.now(ZoneInfo('Europe/Paris'))
    pages = {s: i for s, i, _ in res}
    out = {'releve_le': now.isoformat(timespec='seconds'), 'source': {s: {'url': B + s, **m} for s, _, m in res},
           'avertissement': 'À confirmer sur place ou dans l’appli officielle.', 'remontees': {}, 'pistes': {}}
    used = set()
    def find(s, name, piste, couleur=None):
        c = [(i, x) for i, x in enumerate(pages.get(s) or []) if bool(x['fill']) == piste and norm(x['nom']) == norm(name)]
        if len({x['statut'] for _, x in c}) > 1 and couleur:
            c = [(i, x) for i, x in c if FILL.get(x['fill']) == couleur] or c
        if len(c) > 1 and not all(x['tapis'] for _, x in c):  # tapis débutants homonymes (Reberty, Preyerand)
            c = [(i, x) for i, x in c if not x['tapis']]
        used.update((s, i) for i, _ in c)
        if not c: return None
        st = {x['statut'] for _, x in c}
        x = dict(c[0][1]); x['statut'] = st.pop() if len(st) == 1 else 'inconnu'  # homonymes contradictoires
        return x
    def cherche(s, name, piste, couleur=None):
        x = find(s, name, piste, couleur)
        a = ALIAS.get((s, name, couleur))
        if x or not a: return x
        parts = [find(s, n, piste, couleur) for n in a]
        if not all(parts): return None
        st = {y['statut'] for y in parts}
        # tronçons de statuts différents : « Partiel », détail dans nom_site
        return {**parts[0], 'nom': ' + '.join(f"{y['nom']} ({y['statut']})" for y in parts) if len(parts) > 1 else parts[0]['nom'],
                'statut': st.pop() if len(st) == 1 else 'Partiel'}
    def rec(o, x, s):
        return {'nom': o['nom'], 'station_site': s, 'statut': x['statut'] if x else 'inconnu',
                **({'ouverture': x['ouverture'], 'fermeture': x['fermeture'], 'nom_site': x['nom']} if x else {})}
    for r in d['remontees']:
        h = hor.get(r['id'], {}); s, n = REMONTEES.get(r['id'], (h.get('station_site'), h.get('nom_site') or r['nom']))
        out['remontees'][r['id']] = rec(r, cherche(s, n, False) if s else None, s)
    for p in d['pistes']:
        s = PAGE.get(p['station'])
        out['pistes'][p['id']] = {**rec(p, cherche(s, PISTES.get(p['id'], p['nom']), True, p['couleur']), s), 'couleur': p['couleur']}
    # référence : horaires-3V.json, sinon horaires de domaine-3V.json (remontées ajoutées depuis)
    hor = {**{r['id']: r['horaires'] for r in d['remontees'] if r.get('horaires')}, **hor}
    # horaires du jour comparés à la référence validée (horaires-3V.json, jamais modifiée)
    out['horaires_modifies'] = [
        {'id': i, 'nom': x['nom'], 'reference': [hor[i].get('ouverture'), hor[i].get('fermeture')], 'jour': [x['ouverture'], x['fermeture']]}
        for i, x in out['remontees'].items() if x.get('fermeture') and x['statut'] != 'inconnu' and i in hor
        and (x['ouverture'], x['fermeture']) != (hor[i].get('ouverture'), hor[i].get('fermeture'))]
    for k in ('remontees', 'pistes'):
        out[k + '_fermees'] = [i for i, x in out[k].items() if x['statut'].startswith('Ferm')]
        out[k + '_inconnues'] = [i for i, x in out[k].items() if x['statut'] == 'inconnu']
    out['site_non_rapproches'] = [{'station_site': s, **x} for s in S for i, x in enumerate(pages[s] or []) if (s, i) not in used]
    f = sys.argv[1] if len(sys.argv) > 1 else f'{R}etat-du-jour/{now:%Y-%m-%d}.json'
    json.dump(out, open(f, 'w'), ensure_ascii=False, indent=1)
    # Fermetures lues par l'application (etat.json à côté de index.html). Une piste « Partiel » compte comme fermée.
    if any(pages.values()):
        ferm = out['remontees_fermees'] + out['pistes_fermees'] + [i for i, x in out['pistes'].items() if x['statut'] == 'Partiel']
        g = sys.argv[2] if len(sys.argv) > 2 else R + 'application/etat.json'
        json.dump({'jour': f'{now:%Y-%m-%d}', 'releve_le': out['releve_le'], 'fermees': ferm,
                   'stations_manquantes': [s for s in S if not pages[s]]}, open(g, 'w'), ensure_ascii=False)
        print(g, len(ferm), 'fermetures pour l’application')
    print(f, json.dumps(out['source'], ensure_ascii=False))
    print('horaires modifiés', json.dumps(out['horaires_modifies'], ensure_ascii=False))
    sans = [r['id'] for r in d['remontees'] if not out['remontees'][r['id']]['station_site']] + [p['id'] for p in d['pistes'] if not out['pistes'][p['id']]['station_site']]
    if sans: print('ATTENTION, éléments sans page du site (à ajouter dans le script) :', sans)
    for k in ('remontees', 'pistes'): print(k, len(out[k]), 'fermées', len(out[k + '_fermees']), 'inconnues', len(out[k + '_inconnues']))
main()
