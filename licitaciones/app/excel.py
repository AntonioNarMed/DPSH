"""El Excel de licitaciones: solo las que se pueden presentar (en plazo o con anuncio previo).

Añade las nuevas, actualiza estado y plazo de las que ya están y quita las cerradas.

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
    ('Motivo', 'motivo', 24), ('Enlace', 'enlace', 12), ('Notas', None, 30), ('ID', 'id', 10),
]
ACTUALIZAR = ('fin_plazo', 'estado_txt', 'importe_sin_iva', 'valor_estimado')
AZUL = PatternFill('solid', start_color='1F4E78')


def _valor(clave, d):
    v = d.get(clave)
    if clave == 'detectada' and v:
        return datetime.strptime(v[:10], '%Y-%m-%d').date()
    if clave == 'enlace' and v:
        return 'Abrir'
    return v if v not in (None, '') else None


def _nuevo():
    wb = Workbook()
    ws = wb.active
    ws.title = HOJA
    for i, (tit, _, ancho) in enumerate(COLUMNAS, 1):
        c = ws.cell(1, i, tit)
        c.font, c.fill = Font(bold=True, color='FFFFFF'), AZUL
        c.alignment = Alignment(vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.freeze_panes = 'A2'
    ws.row_dimensions[1].height = 30
    return wb


ABIERTAS = ('En plazo', 'Anuncio previo')


def abierta(estado_txt, fin_plazo, ahora: str) -> bool:
    """Se puede presentar: en plazo (y sin pasar la hora límite) o con el plazo a punto de abrir."""
    if estado_txt not in ABIERTAS:
        return False
    fin = str(fin_plazo or '')
    return not fin or fin[:16] > ahora[:16]


def _quitar_cerradas(ws, cab, ahora, quitar=frozenset()):
    """Borra las filas cerradas y sube las demás (a mano: openpyxl no mueve los enlaces al borrar filas)."""
    cols = range(1, ws.max_column + 1)
    quedan, quitadas = [], 0
    for r in range(2, ws.max_row + 1):
        if all(ws.cell(r, c).value in (None, '') for c in cols):
            continue
        if str(ws.cell(r, cab['ID']).value) not in quitar and \
                abierta(ws.cell(r, cab['Estado']).value, ws.cell(r, cab['Fin de plazo']).value, ahora):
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


def combinar(contenido: bytes | None, filas: list[dict], ahora: str = '', quitar=frozenset()) -> tuple[bytes, int, int]:
    """Devuelve (excel, añadidas, actualizadas). `ahora` es 'AAAA-MM-DD HH:MM' en hora local."""
    ahora = ahora or datetime.now().strftime('%Y-%m-%d %H:%M')
    wb = load_workbook(io.BytesIO(contenido)) if contenido else _nuevo()
    ws = wb[HOJA] if HOJA in wb.sheetnames else wb.worksheets[0]
    cab = {str(c.value).strip(): c.column for c in ws[1] if c.value}
    for tit, _, ancho in COLUMNAS:            # si alguien borró una columna, se vuelve a añadir al final
        if tit not in cab:
            col = ws.max_column + 1
            c = ws.cell(1, col, tit)
            c.font, c.fill = Font(bold=True, color='FFFFFF'), AZUL
            ws.column_dimensions[get_column_letter(col)].width = ancho
            cab[tit] = col
    col_id = cab['ID']
    existentes = {str(ws.cell(r, col_id).value): r for r in range(2, ws.max_row + 1) if ws.cell(r, col_id).value}
    nuevas = actualizadas = 0
    for d in filas:
        r = existentes.get(d['id'])
        if r:
            cambio = False
            for tit, clave, _ in COLUMNAS:
                if clave in ACTUALIZAR:
                    v = _valor(clave, d)
                    if v is not None and ws.cell(r, cab[tit]).value != v:
                        ws.cell(r, cab[tit]).value = v
                        cambio = True
            actualizadas += cambio
            continue
        if not abierta(d.get('estado_txt'), d.get('fin_plazo'), ahora):
            continue                           # ya cerrada: no se apunta
        r = ws.max_row + 1
        while r > 2 and all(ws.cell(r - 1, c).value in (None, '') for c in cab.values()):
            r -= 1                             # aprovecha filas vacías del final
        for tit, clave, _ in COLUMNAS:
            if not clave:
                continue
            c = ws.cell(r, cab[tit], _valor(clave, d))
            c.alignment = Alignment(vertical='top', wrap_text=tit in ('Objeto', 'Organismo', 'Lote'))
            if clave in ('importe_sin_iva', 'valor_estimado'):
                c.number_format = '#,##0.00'
            elif clave == 'detectada':
                c.number_format = 'DD/MM/YYYY'
            elif clave == 'enlace' and d.get('enlace'):
                c.hyperlink = d['enlace']
                c.font = Font(color='0563C1', underline='single')
        existentes[d['id']] = r
        nuevas += 1
    # fuera las que ya no se pueden presentar (plazo acabado, adjudicadas, anuladas…)
    _quitar_cerradas(ws, cab, ahora, quitar)
    ws.auto_filter.ref = f'A1:{get_column_letter(ws.max_column)}{max(ws.max_row, 2)}'
    sal = io.BytesIO()
    wb.save(sal)
    return sal.getvalue(), nuevas, actualizadas
