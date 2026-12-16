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
    """('si' | 'duda' | 'no', motivo). Mira el contrato entero y, si no encaja, cada lote por separado.
    Si encajan solo algunos lotes, los apunta en d['lotes_ok']."""
    d['lotes_ok'] = []
    principal = dict(d, cpv=d.get('cpv_principal', d.get('cpv', [])) if d.get('lotes') else d.get('cpv', []))
    clase, motivo = _clasificar(principal, cpvs, palabras)
    if clase == 'si' or not d.get('lotes'):
        return clase, motivo
    contexto = normal(d.get('objeto') or d.get('titulo'))
    for lote in d['lotes']:
        # el nombre del lote va con el objeto general delante: «… obras de rehabilitación …» da el contexto de obra
        c, m = _clasificar({'objeto': lote['nombre'] + ' | ' + contexto, 'cpv': lote['cpv'] or principal['cpv']}, cpvs, palabras)
        if c == 'si' and normal(lote['nombre']) and (any(normal(p) in normal(lote['nombre']) for p in palabras)
                                                      or any(x.startswith(tuple(cpvs)) for x in lote['cpv'])):
            d['lotes_ok'].append(lote)
            motivo = motivo if d['lotes_ok'][1:] else f'Lote {lote["id"]}: {m}'
    if d['lotes_ok']:
        return 'si', motivo
    return clase, motivo


def _clasificar(d: dict, cpvs: list, palabras: list):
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
