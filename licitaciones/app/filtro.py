"""Decide si una licitación es de control de calidad en obras y de la zona que interesa."""
import unicodedata

OBRA = ('obra', 'urbaniz', 'edific', 'carretera', 'pavimenta', 'construc', 'rehabilita', 'infraestructura',
        'abastecimiento', 'saneamiento', 'depuradora', 'puente', 'firme', 'asfalt', 'reforma', 'ampliacion',
        'nave', 'colegio', 'instituto', 'centro de salud', 'hospital', 'vivienda', 'polideportivo', 'piscina')
DUDOSAS = ('ensayo', 'laboratorio', 'geotecn', 'control de calidad', 'control calidad', 'calidad de obra',
           'asistencia tecnica', 'control y vigilancia', 'direccion facultativa')


def normal(s: str) -> str:
    s = unicodedata.normalize('NFD', (s or '').lower())
    return ' '.join(''.join(c for c in s if unicodedata.category(c) != 'Mn').split())


def en_zona(d: dict, nuts: list, cps: list) -> bool:
    if any(n.upper().startswith(p.upper()) for n in d.get('nuts', []) for p in nuts):
        return True
    cp = (d.get('cp_organismo') or '').strip()
    return bool(cp) and any(cp.startswith(p) for p in cps)


def clasificar(d: dict, cpvs: list, palabras: list):
    """('si' | 'duda' | 'no', motivo)."""
    texto = normal(d.get('objeto') or d.get('titulo'))
    cods = d.get('cpv', [])
    cpv = next((c for c in cods for p in cpvs if c.startswith(p)), '')
    if cpv:
        return 'si', f'CPV {cpv}'
    kw = next((p for p in palabras if normal(p) in texto), '')
    obra = any(c.startswith(('45', '71')) for c in cods) or any(o in texto for o in OBRA)
    if kw and obra:
        return 'si', f'«{kw}»'
    if kw:
        return 'duda', f'«{kw}» pero no está claro que sea de obras'
    if any(c.startswith(('45', '71')) for c in cods) and any(p in texto for p in DUDOSAS):
        return 'duda', 'obra o ingeniería con alguna palabra parecida'
    return 'no', ''
