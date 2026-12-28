"""Ficheros que la app deja en la carpeta del expediente: golpeos_dpsh.csv y Datos_informe.xlsx."""
import datetime as dt
import io
import re
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook

N, STEP = 30, 0.2
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
         'septiembre', 'octubre', 'noviembre', 'diciembre']
SULFATOS = ('No se ha detectado contenido en sulfatos suficiente en el terreno, por lo que no es '
            'necesario el uso de cementos especiales en el hormigón.')

ORDEN = ['fecha', 'cliente', 'dni_cliente', 'telefono_cliente', 'email_cliente', 'localidad', 'direccion',
         'ref_catastral', 'superficie_solar', 'superficie', 'estado_solar', 'num_muestras', 'texto_sulfatos',
         'imagen_ubicacion_1', 'imagen_ubicacion_2', 'imagen_geologia_1', 'imagen_geologia_2',
         'tipo_construccion', 'tipo_terreno', 'imagen_dpl1', 'imagen_dpl2', 'imagen_dpl3', 'imagen_muestras',
         'foto_portada', 'entorno', 'obra', 'incluir_losa', 'fecha_dpsh', 'construccion_a_realizar',
         'num_plantas', 'sotano', 'antecedentes']
DESC = {
    'expediente': 'Nº de expediente (lo da el servidor al crear el expediente en la app)',
    'fecha': 'Fecha del informe', 'cliente': 'Nombre completo del cliente · Pasa solo a la ficha del Excel de ensayos (DPSH)',
    'dni_cliente': 'DNI o CIF del cliente', 'telefono_cliente': 'Teléfono del cliente', 'email_cliente': 'Correo del cliente',
    'localidad': 'Municipio donde se ubica la parcela · Pasa solo a la ficha del Excel de ensayos (DPSH)',
    'direccion': 'Dirección completa · Pasa solo a la ficha del Excel de ensayos (DPSH)',
    'ref_catastral': 'Referencia catastral de la parcela', 'superficie': 'Superficie construida en m2',
    'superficie_solar': 'Superficie del solar en m2',
    'estado_solar': 'Estado del solar en el momento de la visita', 'entorno': 'Entorno del solar',
    'obra': 'Tipo de obra · Pasa solo a la ficha del Excel de ensayos (DPSH)',
    'construccion_a_realizar': 'Construcción proyectada (ej.: una vivienda unifamiliar)',
    'num_plantas': 'Número de plantas sobre rasante', 'sotano': 'Texto sobre sótano (ej.: sin sótano)',
    'tipo_construccion': 'Tipo de construcción según CTE (C-0 a C-4). Sale en negrita en el informe',
    'tipo_terreno': 'Grupo de terreno según CTE (T-1 / T-2 / T-3). Sale en negrita en el informe',
    'fecha_dpsh': 'Fecha de realización de los ensayos DPSH', 'num_muestras': 'Número de tomas de muestras',
    'texto_sulfatos': 'Texto conclusión sulfatos', 'antecedentes': 'Otros antecedentes (texto libre; vacío = no sale)',
    'incluir_losa': 'Sí: el informe incluye la tensión y los asientos de la losa',
}
IMAGENES = {
    'imagen_ubicacion_1': 'imagenes/imagen_ubicacion_1.jpg', 'imagen_ubicacion_2': 'imagenes/imagen_ubicacion_2.jpg',
    'imagen_geologia_1': 'imagenes/imagen_geologia_1.png', 'imagen_geologia_2': 'imagenes/imagen_geologia_2.png',
    'imagen_dpl1': 'imagenes/imagen_dpl1.jpg', 'imagen_dpl2': 'imagenes/imagen_dpl2.jpg',
    'imagen_dpl3': 'imagenes/imagen_dpl3.jpg', 'imagen_muestras': 'imagenes/imagen_muestras.jpg',
    'foto_portada': 'imagenes/foto_portada.jpg',
}


CAMPOS_APP = ['cliente', 'dni_cliente', 'telefono_cliente', 'email_cliente', 'localidad', 'direccion', 'ref_catastral',
              'superficie_solar', 'superficie', 'estado_solar', 'num_muestras', 'entorno', 'obra', 'construccion_a_realizar',
              'num_plantas', 'sotano', 'antecedentes', 'tipo_construccion', 'tipo_terreno', 'incluir_losa']
POR_DEFECTO = {'tipo_construccion': 'C-0', 'tipo_terreno': 'T-1', 'incluir_losa': 'No'}
ALIAS = {'dni': 'dni_cliente', 'telefono': 'telefono_cliente', 'email': 'email_cliente'}


def largo(iso):
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', iso or '')
    return f'{int(m[3])} de {MESES[int(m[2]) - 1]} de {m[1]}' if m else ''


def fmt(x):
    return f'{x:.2f}'.replace('.', ',')


def csv_texto(e):
    filas = [f"expediente;{e.get('nombre', '')}", f"fecha;{e.get('fecha') or ''}", f"rechazo;{e.get('rechazo', 100)}",
             f"nivel_freatico;{e.get('nf') or ''}", 'profundidad;DPSH1;DPSH2;DPSH3']
    d = e.get('dpsh') or {}
    for i in range(N):
        vals = []
        for k in ('1', '2', '3'):
            a = d.get(k) or d.get(int(k)) or []
            vals.append('' if i >= len(a) or a[i] is None else str(a[i]))
        filas.append(';'.join([fmt(i * STEP)] + vals))
    for k in ('1', '2', '3'):
        o = (e.get('obs') or {}).get(k)
        if o:
            filas.append(f'obs_DPSH{k};"' + o.replace('"', '""') + '"')
    return ('﻿' + '\r\n'.join(filas)).encode('utf-8')


def _num(v):
    try:
        return float(str(v).replace(',', '.')) if '.' in str(v) or ',' in str(v) else int(v)
    except (TypeError, ValueError):
        return v


def valores(e):
    """Campo -> valor que la app quiere en Datos_informe (solo lo que tiene dato)."""
    c = e.get('cli') or {}
    v = {k: c.get(k) for k in ORDEN if c.get(k) not in (None, '')}
    v['fecha'] = largo(dt.datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat())
    if e.get('fecha'):
        v['fecha_dpsh'] = largo(e['fecha'])
    v.setdefault('texto_sulfatos', SULFATOS)
    if e.get('num'):
        v['expediente'] = e['num']
    for k in ('superficie', 'superficie_solar', 'num_plantas', 'num_muestras'):
        if k in v:
            v[k] = _num(v[k])
    return v


def datos_informe(existente: bytes | None, e) -> bytes:
    """Mete los datos del expediente en Datos_informe.xlsx sin tocar el resto del libro."""
    v = valores(e)
    if existente:
        wb = load_workbook(io.BytesIO(existente))
        ws = wb['Datos'] if 'Datos' in wb.sheetnames else wb.create_sheet('Datos', 0)
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = 'Datos'
        ws.append(['Campo', 'Valor', 'Descripción'])
        for k in ORDEN:
            ws.append([k, IMAGENES.get(k), DESC.get(k, '')])
        ws.column_dimensions['A'].width = 24
        ws.column_dimensions['B'].width = 46
        ws.column_dimensions['C'].width = 70
        for k in ('tipo_construccion', 'tipo_terreno', 'incluir_losa'):
            v.setdefault(k, {'tipo_construccion': 'C-0', 'tipo_terreno': 'T-1', 'incluir_losa': 'No'}[k])
    filas = {str(ws.cell(r, 1).value).strip().lower(): r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value}
    copias = {}                                         # filas de tu plantilla que la app llama de otra forma (DNI…)
    for alias, k in ALIAS.items():
        if alias in filas:
            if k not in filas:
                filas[k] = filas[alias]
            elif filas[k] != filas[alias]:
                copias[k] = filas[alias]
    # los campos que se rellenan en la app mandan: si allí están vacíos, se vacían también aquí
    # (así no se cuelan datos de ejemplo de la plantilla)
    for k in CAMPOS_APP:
        v.setdefault(k, POR_DEFECTO.get(k))
    for k, val in v.items():
        if k in IMAGENES:
            continue
        r = filas.get(k)
        if not r and val is None:
            continue
        if not r:
            r = ws.max_row + 1
            ws.cell(r, 1, k)
            ws.cell(r, 3, DESC.get(k, ''))
            filas[k] = r
        ws.cell(r, 2).value = val                       # (ws.cell(r, 2, None) no borraría la celda)
        if k in copias:
            ws.cell(copias[k], 2).value = val
    mg = ((e.get('cli') or {}).get('marco_geologico') or '').strip()
    if mg:
        h = wb['Marco geológico'] if 'Marco geológico' in wb.sheetnames else wb.create_sheet('Marco geológico')
        h['A1'] = mg
        h.column_dimensions['A'].width = 120
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def numero_en_excel(b: bytes | None) -> int | None:
    """Nº asignado a este expediente por la macro (hoja Contador del Excel del DPSH); None si aún no tiene."""
    if not b:
        return None
    wb = load_workbook(io.BytesIO(b), read_only=True, data_only=True)
    if 'Contador' not in wb.sheetnames:
        return None
    for et, v, *_ in wb['Contador'].iter_rows(max_row=10, max_col=2, values_only=True):
        if et and 'asignado' in str(et).lower() and re.fullmatch(r'20\d{4}', str(v or '').split('.')[0]):
            return int(v)
    return None


def nombre_foto(fotos: dict, slot: str) -> str:
    if slot in ('1', '2', '3'):
        return f'imagen_dpl{slot}.jpg'
    if slot == 'portada':
        return 'foto_portada.jpg'
    if slot == 'muestras':
        return 'imagen_muestras.jpg'
    trabajo = sorted((k for k in fotos if k.startswith('t')), key=lambda k: int(k[1:] or 0))
    return f'foto_trabajo{trabajo.index(slot) + 1}.jpg' if slot in trabajo else f'foto_trabajo_{slot}.jpg'
