"""Licitaciones · complemento de Home Assistant.

Cada día a la hora configurada lee los datos abiertos de la Plataforma de Contratación del Sector
Público, se queda con las licitaciones de control de calidad en obras de la zona y las apunta en un
Excel de OneDrive. Tiene su propia conexión a OneDrive, independiente de Golpeos DPSH.
"""
import asyncio
import base64
import hmac
import json
import logging
import os
import sqlite3
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import excel
import feed
import filtro
from onedrive import NoConectado, OneDrive

DATA = Path(os.environ.get('LICI_DATA', '/data'))
WEB = Path(os.environ.get('LICI_WEB', Path(__file__).parent.parent / 'web'))
DATA.mkdir(parents=True, exist_ok=True)
log = logging.getLogger('licitaciones')
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')

DEF = {
    'hora_revision': '20:00', 'archivo_excel': 'Licitaciones/Licitaciones_control_calidad.xlsx',
    'onedrive_client_id': '', 'nuts': ['ES42'], 'codigos_postales': ['02', '13', '16', '19', '45'],
    'cpv': ['719', '716000', '7163', '7135610', '713515', '71332'], 'palabras_clave': ['control de calidad'],
    'estados': ['PUB', 'PRE'], 'dias_primera_vez': 3, 'notificar_home_assistant': True,
    'anthropic_api_key': '', 'claude_modelo': 'claude-haiku-5-5', 'feeds': list(feed.FEEDS.values()),
    'max_paginas': 200,
}


def opciones():
    o = dict(DEF)
    f = DATA / 'options.json'
    if f.exists():
        try:
            o.update({k: v for k, v in json.loads(f.read_text()).items() if v is not None})
        except Exception as ex:  # noqa: BLE001
            log.warning('options.json ilegible: %s', ex)
    return o


OPT = opciones()
ZONA = ZoneInfo(os.environ.get('TZ') or 'Europe/Madrid')
EN_HA = bool(os.environ.get('SUPERVISOR_TOKEN'))
# Fuera de Home Assistant (Docker): avisos por la API REST de HA con un token de larga duración,
# y la web protegida con usuario y contraseña porque ya no hay panel de HA delante.
HA_URL = os.environ.get('HA_URL', '').rstrip('/')
HA_TOKEN = os.environ.get('HA_TOKEN', '')
WEB_USUARIO = os.environ.get('LICI_USUARIO', 'admin')
WEB_PASSWORD = os.environ.get('LICI_PASSWORD', '')

con = sqlite3.connect(DATA / 'licitaciones.db', isolation_level=None, check_same_thread=False, timeout=30)
con.row_factory = sqlite3.Row
con.executescript('''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS obras(id TEXT PRIMARY KEY, doc TEXT, en_excel INTEGER DEFAULT 0, cambiada INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS lic(id TEXT PRIMARY KEY, doc TEXT, clase TEXT, en_excel INTEGER DEFAULT 0, cambiada INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS revisiones(id INTEGER PRIMARY KEY, inicio TEXT, fin TEXT, resumen TEXT);
''')


def kv_get(k):
    r = con.execute('SELECT v FROM kv WHERE k=?', (k,)).fetchone()
    return r['v'] if r else ''


def kv_set(k, v):
    con.execute('INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, v))


od = OneDrive(OPT['onedrive_client_id'], kv_get, kv_set)
LOCK = asyncio.Lock()
ESTADO = {'trabajando': False, 'paso': ''}


def ahora():
    return datetime.now(ZONA)


# ---------------------------------------------------------------- lectura de los feeds
class NoEsFeed(Exception):
    pass


async def bajar(h: httpx.AsyncClient, url: str) -> str:
    fd, ruta = tempfile.mkstemp(suffix='.atom', dir=DATA)
    try:
        with os.fdopen(fd, 'wb') as f:
            async with h.stream('GET', url) as r:
                r.raise_for_status()
                primero = True
                async for trozo in r.aiter_bytes(1 << 16):
                    if primero:
                        cab = trozo[:600].lstrip().lower()
                        if not (cab.startswith(b'<?xml') or b'<feed' in cab):
                            raise NoEsFeed(f'La Plataforma no ha entregado los datos (ha devuelto una página de error '
                                           f'en vez del feed) en {url.split("/")[2]}')
                        primero = False
                    f.write(trozo)
    except Exception:
        os.unlink(ruta)
        raise
    return ruta


async def leer_feed(h, url, desde: datetime, maxp: int):
    """Entradas actualizadas después de `desde`, siguiendo los enlaces 'next'."""
    todas, paginas = [], 0
    while url and paginas < maxp:
        ESTADO['paso'] = f'Leyendo {url.rsplit("/", 1)[-1]}'
        ruta = await bajar(h, url)
        try:
            entradas, url = await asyncio.to_thread(feed.leer, ruta)
        finally:
            os.unlink(ruta)
        paginas += 1
        mas_vieja = None
        for e in entradas:
            f = feed.fecha(e.get('actualizada'))
            if f and f > desde:
                todas.append(e)
            if f and (mas_vieja is None or f < mas_vieja):
                mas_vieja = f
        if mas_vieja is None or mas_vieja <= desde:
            break
    return todas, paginas


async def preguntar_claude(h, dudosas: list[dict]) -> set:
    """Si hay clave de la API, Claude decide cuáles de las dudosas son de control de calidad en obras."""
    if not dudosas or not OPT['anthropic_api_key']:
        return set()
    lista = '\n'.join(f'{i}. {d.get("objeto") or d.get("titulo")} | {d.get("organismo", "")} | CPV {", ".join(d.get("cpv", []))}'
                      for i, d in enumerate(dudosas))
    prompt = ('Trabajo en un laboratorio de control de calidad de la construcción y geotecnia. De estas licitaciones, '
              'dime cuáles son servicios que podría ofertar: control de calidad de obras, ensayos de materiales, '
              'laboratorio, geotecnia, pruebas de carga o asistencia técnica que incluya control de calidad. '
              'No cuentan las obras en sí, ni el control de calidad de cosas que no sean obras.\n\n'
              f'{lista}\n\nResponde solo con JSON: {{"si": [números]}}')
    try:
        r = await h.post('https://api.anthropic.com/v1/messages', timeout=120, headers={
            'x-api-key': OPT['anthropic_api_key'], 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
            json={'model': OPT['claude_modelo'], 'max_tokens': 500, 'messages': [{'role': 'user', 'content': prompt}]})
        r.raise_for_status()
        txt = ''.join(b.get('text', '') for b in r.json().get('content', []))
        nums = json.loads(txt[txt.find('{'):txt.rfind('}') + 1]).get('si', [])
        return {dudosas[int(n)]['id'] for n in nums if 0 <= int(n) < len(dudosas)}
    except Exception as ex:  # noqa: BLE001
        log.warning('Claude no ha podido revisar las dudosas: %s', ex)
        return set()


def documentos(d: dict) -> dict:
    """Enlaces a los pliegos y al resto de documentos (proyecto, anexos…) que trae el anuncio."""
    docs = d.get('documentos') or []
    pcap = next((x['uri'] for x in docs if x['clase'] == 'pcap'), '')
    ppt = next((x['uri'] for x in docs if x['clase'] == 'ppt'), '')
    otros = [x for x in docs if x['clase'] == 'otro']
    return {'doc_pcap': pcap, 'doc_ppt': ppt,
            'doc_otros': '\n'.join(x['nombre'] for x in otros[:6]) + (f'\n(+{len(otros) - 6} más)' if len(otros) > 6 else ''),
            'doc_otros_uri': otros[0]['uri'] if otros else ''}


def fila(d: dict) -> dict:
    d = dict(d)
    d.update(documentos(d))
    est = d.get('estado', '')
    d['estado_txt'] = feed.ESTADOS.get(est, est)
    if est == 'PUB' and d.get('fin_plazo') and d['fin_plazo'][:16] <= ahora().strftime('%Y-%m-%d %H:%M'):
        d['estado_txt'] = 'Plazo vencido'
    d['cpv_txt'] = ', '.join(d.get('cpv', []))
    ok = d.get('lotes_ok') or []
    d['lote_txt'] = '\n'.join(f'Lote {x["id"]}: {x["nombre"]}' for x in ok)
    if ok:                       # el importe que cuenta es el de los lotes que interesan
        for k in ('importe_sin_iva', 'valor_estimado'):
            vals = [x.get(k) for x in ok if x.get(k) is not None]
            if vals:
                d[k] = sum(vals)
    return d


CALIDAD = ('control de calidad', 'control calidad', 'ensayo', 'laboratorio', 'plan de calidad', 'calidad de los materiales',
           'calidad de materiales', 'pruebas de carga', 'prueba de carga')


def obra(d: dict, viejo: dict | None = None) -> dict | None:
    """Si es una obra adjudicada de la zona, la fila para la hoja «Obras adjudicadas»."""
    if d.get('tipo') != 'Obras' or not d.get('adjudicaciones') or d.get('estado') not in ('ADJ', 'RES'):
        return None
    if not filtro.en_zona(d, OPT['nuts'], OPT['codigos_postales']):
        return None
    adj = d['adjudicaciones']
    varios = len({a['adjudicataria'] for a in adj}) > 1 or any(a['lote'] for a in adj[1:])
    nombres = [((f'Lote {a["lote"]}: ' if varios and a['lote'] else '') + a['adjudicataria']) for a in adj]
    textos = d.get('criterios', []) + [d.get('objeto') or ''] + [x['nombre'] for x in d.get('lotes', [])]
    mencion = next((t for t in textos if any(c in filtro.normal(t) for c in CALIDAD)), '')
    if mencion:
        cc = f'Lo menciona el anuncio: «{mencion[:150]}»'
    else:
        cc = 'No consta en el anuncio (lo normal es que lo contrate la constructora)'
    importes = [a['importe'] for a in adj if a['importe'] is not None]
    return {
        'id': d['id'], 'detectada': (viejo or {}).get('detectada') or ahora().date().isoformat(),
        'fecha_adjudicacion': max((a['fecha'] for a in adj if a['fecha']), default=''),
        'objeto': d.get('objeto') or d.get('titulo'), 'lugar': d.get('lugar'), 'organismo': d.get('organismo'),
        'adjudicataria': '\n'.join(dict.fromkeys(nombres)),
        'cif': ', '.join(dict.fromkeys(a['cif'] for a in adj if a['cif'])),
        'importe_adjudicacion': sum(importes) if importes else None, 'importe_sin_iva': d.get('importe_sin_iva'),
        'control_calidad': cc, 'mencion': bool(mencion),
        'estado_txt': {'ADJ': 'Adjudicada', 'RES': 'Formalizada'}.get(d.get('estado'), d.get('estado')),
        'expediente': d.get('expediente'), 'enlace': d.get('enlace'), 'nuts': d.get('nuts', []),
        'cp_organismo': d.get('cp_organismo'), 'documentos': d.get('documentos', []), **documentos(d),
    }


async def notificar(titulo, texto):
    if not OPT['notificar_home_assistant']:
        return
    if EN_HA:
        url, tk = 'http://supervisor/core', os.environ['SUPERVISOR_TOKEN']
    elif HA_URL and HA_TOKEN:
        url, tk = HA_URL, HA_TOKEN
    else:
        return
    try:
        async with httpx.AsyncClient(timeout=20) as h:
            r = await h.post(url + '/api/services/persistent_notification/create',
                             headers={'Authorization': 'Bearer ' + tk},
                             json={'title': titulo, 'message': texto, 'notification_id': 'licitaciones'})
            r.raise_for_status()
    except Exception as ex:  # noqa: BLE001
        log.warning('No se ha podido avisar a Home Assistant: %s', ex)


def reclasificar():
    """Vuelve a filtrar todo lo guardado con el filtro y la configuración actuales.
    Devuelve los ID que estaban en el Excel y ya no encajan (hay que quitarlos)."""
    quitar = set()
    for r in con.execute("SELECT id, doc, clase, en_excel FROM lic WHERE clase IN ('si','duda')").fetchall():
        d = json.loads(r['doc'])
        if d.get('motivo') == 'Revisada por Claude':
            continue
        clase, motivo = filtro.clasificar(d, OPT['cpv'], OPT['palabras_clave'])
        if not filtro.en_zona(d, OPT['nuts'], OPT['codigos_postales']):
            clase = 'no'
        if clase == r['clase'] and motivo == d.get('motivo'):
            continue
        d['motivo'] = motivo
        if r['clase'] == 'si' and clase != 'si' and r['en_excel']:
            quitar.add(r['id'])
        con.execute('UPDATE lic SET clase=?, doc=?, en_excel=?, cambiada=1 WHERE id=?',
                    (clase, json.dumps(d, ensure_ascii=False), 0 if clase == 'si' and r['clase'] != 'si' else r['en_excel'], r['id']))
    return quitar


async def guardar_excel():
    """Pasa a OneDrive lo pendiente. Devuelve (añadidas, actualizadas)."""
    quitar = reclasificar() | set(json.loads(kv_get('quitar') or '[]'))
    kv_set('quitar', json.dumps(sorted(quitar)))       # por si falla la subida, se quitan la próxima vez
    # obras que ya no son de la zona (si se cambian las zonas)
    quitar_obras = {r['id'] for r in con.execute('SELECT id, doc FROM obras').fetchall()
                    if not filtro.en_zona(json.loads(r['doc']), OPT['nuts'], OPT['codigos_postales'])}
    for i in quitar_obras:
        con.execute('DELETE FROM obras WHERE id=?', (i,))
    filas = [json.loads(r['doc']) for r in con.execute("SELECT doc FROM lic WHERE clase='si' AND cambiada=1")]
    obras = [json.loads(r['doc']) for r in con.execute('SELECT doc FROM obras WHERE cambiada=1')]
    if not filas and not quitar and not obras and not quitar_obras:
        return 0, 0
    filas = [fila(d) for d in filas]
    obras.sort(key=lambda o: (o.get('fecha_adjudicacion') or '', o['id']))
    ESTADO['paso'] = 'Guardando el Excel en OneDrive'
    actual = await od.bajar(OPT['archivo_excel'])
    datos, nuevas, act = await asyncio.to_thread(excel.combinar, actual, filas, ahora().strftime('%Y-%m-%d %H:%M'),
                                                 quitar, obras, quitar_obras)
    await od.subir(OPT['archivo_excel'], datos)
    (DATA / 'ultimo.xlsx').write_bytes(datos)
    con.execute("UPDATE lic SET en_excel=1, cambiada=0 WHERE clase='si'")
    con.execute("UPDATE lic SET cambiada=0 WHERE clase<>'si'")
    con.execute('UPDATE obras SET en_excel=1, cambiada=0')
    kv_set('quitar', '[]')
    return nuevas, act


async def revisar(origen='programada', maxp=None):
    async with LOCK:
        ESTADO.update(trabajando=True, paso='Empezando')
        inicio = ahora()
        res = {'origen': origen, 'leidas': 0, 'paginas': 0, 'encontradas': 0, 'dudosas': [], 'anadidas': 0,
               'actualizadas': 0, 'error': ''}
        try:
            ult = kv_get('leido_hasta')
            desde = datetime.fromisoformat(ult) if ult else inicio - timedelta(days=int(OPT['dias_primera_vez']))
            nuevo_hasta = desde
            async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=30), follow_redirects=True,
                                         headers={'User-Agent': 'Licitaciones-HA/1.0'}) as h:
                entradas = []
                for url in OPT['feeds']:
                    e, p = await leer_feed(h, url, desde, maxp or int(OPT['max_paginas']))
                    entradas += e
                    res['paginas'] += p
                res['leidas'] = len(entradas)
                ESTADO['paso'] = 'Filtrando'
                entradas.sort(key=lambda d: d.get('actualizada', ''))     # la última versión gana
                ultimas = {d['id']: d for d in entradas if d.get('id') and not d.get('error')}
                dudosas = []
                for d in ultimas.values():
                    f = feed.fecha(d.get('actualizada'))
                    if f and f > nuevo_hasta:
                        nuevo_hasta = f
                    vieja = con.execute('SELECT doc FROM obras WHERE id=?', (d['id'],)).fetchone()
                    o = obra(d, json.loads(vieja['doc']) if vieja else None)
                    if o:
                        if not vieja:
                            res['obras'] = res.get('obras', 0) + 1
                        con.execute('INSERT INTO obras(id, doc, en_excel, cambiada) VALUES(?,?,0,1) '
                                    'ON CONFLICT(id) DO UPDATE SET doc=excluded.doc, cambiada=1',
                                    (o['id'], json.dumps(o, ensure_ascii=False)))
                    previa = con.execute('SELECT clase, en_excel, doc FROM lic WHERE id=?', (d['id'],)).fetchone()
                    if previa:                     # ya la conocemos: solo se actualiza estado y plazo
                        if previa['clase'] == 'si':
                            d['detectada'] = json.loads(previa['doc']).get('detectada')
                            d['motivo'] = json.loads(previa['doc']).get('motivo')
                            con.execute('UPDATE lic SET doc=?, cambiada=1 WHERE id=?', (json.dumps(d, ensure_ascii=False), d['id']))
                        continue
                    if not filtro.en_zona(d, OPT['nuts'], OPT['codigos_postales']):
                        continue
                    if d.get('estado') not in OPT['estados']:
                        continue
                    clase, motivo = filtro.clasificar(d, OPT['cpv'], OPT['palabras_clave'])
                    if clase == 'no':
                        continue
                    d['motivo'], d['detectada'] = motivo, inicio.date().isoformat()
                    if clase == 'duda':
                        dudosas.append(d)
                    con.execute('INSERT OR REPLACE INTO lic(id, doc, clase, en_excel, cambiada) VALUES(?,?,?,0,1)',
                                (d['id'], json.dumps(d, ensure_ascii=False), clase))
                if dudosas:
                    ESTADO['paso'] = 'Consultando las dudosas a Claude'
                    for i in await preguntar_claude(h, dudosas):
                        d = next(x for x in dudosas if x['id'] == i)
                        d['motivo'] = 'Revisada por Claude'
                        con.execute("UPDATE lic SET clase='si', doc=? WHERE id=?", (json.dumps(d, ensure_ascii=False), i))
                res['dudosas'] = [{'objeto': d.get('objeto') or d.get('titulo'), 'organismo': d.get('organismo'),
                                   'enlace': d.get('enlace'), 'motivo': d.get('motivo')}
                                  for d in dudosas if con.execute("SELECT clase FROM lic WHERE id=?", (d['id'],)).fetchone()['clase'] == 'duda']
            res['encontradas'] = con.execute("SELECT COUNT(*) n FROM lic WHERE clase='si' AND en_excel=0").fetchone()['n']
            kv_set('leido_hasta', nuevo_hasta.isoformat())
            res['anadidas'], res['actualizadas'] = await guardar_excel()
        except NoConectado as ex:
            res['error'] = f'{ex} Las licitaciones encontradas se guardarán en el Excel cuando lo conectes.'
        except Exception as ex:  # noqa: BLE001
            log.exception('Fallo en la revisión')
            res['error'], res['reintentar'] = f'{type(ex).__name__}: {ex}', True
        finally:
            ESTADO.update(trabajando=False, paso='')
        con.execute('INSERT INTO revisiones(inicio, fin, resumen) VALUES(?,?,?)',
                    (inicio.isoformat(timespec='seconds'), ahora().isoformat(timespec='seconds'), json.dumps(res, ensure_ascii=False)))
        con.execute('DELETE FROM revisiones WHERE id NOT IN (SELECT id FROM revisiones ORDER BY id DESC LIMIT 60)')
        log.info('Revisión %s: %s', origen, {k: v for k, v in res.items() if k != 'dudosas'})
        nuevas_lic = res['anadidas'] - res.get('obras', 0) if not res['error'] else 0
        if nuevas_lic > 0 or (res.get('obras') and not res['error']):
            partes = []
            if nuevas_lic > 0:
                partes.append(f'{nuevas_lic} licitación(es) nueva(s) de control de calidad en obras')
            if res.get('obras'):
                partes.append(f'{res["obras"]} obra(s) adjudicada(s) nueva(s)')
            await notificar('Licitaciones', ' y '.join(partes) + f'. Están en OneDrive: {OPT["archivo_excel"]}')
        elif res['error'] and origen == 'programada':
            await notificar('Licitaciones: la revisión ha fallado', res['error'])
        return res


async def reloj():
    """Lanza la revisión cada día a la hora configurada (y la recupera si la Raspberry estaba apagada)."""
    hh, mm = (int(x) for x in OPT['hora_revision'].split(':'))
    while True:
        try:
            t = ahora()
            hoy = t.date().isoformat()
            if t.hour * 60 + t.minute >= hh * 60 + mm and kv_get('ultimo_dia') != hoy \
                    and time.time() >= float(kv_get('reintento') or 0):
                res = await revisar()
                if res.get('reintentar'):
                    kv_set('reintento', str(time.time() + 1800))    # problema de red: otra vez en media hora
                else:
                    kv_set('ultimo_dia', hoy)
        except Exception:  # noqa: BLE001
            log.exception('Fallo en el reloj')
        await asyncio.sleep(30)


@asynccontextmanager
async def vida(_app):
    tarea = asyncio.create_task(reloj())
    yield
    tarea.cancel()


app = FastAPI(title='Licitaciones', lifespan=vida)


@app.middleware('http')
async def solo_ingress(req: Request, siguiente):
    """Dentro de Home Assistant solo se entra por el panel lateral (ingress), que ya pide tu usuario."""
    if EN_HA and req.client and req.client.host not in ('172.30.32.2', '127.0.0.1'):
        return Response('Solo desde el panel de Home Assistant', status_code=403)
    if not EN_HA and WEB_PASSWORD:
        try:
            u, _, pw = base64.b64decode(req.headers.get('authorization', '').removeprefix('Basic ')).decode().partition(':')
        except Exception:  # noqa: BLE001
            u = pw = ''
        if not (hmac.compare_digest(u, WEB_USUARIO) and hmac.compare_digest(pw, WEB_PASSWORD)):
            return Response('Usuario o contraseña incorrectos', status_code=401,
                            headers={'WWW-Authenticate': 'Basic realm="Licitaciones", charset="UTF-8"'})
    return await siguiente(req)


@app.get('/api/estado')
async def estado():
    est = 'conectado' if od.conectado() else 'no conectado'
    if kv_get('od_device'):
        r = await od.comprobar()
        est = 'conectado' if r == 'ok' else ('esperando el código' if r == 'esperando' else f'error: {r}')
    revs = [dict(inicio=r['inicio'], fin=r['fin'], **json.loads(r['resumen']))
            for r in con.execute('SELECT * FROM revisiones ORDER BY id DESC LIMIT 10')]
    recientes = [json.loads(r['doc']) for r in con.execute(
        "SELECT doc FROM lic WHERE clase='si' ORDER BY json_extract(doc,'$.detectada') DESC, rowid DESC LIMIT 30")]
    return {'onedrive': est, 'cuenta': kv_get('od_cuenta'), 'hora': OPT['hora_revision'], 'excel': OPT['archivo_excel'],
            'trabajando': ESTADO['trabajando'], 'paso': ESTADO['paso'], 'leido_hasta': kv_get('leido_hasta'),
            'claude': bool(OPT['anthropic_api_key']), 'revisiones': revs,
            'recientes': [fila(d) for d in recientes],
            'obras': [json.loads(r['doc']) for r in con.execute(
                "SELECT doc FROM obras ORDER BY json_extract(doc,'$.fecha_adjudicacion') DESC LIMIT 30")],
            'n_obras': con.execute('SELECT COUNT(*) n FROM obras').fetchone()['n'],
            'pendientes': con.execute("SELECT COUNT(*) n FROM lic WHERE clase='si' AND en_excel=0").fetchone()['n'],
            'hay_copia': (DATA / 'ultimo.xlsx').exists()}


@app.post('/api/revisar')
async def revisar_ya():
    if LOCK.locked():
        raise HTTPException(409, 'Ya hay una revisión en marcha')
    asyncio.create_task(revisar('a mano'))
    return {'ok': True}


@app.post('/api/releer')
async def releer(dias: int = 45):
    """Vuelve a repasar lo publicado en los últimos `dias` (p. ej. al empezar o tras cambiar zonas o palabras).
    Solo pasan al Excel las que sigan abiertas."""
    if LOCK.locked():
        raise HTTPException(409, 'Ya hay una revisión en marcha')
    dias = max(1, min(int(dias), 90))
    kv_set('leido_hasta', (ahora() - timedelta(days=dias)).isoformat())
    asyncio.create_task(revisar(f'repaso de {dias} días', maxp=2000))
    return {'ok': True}


@app.get('/api/excel')
def descargar():
    f = DATA / 'ultimo.xlsx'
    if not f.exists():
        raise HTTPException(404, 'Todavía no se ha generado el Excel')
    return FileResponse(f, filename=Path(OPT['archivo_excel']).name)


@app.post('/api/onedrive/conectar')
async def od_conectar():
    try:
        return await od.iniciar()
    except NoConectado as ex:
        raise HTTPException(400, str(ex))
    except httpx.HTTPError as ex:
        raise HTTPException(502, f'Microsoft no responde: {ex}')


@app.post('/api/onedrive/desconectar')
def od_desconectar():
    od.desconectar()
    return {'ok': True}


@app.exception_handler(NoConectado)
async def _nc(_req, ex):
    return JSONResponse({'detail': str(ex)}, status_code=400)


if WEB.exists():
    app.mount('/', StaticFiles(directory=WEB, html=True), name='web')
