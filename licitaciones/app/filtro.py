"""Decide si una licitación es de control de calidad en obras y de la zona que interesa."""
import unicodedata

OBRA = ('obra', 'urbaniz', 'edific', 'carretera', 'pavimenta', 'construc', 'rehabilita', 'infraestructura',
        'abastecimiento', 'saneamiento', 'depuradora', 'puente', 'firme', 'asfalt', 'reforma', 'ampliacion',
        'nave', 'colegio', 'instituto', 'centro de salud', 'hospital', 'vivienda', 'polideportivo', 'piscina',
        'estructura', 'cimentacion', 'hormigon', 'terraplen', 'explanada', 'viales')
DUDOSAS = ('ensayo', 'laboratorio', 'geotecn', 'control de calidad', 'control calidad', 'calidad de obra',
           'asistencia tecnica', 'control y vigilancia', 'direccion facultativa')
# Cosas con CPV de ensayos o inspección que no son control de calidad de obras
AJENAS = ('ascensor', 'elevacion', 'vehiculo', 'itv', 'i.t.v', 'tacografo', 'agua de consumo', 'aguas de consumo',
          'agua potable', 'aguas residuales', 'depuracion de aguas', 'e.d.a.r', 'edar', 'analitic', 'droga', 'orina',
          'alimento', 'legionel', 'gases', 'instalaciones industriales', 'reglamentari', 'oca ', '(oca)',
          'commissioning', 'comisionado', 'puesta en funcionamiento', 'mantenimiento', 'isotop', 'aguas subterraneas',
          'calidad del aire', 'ruido', 'radiolog', 'sanitari', 'clinic', 'veterinari', 'textil', 'obras de arte')
# Contratos de proyecto o dirección: el control de calidad va incluido, no se licita aparte
PROYECTO = ('redaccion', 'proyecto basico', 'proyecto de ejecucion', 'direccion facultativa', 'concurso de proyectos',
            'coordinacion de seguridad', 'coordinacion en materia de seguridad')
GEOTECNIA = ('713515', '71332')        # investigación del suelo e ingeniería geotécnica: valen sin más
TIPOS_OBRA = ('Obras', 'Concesión de obras')


def normal(s: str) -> str:
    s = unicodedata.normalize('NFD', (s or '').lower())
    return ' '.join(''.join(c for c in s if unicodedata.category(c) != 'Mn').split())


def en_zona(d: dict, nuts: list, cps: list) -> bool:
    """Manda el lugar de ejecución. Solo si no lo indica se mira el código postal del organismo: muchos
    organismos estatales tienen la sede en Madrid y contratan en toda España."""
    concretos = [n for n in d.get('nuts', []) if len(n.strip()) > 2]
    if concretos:
        return any(n.upper().startswith(p.upper()) for n in concretos for p in nuts)
    if d.get('nuts'):                      # solo «ES»: ámbito estatal
        return False
    cp = (d.get('cp_organismo') or '').strip()
    return bool(cp) and any(cp.startswith(p) for p in cps)


def clasificar(d: dict, cpvs: list, palabras: list):
    """('si' | 'duda' | 'no', motivo). Mira el contrato entero y, si no encaja, cada lote por separado.
    Si encajan solo algunos lotes, los apunta en d['lotes_ok']."""
    d['lotes_ok'] = []
    principal = dict(d, cpv=d.get('cpv_principal', d.get('cpv', [])) if d.get('lotes') else d.get('cpv', []))
    clase, motivo = _clasificar(principal, cpvs, palabras)
    if clase == 'si' and d.get('tipo') in TIPOS_OBRA:
        clase, motivo = 'duda', 'es la obra en sí (el control de calidad va dentro)'
    if clase == 'si' or not d.get('lotes'):
        return clase, motivo
    contexto = normal(d.get('objeto') or d.get('titulo'))
    for lote in d['lotes']:
        nombre = normal(lote['nombre'])
        if not nombre or any(p in nombre for p in PROYECTO) or any(a in nombre + ' ' + contexto for a in AJENAS):
            continue
        # el objeto general va detrás del nombre del lote: «… obras de rehabilitación …» da el contexto de obra
        c, m = _clasificar({'objeto': lote['nombre'] + ' | ' + contexto, 'cpv': lote['cpv'] or principal['cpv']},
                           cpvs, palabras, filtrar_contexto=False)
        # el propio lote tiene que decir que es control de calidad, ensayos o geotecnia (el CPV solo no basta)
        propio = any(normal(p) in nombre for p in palabras) or any(x.startswith(GEOTECNIA) for x in lote['cpv'])
        if c == 'si' and propio:
            d['lotes_ok'].append(lote)
            motivo = motivo if d['lotes_ok'][1:] else f'Lote {lote["id"]}: {m}'
    if d['lotes_ok']:
        return 'si', motivo
    return clase, motivo


def _clasificar(d: dict, cpvs: list, palabras: list, filtrar_contexto=True):
    texto = normal(d.get('objeto') or d.get('titulo'))
    cods = d.get('cpv', [])
    cpv = next((c for c in cods for p in cpvs if c.startswith(p)), '')
    kw = next((p for p in palabras if normal(p) in texto), '')
    obra = any(c.startswith('45') for c in cods) or any(o in texto for o in OBRA)
    if filtrar_contexto:
        ajena = next((a for a in AJENAS if a in texto), '')
        if ajena:
            return ('duda', f'parece de otro tipo («{ajena.strip()}»)') if (kw or cpv) else ('no', '')
        if any(p in texto for p in PROYECTO) and (kw or cpv):
            return 'duda', 'proyecto o dirección de obra que incluye el control'
    if cpv.startswith(GEOTECNIA):
        return 'si', f'CPV {cpv}'
    if kw and obra:
        return 'si', f'«{kw}»'
    if cpv and obra:
        return 'si', f'CPV {cpv}'
    if kw:
        return 'duda', f'«{kw}» pero no está claro que sea de obras'
    if cpv:
        return 'duda', f'CPV {cpv} pero no está claro que sea de obras'
    if any(c.startswith(('45', '71')) for c in cods) and any(p in texto for p in DUDOSAS):
        return 'duda', 'obra o ingeniería con alguna palabra parecida'
    return 'no', ''
