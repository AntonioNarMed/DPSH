"""El Excel, con dos hojas:

- «Licitaciones»: solo las que se pueden presentar (en plazo o con anuncio previo). Añade las nuevas, actualiza
  estado y plazo de las que ya están y quita las cerradas.
- «Obras adjudicadas»: obras de las zonas ya adjudicadas, para ofrecer el control de calidad a la constructora.
  Se añaden y se actualizan (p. ej. al formalizarse), pero no se quitan.

Las columnas se buscan por su título, así que se pueden mover o añadir columnas propias;
lo que escribas en «Notas» (o en columnas nuevas) no se toca nunca.
"""
import io
from copy import copy
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HOJA = 'Licitaciones'
COLUMNAS = [  # título, clave, ancho
    ('Detectada', 'detectada', 11), ('Fin de plazo', 'fin_plazo', 16), ('Objeto', 'objeto', 60),
    ('Lote', 'lote_txt', 34),
    ('Organismo', 'organismo', 34), ('Importe sin IVA (€)', 'importe_sin_iva', 15),
    ('Valor estimado (€)', 'valor_estimado', 15), ('Tipo', 'tipo', 12), ('Procedimiento', 'procedimiento', 18),
    ('Lugar', 'lugar', 20), ('CPV', 'cpv_txt', 22), ('Estado', 'estado_txt', 20), ('Expediente', 'expediente', 18),
    ('Motivo', 'motivo', 24), ('Enlace', 'enlace', 12), ('Pliego administrativo', 'doc_pcap', 13),
    ('Pliego técnico', 'doc_ppt', 13), ('Otros documentos', 'doc_otros', 30), ('Notas', None, 30), ('ID', 'id', 10),
]
DOCS = ('doc_pcap', 'doc_ppt', 'doc_otros')
ACTUALIZAR = ('fin_plazo', 'estado_txt', 'importe_sin_iva', 'valor_estimado') + DOCS

HOJA_OBRAS = 'Obras adjudicadas'
COLUMNAS_OBRAS = [
    ('Detectada', 'detectada', 11), ('Adjudicada el', 'fecha_adjudicacion', 13), ('Obra', 'objeto', 60),
    ('Lugar', 'lugar', 20), ('Organismo', 'organismo', 34), ('Adjudicataria', 'adjudicataria', 34),
    ('CIF', 'cif', 12), ('Importe adjudicación sin IVA (€)', 'importe_adjudicacion', 16),
    ('Presupuesto licitación sin IVA (€)', 'importe_sin_iva', 16), ('Control de calidad', 'control_calidad', 40),
    ('Estado', 'estado_txt', 14), ('Expediente', 'expediente', 18), ('Enlace', 'enlace', 12),
    ('Pliego administrativo', 'doc_pcap', 13), ('Pliego técnico', 'doc_ppt', 13), ('Otros documentos', 'doc_otros', 30),
    ('Notas', None, 30), ('ID', 'id', 10),
]
ACTUALIZAR_OBRAS = ('fecha_adjudicacion', 'adjudicataria', 'cif', 'importe_adjudicacion', 'control_calidad',
                    'estado_txt') + DOCS
# columna → campo con la dirección del enlace
ENLACES = {'enlace': 'enlace', 'doc_pcap': 'doc_pcap', 'doc_ppt': 'doc_ppt', 'doc_otros': 'doc_otros_uri'}

AZUL = PatternFill('solid', start_color='1F4E78')
VERDE = PatternFill('solid', start_color='385723')
IMPORTES = ('importe_sin_iva', 'valor_estimado', 'importe_adjudicacion')
FECHAS = ('detectada', 'fecha_adjudicacion')
LARGAS = ('Objeto', 'Obra', 'Organismo', 'Lote', 'Adjudicataria', 'Control de calidad', 'Otros documentos')


def _valor(clave, d):
    v = d.get(clave)
    if clave in FECHAS and v:
        try:
            return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
        except ValueError:
            return v
    if clave in ('enlace', 'doc_pcap', 'doc_ppt') and v:
        return 'Abrir'
    return v if v not in (None, '') else None


def _enlazar(c, clave, d):
    uri = d.get(ENLACES.get(clave, ''), '')
    if uri:
        c.hyperlink = uri
        c.font = Font(color='0563C1', underline='single')


def _hoja(wb, nombre, columnas, color):
    """La hoja con sus cabeceras (la crea si no existe; si falta alguna columna, la añade al final)."""
    if nombre in wb.sheetnames:
        ws = wb[nombre]
    elif len(wb.sheetnames) == 1 and wb.active.max_row == 1 and wb.active['A1'].value is None:
        ws = wb.active
        ws.title = nombre
    else:
        ws = wb.create_sheet(nombre)
    cab = {str(c.value).strip(): c.column for c in ws[1] if c.value}
    for tit, _, ancho in columnas:
        if tit not in cab:
            col = (max(cab.values()) + 1) if cab else 1
            c = ws.cell(1, col, tit)
            c.font, c.fill = Font(bold=True, color='FFFFFF'), color
            c.alignment = Alignment(vertical='center', wrap_text=True)
            ws.column_dimensions[get_column_letter(col)].width = ancho
            cab[tit] = col
    ws.freeze_panes = 'A2'
    ws.row_dimensions[1].height = 30
    return ws, cab


def _poner(ws, cab, columnas, actualizar, filas, admitir=lambda d: True):
    """Añade las filas nuevas y actualiza las que ya están (por la columna ID). Devuelve (nuevas, actualizadas)."""
    col_id = cab['ID']
    existentes = {str(ws.cell(r, col_id).value): r for r in range(2, ws.max_row + 1) if ws.cell(r, col_id).value}
    nuevas = actualizadas = 0
    for d in filas:
        r = existentes.get(d['id'])
        if r:
            cambio = False
            for tit, clave, _ in columnas:
                if clave in actualizar:
                    v = _valor(clave, d)
                    c = ws.cell(r, cab[tit])
                    uri = d.get(ENLACES.get(clave, ''), '')
                    if v is not None and (c.value != v or (uri and (not c.hyperlink or c.hyperlink.target != uri))):
                        c.value = v
                        if clave in IMPORTES:
                            c.number_format = '#,##0.00'
                        _enlazar(c, clave, d)
                        c.alignment = Alignment(vertical='top', wrap_text=tit in LARGAS)
                        cambio = True
            actualizadas += cambio
            continue
        if not admitir(d):
            continue
        r = ws.max_row + 1
        while r > 2 and all(ws.cell(r - 1, c).value in (None, '') for c in cab.values()):
            r -= 1                             # aprovecha filas vacías del final
        for tit, clave, _ in columnas:
            if not clave:
                continue
            c = ws.cell(r, cab[tit], _valor(clave, d))
            c.alignment = Alignment(vertical='top', wrap_text=tit in LARGAS)
            if clave in IMPORTES:
                c.number_format = '#,##0.00'
            elif clave in FECHAS:
                c.number_format = 'DD/MM/YYYY'
            elif clave in ENLACES:
                _enlazar(c, clave, d)
        existentes[d['id']] = r
        nuevas += 1
    return nuevas, actualizadas


ABIERTAS = ('En plazo', 'Anuncio previo')


def abierta(estado_txt, fin_plazo, ahora: str) -> bool:
    """Se puede presentar: en plazo (y sin pasar la hora límite) o con el plazo a punto de abrir."""
    if estado_txt not in ABIERTAS:
        return False
    fin = str(fin_plazo or '')
    return not fin or fin[:16] > ahora[:16]


def _quitar(ws, cab, seguir):
    """Borra las filas para las que seguir(fila) es False y sube las demás
    (a mano: openpyxl no mueve los enlaces al borrar filas)."""
    cols = range(1, ws.max_column + 1)
    quedan, quitadas = [], 0
    for r in range(2, ws.max_row + 1):
        if all(ws.cell(r, c).value in (None, '') for c in cols):
            continue
        if seguir(r):
            quedan.append([(ws.cell(r, c).value, ws.cell(r, c).hyperlink.target if ws.cell(r, c).hyperlink else None,
                            copy(ws.cell(r, c)._style)) for c in cols])
        else:
            quitadas += 1
    if not quitadas:
        return 0
    for r in range(2, ws.max_row + 1):
        for c in cols:
            ws.cell(r, c).value, ws.cell(r, c).hyperlink = None, None
    for i, celdas in enumerate(quedan, 2):
        for c, (v, enlace, estilo) in zip(cols, celdas):
            cel = ws.cell(i, c, v)
            cel._style = estilo
            if enlace:
                cel.hyperlink = enlace
    if ws.max_row > len(quedan) + 1:
        ws.delete_rows(len(quedan) + 2, ws.max_row - len(quedan) - 1)
    return quitadas


def combinar(contenido: bytes | None, filas: list[dict], ahora: str = '', quitar=frozenset(),
             obras: list[dict] | None = None, quitar_obras=frozenset()) -> tuple[bytes, int, int]:
    """Devuelve (excel, añadidas, actualizadas) sumando las dos hojas. `ahora` es 'AAAA-MM-DD HH:MM' en hora local."""
    ahora = ahora or datetime.now().strftime('%Y-%m-%d %H:%M')
    wb = load_workbook(io.BytesIO(contenido)) if contenido else Workbook()

    ws, cab = _hoja(wb, HOJA, COLUMNAS, AZUL)
    nuevas, act = _poner(ws, cab, COLUMNAS, ACTUALIZAR, filas,
                         lambda d: abierta(d.get('estado_txt'), d.get('fin_plazo'), ahora))
    # fuera las que ya no se pueden presentar (plazo acabado, adjudicadas, anuladas…) o ya no encajan
    _quitar(ws, cab, lambda r: str(ws.cell(r, cab['ID']).value) not in quitar and
            abierta(ws.cell(r, cab['Estado']).value, ws.cell(r, cab['Fin de plazo']).value, ahora))
    ws.auto_filter.ref = f'A1:{get_column_letter(ws.max_column)}{max(ws.max_row, 2)}'

    if obras is not None or HOJA_OBRAS in wb.sheetnames:
        wo, co = _hoja(wb, HOJA_OBRAS, COLUMNAS_OBRAS, VERDE)
        n, a = _poner(wo, co, COLUMNAS_OBRAS, ACTUALIZAR_OBRAS, obras or [])
        if quitar_obras:
            _quitar(wo, co, lambda r: str(wo.cell(r, co['ID']).value) not in quitar_obras)
        wo.auto_filter.ref = f'A1:{get_column_letter(wo.max_column)}{max(wo.max_row, 2)}'
        nuevas, act = nuevas + n, act + a
    wb.active = wb.sheetnames.index(HOJA)
    sal = io.BytesIO()
    wb.save(sal)
    return sal.getvalue(), nuevas, act
