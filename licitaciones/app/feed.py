"""Lectura de los datos abiertos de la Plataforma de Contratación del Sector Público (ATOM + CODICE).

Cada archivo ATOM trae unas 500 entradas, de la más reciente a la más antigua, y enlaza con el
anterior mediante <link rel="next">. Una licitación vuelve a aparecer cada vez que cambia
(nuevo anuncio, adjudicación…), así que se identifica por el <id> de la entrada.
"""
import xml.etree.ElementTree as ET
from datetime import datetime

FEEDS = {
    'perfiles': 'https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom',
    'agregadas': 'https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom',
}

ESTADOS = {'PRE': 'Anuncio previo', 'PUB': 'En plazo', 'EV': 'Pendiente de adjudicación', 'ADJ': 'Adjudicada',
           'RES': 'Resuelta', 'ANUL': 'Anulada'}
TIPOS = {'1': 'Suministros', '2': 'Servicios', '3': 'Obras', '21': 'Gestión de servicios públicos',
         '22': 'Concesión de servicios', '31': 'Concesión de obras', '40': 'Colaboración público-privada',
         '7': 'Administrativo especial', '8': 'Privado', '50': 'Patrimonial', '999': 'Otros'}
PROCEDIMIENTOS = {'1': 'Abierto', '2': 'Restringido', '3': 'Negociado sin publicidad', '4': 'Negociado con publicidad',
                  '5': 'Diálogo competitivo', '6': 'Contrato menor', '7': 'Derivado de acuerdo marco',
                  '8': 'Concurso de proyectos', '9': 'Abierto simplificado', '10': 'Asociación para la innovación',
                  '11': 'Derivado de asociación para la innovación', '12': 'Basado en sistema dinámico',
                  '13': 'Licitación con negociación', '100': 'Normas internas', '999': 'Otros'}


def _ln(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def _hijo(el, *nombres):
    """Primer descendiente directo que sigue la ruta de nombres locales."""
    for n in nombres:
        if el is None:
            return None
        el = next((c for c in el if _ln(c.tag) == n), None)
    return el


def _txt(el, *nombres):
    e = _hijo(el, *nombres)
    return (e.text or '').strip() if e is not None and e.text else ''


def _todos(el, nombre):
    return [e for e in el.iter() if _ln(e.tag) == nombre]


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def fecha(s: str):
    """'2026-12-16T19:04:05.123+01:00' → datetime con zona."""
    if not s:
        return None
    s = s.strip().replace('Z', '+00:00')
    if '.' in s:                          # fracciones de segundo de longitud variable
        ini, _, resto = s.partition('.')
        zona = ''
        for sig in ('+', '-'):
            if sig in resto:
                zona = sig + resto.split(sig, 1)[1]
        s = ini + zona
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def entrada(e) -> dict:
    """Saca de una <entry> lo que interesa para el Excel y para el filtro."""
    d = {'id': _txt(e, 'id'), 'titulo': _txt(e, 'title'), 'actualizada': _txt(e, 'updated'), 'enlace': ''}
    lk = _hijo(e, 'link')
    if lk is not None:
        d['enlace'] = lk.get('href', '')
    cfs = next((c for c in e if _ln(c.tag) == 'ContractFolderStatus'), None)
    if cfs is None:
        return d
    d['expediente'] = _txt(cfs, 'ContractFolderID')
    d['estado'] = _txt(cfs, 'ContractFolderStatusCode')
    party = _hijo(cfs, 'LocatedContractingParty', 'Party')
    d['organismo'] = _txt(party, 'PartyName', 'Name') if party is not None else ''
    d['cp_organismo'] = _txt(party, 'PostalAddress', 'PostalZone') if party is not None else ''
    d['ciudad_organismo'] = _txt(party, 'PostalAddress', 'CityName') if party is not None else ''
    pp = _hijo(cfs, 'ProcurementProject')
    if pp is not None:
        d['objeto'] = _txt(pp, 'Name')
        d['tipo'] = TIPOS.get(_txt(pp, 'TypeCode'), _txt(pp, 'TypeCode'))
        d['importe_sin_iva'] = _num(_txt(pp, 'BudgetAmount', 'TaxExclusiveAmount'))
        d['importe_con_iva'] = _num(_txt(pp, 'BudgetAmount', 'TotalAmount'))
        d['valor_estimado'] = _num(_txt(pp, 'BudgetAmount', 'EstimatedOverallContractAmount'))
    # CPV y lugar, del contrato y de sus lotes
    d['cpv'] = sorted({(x.text or '').strip() for x in _todos(cfs, 'ItemClassificationCode') if x.text})
    d['cpv_principal'] = sorted({(x.text or '').strip() for x in _todos(pp, 'ItemClassificationCode') if x.text}) if pp is not None else []
    d['lotes'] = []
    for lot in (c for c in cfs if _ln(c.tag) == 'ProcurementProjectLot'):
        lpp = _hijo(lot, 'ProcurementProject')
        d['lotes'].append({
            'id': _txt(lot, 'ID'), 'nombre': _txt(lpp, 'Name') if lpp is not None else '',
            'cpv': sorted({(x.text or '').strip() for x in _todos(lot, 'ItemClassificationCode') if x.text}),
            'importe_sin_iva': _num(_txt(lpp, 'BudgetAmount', 'TaxExclusiveAmount')) if lpp is not None else None,
            'valor_estimado': _num(_txt(lpp, 'BudgetAmount', 'EstimatedOverallContractAmount')) if lpp is not None else None,
        })
    nuts, lugares = set(), []
    for rl in _todos(cfs, 'RealizedLocation'):
        c = _txt(rl, 'CountrySubentityCode')
        if c:
            nuts.add(c)
        lugar = _txt(rl, 'Address', 'CityName') or _txt(rl, 'CountrySubentity')
        if lugar and lugar not in lugares:
            lugares.append(lugar)
    d['nuts'] = sorted(nuts)
    d['lugar'] = ', '.join(lugares) or d['ciudad_organismo']
    tp = _hijo(cfs, 'TenderingProcess')
    if tp is not None:
        d['procedimiento'] = PROCEDIMIENTOS.get(_txt(tp, 'ProcedureCode'), _txt(tp, 'ProcedureCode'))
        fin = _txt(tp, 'TenderSubmissionDeadlinePeriod', 'EndDate')
        hora = _txt(tp, 'TenderSubmissionDeadlinePeriod', 'EndTime')
        d['fin_plazo'] = (fin[:10] + (' ' + hora[:5] if hora else '')) if fin else ''
    # documentos: pliego administrativo (Legal…), técnico (Technical…) y otros (Additional…/GeneralDocument: proyecto…)
    d['documentos'] = []
    vistos = set()
    for ref in cfs.iter():
        tipo = _ln(ref.tag)
        if not tipo.endswith('DocumentReference'):
            continue
        uri = next(((u.text or '').strip() for u in ref.iter() if _ln(u.tag) == 'URI' and u.text), '')
        if not uri or uri in vistos:
            continue
        vistos.add(uri)
        clase = 'pcap' if tipo.startswith('Legal') else 'ppt' if tipo.startswith('Technical') else 'otro'
        d['documentos'].append({'clase': clase, 'nombre': _txt(ref, 'ID') or tipo, 'uri': uri})
    # criterios de adjudicación (a veces dicen «incremento del control de calidad», «ensayos adicionales»…)
    d['criterios'] = [t for t in (_txt(c, 'Description') for c in _todos(cfs, 'AwardingCriteria')) if t]
    # adjudicaciones: una por contrato o por lote
    d['adjudicaciones'] = []
    for tr in (c for c in cfs if _ln(c.tag) == 'TenderResult'):
        wp = _hijo(tr, 'WinningParty')
        nombre = _txt(wp, 'PartyName', 'Name') if wp is not None else ''
        if not nombre:
            continue
        atp = _hijo(tr, 'AwardedTenderedProject')
        d['adjudicaciones'].append({
            'resultado': _txt(tr, 'ResultCode'), 'fecha': _txt(tr, 'AwardDate')[:10],
            'adjudicataria': nombre, 'cif': _txt(wp, 'PartyIdentification', 'ID'),
            'lote': _txt(atp, 'ProcurementProjectLotID') if atp is not None else '',
            'importe': _num(_txt(atp, 'LegalMonetaryTotal', 'TaxExclusiveAmount')) if atp is not None else None,
        })
    return d


def leer(ruta: str):
    """Recorre un archivo ATOM sin cargarlo entero. Devuelve (entradas, enlace_siguiente)."""
    entradas, siguiente = [], ''
    pila = []
    for ev, el in ET.iterparse(ruta, events=('start', 'end')):
        if ev == 'start':
            pila.append(_ln(el.tag))
            continue
        nombre = pila.pop()
        if nombre == 'link' and len(pila) == 1 and el.get('rel') == 'next':
            siguiente = el.get('href', '')
        elif nombre == 'entry' and len(pila) == 1:
            try:
                entradas.append(entrada(el))
            except Exception as ex:  # noqa: BLE001 - una entrada rara no debe parar la revisión
                entradas.append({'id': _txt(el, 'id'), 'error': str(ex)})
            el.clear()
    return entradas, siguiente
