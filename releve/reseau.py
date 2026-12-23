"""Relève l'état du réseau -> reseau.json, lu par l'onglet « État du réseau ». Ne touche pas à etat.json.
Usage : python3 -I reseau.py [sortie]"""
import json, os, pathlib, subprocess, sys, tempfile
ici = pathlib.Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as t:
    subprocess.run([sys.executable, '-I', str(ici / 'releve.py'), t + '/r.json', t + '/etat.json'], check=True, stdout=subprocess.DEVNULL)
    r = json.load(open(t + '/r.json'))
C = {'Ouvert': 'o', 'Fermé': 'f', 'Fermé (hors saison)': 'h', 'Prévision': 'p', 'Partiel': 'm'}
manque = [s for s, m in r['source'].items() if 'erreur' in m]
if len(manque) == len(r['source']):
    sys.exit('site injoignable : reseau.json inchangé')
e = {i: C.get(x['statut'], '?') for k in ('remontees', 'pistes') for i, x in r[k].items()}
s = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ici / 'reseau.json')
tmp = s.with_suffix('.tmp')
tmp.write_text(json.dumps({'releve_le': r['releve_le'], 'stations_manquantes': manque, 'etats': e,
    'horaires': {x['id']: x['jour'] for x in r['horaires_modifies']}}, ensure_ascii=False, separators=(',', ':')))
os.replace(tmp, s)
print(s, r['releve_le'], {c: list(e.values()).count(c) for c in 'ofhpm?'}, manque)
