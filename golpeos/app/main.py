"""Golpeos DPSH · servidor (complemento de Home Assistant o cualquier máquina con Python).

Guarda expedientes y usuarios en SQLite, recibe fotos y las sube a OneDrive (y luego las borra),
y deja en la carpeta de cada expediente golpeos_dpsh.csv y Datos_informe.xlsx.
"""
import asyncio
import datetime
import hashlib
import io
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import tarfile
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

import datos
import hoja
import informe
import situacion
from onedrive import NoConectado, OneDrive

DATA = Path(os.environ.get('GOLPEOS_DATA', '/data'))
WEB = Path(os.environ.get('GOLPEOS_WEB', Path(__file__).parent.parent / 'web'))
DATA.mkdir(parents=True, exist_ok=True)
(DATA / 'cola').mkdir(exist_ok=True)
(DATA / 'miniaturas').mkdir(exist_ok=True)
log = logging.getLogger('golpeos')
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')

DEF = {
    'admin_usuario': 'admin', 'admin_password': '', 'onedrive_client_id': '',
    'carpeta_geotecnicos': 'Geotecnicos', 'carpeta_plantillas': 'Geotecnicos/Plantillas/Informe geotécnico',
    'copiar_plantillas': ['DPSH/Penetrometro_DPSH.xlsm', 'INFORME/Datos_informe.xlsx', 'INFORME/Plantilla_Informe.docx',
                          'INFORME/generar_informe.py', 'Laboratorio/Laboratorio.xlsm > LABORATORIO/Laboratorio.xlsm'],
    'texto_declaracion': '', 'ultimo_expediente': 202632,
    'anthropic_api_key': '', 'claude_modelo': 'claude-sonnet-5-5', 'meses_miniaturas': 0,
}


def opciones():
    o = dict(DEF)
    f = DATA / 'options.json'
    if f.exists():
        try:
            o.update({k: v for k, v in json.loads(f.read_text()).items() if v not in (None,)})
        except Exception as ex:  # noqa: BLE001
            log.warning('options.json ilegible: %s', ex)
    return o


OPT = opciones()

# ---------------------------------------------------------------- base de datos
_hilo = threading.local()


class _Con:
    """Una conexión a SQLite por hilo: FastAPI atiende peticiones a la vez y una sola conexión compartida
    devolvía resultados cruzados (sesiones «caducadas» de repente, errores 500)."""

    def _c(self):
        c = getattr(_hilo, 'c', None)
        if c is None:
            c = sqlite3.connect(DATA / 'golpeos.db', isolation_level=None, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute('PRAGMA busy_timeout=30000')
            _hilo.c = c
        return c

    def execute(self, *a):
        return self._c().execute(*a)

    def executescript(self, s):
        return self._c().executescript(s)


con = _Con()
con.executescript('''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS usuarios(id INTEGER PRIMARY KEY, usuario TEXT UNIQUE, nombre TEXT, rol TEXT, sal TEXT, hash TEXT, activo INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS sesiones(token TEXT PRIMARY KEY, uid INTEGER, creada REAL);
CREATE TABLE IF NOT EXISTS expedientes(id TEXT PRIMARY KEY, doc TEXT, updated REAL, borrado INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS fotos(exp TEXT, slot TEXT, t REAL, estado TEXT, nombre TEXT, error TEXT, PRIMARY KEY(exp, slot));
CREATE TABLE IF NOT EXISTS marcos(clave TEXT PRIMARY KEY, doc TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS extra(exp TEXT PRIMARY KEY, num INTEGER, pend INTEGER DEFAULT 0, informe TEXT);
CREATE TABLE IF NOT EXISTS cola(id INTEGER PRIMARY KEY, tipo TEXT, exp TEXT, dato TEXT, proximo REAL, intentos INTEGER DEFAULT 0, error TEXT);
''')
LOCK = asyncio.Lock()


def kv_get(k):
    r = con.execute('SELECT v FROM kv WHERE k=?', (k,)).fetchone()
    return r['v'] if r else ''


def kv_set(k, v):
    con.execute('INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, v))


od = OneDrive(OPT['onedrive_client_id'], kv_get, kv_set)


def hashpw(pw, sal=None):
    sal = sal or secrets.token_hex(16)
    return sal, hashlib.pbkdf2_hmac('sha256', pw.encode(), sal.encode(), 200_000).hex()


def crear_admin():
    u, pw = OPT['admin_usuario'].strip() or 'admin', OPT['admin_password']
    r = con.execute('SELECT id FROM usuarios WHERE usuario=?', (u,)).fetchone()
    if r or not pw:
        if not pw and not con.execute("SELECT 1 FROM usuarios WHERE rol='admin'").fetchone():
            log.warning('No hay administrador: pon admin_password en la configuración del complemento.')
        return
    sal, h = hashpw(pw)
    con.execute('INSERT INTO usuarios(usuario,nombre,rol,sal,hash) VALUES(?,?,?,?,?)', (u, 'Administrador', 'admin', sal, h))
    log.info('Administrador «%s» creado.', u)


crear_admin()

# ---------------------------------------------------------------- cola de trabajos para OneDrive
def encolar(tipo, exp, dato=None, espera=0.0):
    """Encola un trabajo; los de tipo csv/datos se agrupan (solo uno pendiente por expediente)."""
    if tipo in ('csv', 'datos', 'renombrar', 'carpeta', 'informe', 'hoja', 'numero', 'situacion'):
        r = con.execute('SELECT id FROM cola WHERE tipo=? AND exp=?', (tipo, exp)).fetchone()
        if r:
            con.execute('UPDATE cola SET proximo=?, intentos=0, error=NULL WHERE id=?', (time.time() + espera, r['id']))
            return
    con.execute('INSERT INTO cola(tipo,exp,dato,proximo) VALUES(?,?,?,?)',
                (tipo, exp, json.dumps(dato) if dato is not None else None, time.time() + espera))


def leer_exp(eid):
    r = con.execute('SELECT doc FROM expedientes WHERE id=? AND borrado=0', (eid,)).fetchone()
    return json.loads(r['doc']) if r else None


def extra(eid):
    r = con.execute('SELECT * FROM extra WHERE exp=?', (eid,)).fetchone()
    return {'num': r['num'], 'pend': r['pend'], 'informe': json.loads(r['informe']) if r['informe'] else None} if r else {}


def poner_informe(eid, estado):
    con.execute('INSERT INTO extra(exp, informe) VALUES(?,?) ON CONFLICT(exp) DO UPDATE SET informe=excluded.informe',
                (eid, json.dumps(estado, ensure_ascii=False)))


# lo que ya no se copia a cada expediente: el generador y la plantilla de Word se usan desde Plantillas
NO_COPIAR = {'informe/generar_informe.py', 'informe/plantilla_informe.docx'}


def ruta_contador():                                    # la app ya no lo lee: solo lo deja al día para la macro del Excel
    return f"{OPT['carpeta_plantillas'].strip('/')}/DPSH/contador_expedientes.txt"


def siguiente_numero():
    """El siguiente al último expediente que hay en la app (los borrados no cuentan); cada año empieza en 01."""
    anio = datetime.datetime.now(ZoneInfo('Europe/Madrid')).year
    ultimo = con.execute('SELECT MAX(x.num) m FROM extra x JOIN expedientes e ON e.id=x.exp WHERE e.borrado=0 AND x.num/100=?',
                         (anio,)).fetchone()['m'] or 0
    previo = int(OPT.get('ultimo_expediente') or 0)      # último que se dio antes de llevar la cuenta en la app
    if previo // 100 == anio:
        ultimo = max(ultimo, previo)
    return ultimo + 1 if ultimo else anio * 100 + 1


def dar_numero(eid, n=None):
    n = n or siguiente_numero()
    con.execute('INSERT INTO extra(exp, num, pend) VALUES(?,?,0) ON CONFLICT(exp) DO UPDATE SET num=excluded.num, pend=0', (eid, n))
    log.info('Expediente %s: nº %s', eid, n)
    encolar('numero', eid)
    return n


def poner_situacion(eid, **x):
    kv_set(f'sit_{eid}', json.dumps({**x, 't': time.time()}, ensure_ascii=False))


def ver_situacion(eid):
    v = kv_get(f'sit_{eid}')
    return json.loads(v) if v else None


async def hacer_situacion(eid, e):
    """Imágenes de situación del informe. Las que hayas puesto tú a mano no se cambian, salvo que pulses el botón."""
    ref, antes = (e.get('cli') or {}).get('ref_catastral') or '', ver_situacion(eid) or {}
    destino = await carpeta_hoja(e)
    if not destino:
        poner_situacion(eid, estado='error', error='No se encuentra la carpeta del expediente en OneDrive (¿la has movido o renombrado?).')
        return
    if not antes.get('forzar') and not antes.get('nuestras'):
        hay = [h['name'] for h in await od.hijos(f'{destino}/INFORME/Imagenes') if h['name'].lower().startswith('imagen_ubicacion_')]
        if hay:
            poner_situacion(eid, estado='manual')
            return
    try:
        fotos = await situacion.hacer(ref)
    except situacion.NoSePuede as ex:
        poner_situacion(eid, estado='error', error=str(ex), nuestras=antes.get('nuestras'))
        return
    mini = DATA / 'miniaturas' / eid
    mini.mkdir(exist_ok=True)
    for i, b in enumerate(fotos, 1):
        await od.subir(f'{destino}/INFORME/Imagenes/imagen_ubicacion_{i}.jpg', b)
        im = Image.open(io.BytesIO(b))
        im.thumbnail((900, 900))
        im.save(mini / f'situacion{i}.jpg', 'JPEG', quality=80)
    poner_situacion(eid, estado='hecho', ref=ref, nuestras=True)


async def carpeta_hoja(e):
    """La hoja va a la carpeta del expediente aunque ya esté archivada en la carpeta del año."""
    anio = (e.get('fecha') or '')[:4]
    arch = f"{OPT['carpeta_geotecnicos'].strip('/')}/{anio}/{e['nombre'].strip()}"
    if anio and await od.item(arch):
        return arch
    return carpeta_exp(e) if await od.item(carpeta_exp(e)) else None      # movida o renombrada: no se vuelve a crear


ZONA = ZoneInfo('Europe/Madrid')


def carpeta_exp(e):
    return f"{OPT['carpeta_geotecnicos'].strip('/')}/{e['nombre'].strip()}"


def fotos_exp(eid):
    return {r['slot']: dict(r) for r in con.execute('SELECT * FROM fotos WHERE exp=?', (eid,))}


def hacer_hoja(e):
    return hoja.pdf({**e, 'num': extra(e['id']).get('num')}, WEB / 'img' / 'logo.png', str(OPT.get('texto_declaracion') or ''))


async def hacer(t):
    tipo, eid = t['tipo'], t['exp']
    dato = json.loads(t['dato']) if t['dato'] else None
    e = leer_exp(eid)
    if tipo == 'borrar_foto':
        await od.borrar(dato['ruta'])
        return
    if not e:
        return
    base = carpeta_exp(e)
    if tipo == 'carpeta':
        for sub in ('DPSH', 'INFORME/Imagenes', 'LABORATORIO'):
            await od.carpeta(f'{base}/{sub}')
        for linea in OPT['copiar_plantillas']:
            o, _, d = (s.strip() for s in linea.partition('>'))
            if o.lower() in NO_COPIAR:
                continue
            res = await od.copiar(f"{OPT['carpeta_plantillas'].strip('/')}/{o}", f'{base}/{d or o}')
            log.info('Plantilla %s → %s: %s', o, base, res)
    elif tipo == 'foto':
        slot = dato['slot']
        f = DATA / 'cola' / f'{eid}__{slot}.jpg'
        if not f.exists():
            return
        nombre = datos.nombre_foto(fotos_exp(eid), slot)
        await od.subir(f'{base}/INFORME/Imagenes/{nombre}', f.read_bytes())
        f.unlink(missing_ok=True)                       # en la Raspberry solo queda la miniatura
        con.execute("UPDATE fotos SET estado='subida', nombre=?, error=NULL WHERE exp=? AND slot=?", (nombre, eid, slot))
    elif tipo == 'renombrar':
        # fotos de trabajo renumeradas tras quitar una: primero a nombres temporales, luego a los buenos
        fs = fotos_exp(eid)
        cambios = [(s, r['nombre'], datos.nombre_foto(fs, s)) for s, r in fs.items()
                   if r['estado'] == 'subida' and r['nombre'] and r['nombre'] != datos.nombre_foto(fs, s)]
        for s, ant, _ in cambios:
            await od.renombrar(f'{base}/INFORME/Imagenes/{ant}', f'tmp_{s}_{ant}')
        for s, ant, nuevo in cambios:
            await od.renombrar(f'{base}/INFORME/Imagenes/tmp_{s}_{ant}', nuevo)
            con.execute('UPDATE fotos SET nombre=? WHERE exp=? AND slot=?', (nuevo, eid, s))
    elif tipo == 'csv':
        await od.subir(f'{base}/DPSH/golpeos_dpsh.csv', datos.csv_texto(e))
    elif tipo == 'hoja':
        b = hacer_hoja(e)
        destino = await carpeta_hoja(e)
        if b and destino:
            await od.subir(f'{destino}/DPSH/Hoja_DPSH.pdf', b)
    elif tipo == 'situacion':
        await hacer_situacion(eid, e)
    elif tipo == 'numero':
        await od.subir(ruta_contador(), f'{siguiente_numero() - 1}\r\n'.encode())
    elif tipo == 'datos':
        ruta = f'{base}/INFORME/Datos_informe.xlsx'
        await od.subir(ruta, datos.datos_informe(await od.bajar(ruta), {**e, 'num': extra(eid).get('num')}))
    elif tipo == 'informe':
        inicio = time.time()
        poner_informe(eid, {'estado': 'generando', 't': inicio})
        try:
            r = await informe.generar(od, base, OPT['carpeta_plantillas'].strip('/'), extra(eid).get('num'))
        except NoConectado:
            poner_informe(eid, {'estado': 'en cola', 't': inicio})
            raise
        except Exception as ex:  # noqa: BLE001  (no se reintenta solo: se avisa y se vuelve a pulsar)
            log.exception('Informe de %s', eid)
            r = {'ok': False, 'errores': [f'{type(ex).__name__}: {ex}'[:300]], 'avisos': []}
        poner_informe(eid, {'estado': 'hecho' if r['ok'] else 'error', 't': time.time(), 'seg': round(time.time() - inicio),
                            'errores': r['errores'], 'avisos': r['avisos']})


TRASLADO = {'hecho': False}   # tras exportar para el traslado: no se escribe nada más ni se sube nada


async def trabajador():
    while True:
        try:
            if od.conectado() and not TRASLADO['hecho']:
                t = con.execute('SELECT * FROM cola WHERE proximo<=? ORDER BY id LIMIT 1', (time.time(),)).fetchone()
                if t:
                    try:
                        async with LOCK:
                            await hacer(t)
                        con.execute('DELETE FROM cola WHERE id=?', (t['id'],))
                        continue
                    except NoConectado as ex:
                        con.execute('UPDATE cola SET error=? WHERE id=?', (str(ex), t['id']))
                    except Exception as ex:  # noqa: BLE001
                        n = t['intentos'] + 1
                        espera = min(1800, 15 * 2 ** n)
                        msg = f'{type(ex).__name__}: {ex}'[:300]
                        log.warning('Trabajo %s %s falló (%s); reintento en %ss', t['tipo'], t['exp'], msg, espera)
                        con.execute('UPDATE cola SET intentos=?, proximo=?, error=? WHERE id=?', (n, time.time() + espera, msg, t['id']))
                        if t['tipo'] == 'foto':
                            d = json.loads(t['dato'])
                            con.execute('UPDATE fotos SET error=? WHERE exp=? AND slot=?', (msg, t['exp'], d['slot']))
            limpiar_miniaturas()
        except Exception:  # noqa: BLE001
            log.exception('Error en la cola')
        await asyncio.sleep(5)


_ultima_limpieza = 0.0


def limpiar_miniaturas():
    global _ultima_limpieza
    meses = float(OPT.get('meses_miniaturas') or 0)
    if not meses or time.time() - _ultima_limpieza < 86400:
        return
    _ultima_limpieza = time.time()
    limite = time.time() - meses * 30 * 86400
    for r in con.execute('SELECT id FROM expedientes WHERE updated<?', (limite * 1000,)):
        shutil.rmtree(DATA / 'miniaturas' / r['id'], ignore_errors=True)


# ---------------------------------------------------------------- aplicación
@asynccontextmanager
async def vida(_app):
    tarea = asyncio.create_task(trabajador())
    yield
    tarea.cancel()


app = FastAPI(title='Golpeos DPSH', lifespan=vida)
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])


@app.middleware('http')
async def tras_traslado(req: Request, siguiente):
    """Después de exportar los datos para el traslado este servidor ya no acepta cambios."""
    if TRASLADO['hecho'] and req.method not in ('GET', 'HEAD', 'OPTIONS'):
        return JSONResponse({'detail': 'Servidor trasladado: cambia la dirección del servidor'}, status_code=503)
    return await siguiente(req)


@app.get('/api/traslado')
def traslado(x_traslado: str = Header('')):
    """Exporta toda la carpeta de datos (base de datos coherente, cola de fotos, miniaturas y opciones) para pasar
    el servidor a otra máquina. Solo funciona si la opción token_traslado tiene valor y coincide; desde ese momento
    este servidor deja de aceptar cambios y de subir a OneDrive."""
    clave = str(OPT.get('token_traslado') or '')
    if len(clave) < 24 or not secrets.compare_digest(x_traslado, clave):
        raise HTTPException(404, 'Not Found')
    TRASLADO['hecho'] = True
    tmp = Path(tempfile.mkdtemp())
    db = tmp / 'golpeos.db'
    with sqlite3.connect(DATA / 'golpeos.db') as origen, sqlite3.connect(db) as destino:
        origen.backup(destino)
    tar = tmp / 'golpeos-datos.tar'
    with tarfile.open(tar, 'w') as t:
        t.add(db, 'golpeos.db')
        for f in DATA.iterdir():
            if not f.name.startswith('golpeos.db'):
                t.add(f, f.name)
    log.warning('Datos exportados para el traslado: este servidor queda en solo lectura')
    return FileResponse(tar, filename='golpeos-datos.tar', media_type='application/x-tar')


def usuario(authorization: str = Header(''), token: str = Query('')):
    tk = authorization.removeprefix('Bearer ').strip() or token
    r = con.execute('SELECT u.* FROM sesiones s JOIN usuarios u ON u.id=s.uid WHERE s.token=? AND u.activo=1', (tk,)).fetchone()
    if not r:
        raise HTTPException(401, 'Inicia sesión')
    return dict(r)


def admin(u=Depends(usuario)):
    if u['rol'] != 'admin':
        raise HTTPException(403, 'Solo el administrador')
    return u


def puede(u, e):
    return u['rol'] == 'admin' or u['id'] in (e.get('asignados') or [])


CAMPOS_TRABAJADOR = ('fecha', 'rechazo', 'nf', 'dpsh', 'obs', 'lab')


def para(u, e):
    e = dict(e)
    e['fotos'] = {s: {'t': r['t'], 'estado': r['estado'], 'nombre': r['nombre'] or datos.nombre_foto(fotos_exp(e['id']), s),
                      'error': r['error']} for s, r in fotos_exp(e['id']).items()}
    x = extra(e['id'])
    e['num'] = x.get('num')
    if u['rol'] != 'admin':
        e.pop('cli', None)
    else:
        e['informe'] = x.get('informe')
        e['situacion'] = ver_situacion(e['id'])
    return e


@app.get('/api/salud')
def salud():
    return {'ok': True, 'version': '1.6.0'}


@app.post('/api/login')
async def login(req: Request):
    d = await req.json()
    r = con.execute('SELECT * FROM usuarios WHERE usuario=? AND activo=1', (str(d.get('usuario', '')).strip(),)).fetchone()
    if not r or hashpw(str(d.get('password', '')), r['sal'])[1] != r['hash']:
        await asyncio.sleep(1)
        raise HTTPException(401, 'Usuario o contraseña incorrectos')
    tk = secrets.token_urlsafe(32)
    con.execute('INSERT INTO sesiones VALUES(?,?,?)', (tk, r['id'], time.time()))
    return {'token': tk, 'usuario': {'id': r['id'], 'usuario': r['usuario'], 'nombre': r['nombre'], 'rol': r['rol']}}


@app.post('/api/logout')
def logout(authorization: str = Header('')):
    con.execute('DELETE FROM sesiones WHERE token=?', (authorization.removeprefix('Bearer ').strip(),))
    return {'ok': True}


@app.get('/api/yo')
def yo(u=Depends(usuario)):
    return {'id': u['id'], 'usuario': u['usuario'], 'nombre': u['nombre'], 'rol': u['rol'],
            'claude': bool(OPT['anthropic_api_key']) and u['rol'] == 'admin'}


# ---- expedientes
@app.get('/api/expedientes')
def lista(u=Depends(usuario)):
    filas = con.execute('SELECT doc FROM expedientes WHERE borrado=0').fetchall()
    return [para(u, e) for e in (json.loads(r['doc']) for r in filas) if puede(u, e)]


@app.put('/api/expedientes/{eid}')
async def guardar(eid: str, req: Request, u=Depends(usuario)):
    nuevo = await req.json()
    viejo = leer_exp(eid)
    if con.execute('SELECT 1 FROM expedientes WHERE id=? AND borrado=1', (eid,)).fetchone():
        raise HTTPException(410, 'Expediente borrado')
    if viejo is None:
        nombre = str(nuevo.get('nombre', '')).strip()
        if not nombre or any(c in nombre for c in '\\/:*?"<>|'):
            raise HTTPException(400, 'Nombre de expediente no válido para una carpeta')
        for r in con.execute('SELECT doc FROM expedientes WHERE borrado=0').fetchall():
            if json.loads(r['doc']).get('nombre', '').strip().lower() == nombre.lower():
                raise HTTPException(409, 'Ya existe un expediente con ese nombre: ponle otro')
        if u['rol'] == 'admin':
            doc = {k: v for k, v in nuevo.items() if k not in ('fotos', 'srv', 'sucio', 'num', 'informe', 'situacion')}
        else:                                   # el trabajador crea el expediente y queda asignado a él
            doc = {k: nuevo[k] for k in ('nombre', 'updated', *CAMPOS_TRABAJADOR) if k in nuevo}
            doc['asignados'] = [u['id']]
        doc['id'] = eid
        doc['nombre'] = nombre
        doc['creado_por'] = u['id']
        numero_nuevo = True
        encolar('carpeta', eid)
    else:
        numero_nuevo = False
        if not puede(u, viejo):
            raise HTTPException(403, 'No tienes este expediente')
        if (nuevo.get('updated') or 0) < (viejo.get('updated') or 0):
            return para(u, viejo)                           # el del servidor es más reciente
        doc = dict(viejo)
        claves = CAMPOS_TRABAJADOR if u['rol'] != 'admin' else [k for k in nuevo if k not in ('fotos', 'srv', 'id', 'nombre', 'num', 'informe', 'situacion')]
        for k in claves:
            if k in nuevo:
                doc[k] = nuevo[k]
        doc['updated'] = nuevo.get('updated') or time.time() * 1000
    if any(doc.get(k) != (viejo or {}).get(k) for k in CAMPOS_TRABAJADOR):
        encolar('csv', eid, espera=20)
        encolar('hoja', eid, espera=30)
    if u['rol'] == 'admin' and doc.get('cli') != (viejo or {}).get('cli'):
        encolar('datos', eid, espera=45)
        encolar('hoja', eid, espera=50)
        ref = (doc.get('cli') or {}).get('ref_catastral') or ''
        if ref != (((viejo or {}).get('cli') or {}).get('ref_catastral') or '') and situacion.referencias(ref):
            encolar('situacion', eid, espera=20)          # al poner o cambiar la referencia catastral
    con.execute('INSERT INTO expedientes(id,doc,updated) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET doc=excluded.doc, updated=excluded.updated',
                (eid, json.dumps(doc, ensure_ascii=False), doc.get('updated') or 0))
    if numero_nuevo:
        dar_numero(eid)
        encolar('datos', eid, espera=45)
    return para(u, doc)


@app.delete('/api/expedientes/{eid}')
def borrar(eid: str, u=Depends(admin)):
    con.execute('UPDATE expedientes SET borrado=1 WHERE id=?', (eid,))
    con.execute('DELETE FROM cola WHERE exp=?', (eid,))
    con.execute('DELETE FROM fotos WHERE exp=?', (eid,))
    shutil.rmtree(DATA / 'miniaturas' / eid, ignore_errors=True)
    for f in (DATA / 'cola').glob(f'{eid}__*'):
        f.unlink(missing_ok=True)
    return {'ok': True, 'nota': 'La carpeta de OneDrive no se toca.'}


@app.post('/api/expedientes/{eid}/enviar')
def enviar(eid: str, u=Depends(admin)):
    if not leer_exp(eid):
        raise HTTPException(404)
    encolar('carpeta', eid)
    encolar('csv', eid)
    encolar('hoja', eid)
    encolar('datos', eid)
    return {'ok': True}


@app.post('/api/expedientes/{eid}/informe')
def pedir_informe(eid: str, u=Depends(admin)):
    if not leer_exp(eid):
        raise HTTPException(404)
    x = extra(eid).get('informe') or {}
    if x.get('estado') not in ('en cola', 'generando'):
        poner_informe(eid, {'estado': 'en cola', 't': time.time()})
        encolar('informe', eid, espera=2)
    return extra(eid).get('informe')


@app.get('/api/expedientes/{eid}/informe')
def ver_informe(eid: str, u=Depends(admin)):
    return extra(eid).get('informe') or {}


@app.get('/api/expedientes/{eid}/hoja.pdf')
def ver_hoja(eid: str, u=Depends(admin)):
    e = leer_exp(eid)
    if not e:
        raise HTTPException(404)
    b = hacer_hoja(e)
    if not b:
        raise HTTPException(400, 'Este expediente no tiene golpeos')
    return Response(b, media_type='application/pdf', headers={'Cache-Control': 'no-store'})


@app.get('/api/expedientes/{eid}/hoja')
def estado_hoja(eid: str, u=Depends(usuario)):
    e = leer_exp(eid)
    if not e or not puede(u, e):
        raise HTTPException(404)
    e['num'] = extra(eid).get('num')
    return {str(k): hoja.faltan(e, k) for k in (1, 2, 3)}


@app.post('/api/expedientes/{eid}/situacion')
def pedir_situacion(eid: str, u=Depends(admin)):
    e = leer_exp(eid)
    if not e:
        raise HTTPException(404)
    if not situacion.referencias((e.get('cli') or {}).get('ref_catastral')):
        raise HTTPException(400, 'Pon primero la referencia catastral (14 o 20 caracteres)')
    poner_situacion(eid, estado='haciendo', forzar=True, nuestras=(ver_situacion(eid) or {}).get('nuestras'))
    encolar('situacion', eid)
    return ver_situacion(eid)


@app.get('/api/expedientes/{eid}/situacion')
def estado_situacion(eid: str, u=Depends(admin)):
    return ver_situacion(eid) or {}


@app.get('/api/expedientes/{eid}/situacion/{n}')
def imagen_situacion(eid: str, n: int, u=Depends(admin)):
    f = DATA / 'miniaturas' / eid / f'situacion{n}.jpg'
    if n not in (1, 2) or not leer_exp(eid) or not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type='image/jpeg', headers={'Cache-Control': 'no-store'})


@app.get('/api/parcela')
async def parcela_en(x: float, y: float, huso: int = 30, u=Depends(admin)):
    if huso not in (29, 30, 31):
        raise HTTPException(400, 'Huso no válido')
    try:
        return await situacion.por_coordenadas(x, y, 25800 + huso)
    except situacion.NoSePuede as ex:
        raise HTTPException(400, str(ex))


@app.put('/api/expedientes/{eid}/num')
async def poner_numero(eid: str, req: Request, u=Depends(admin)):
    """{num: 202633} lo pone a mano; {num: null} da el siguiente."""
    e = leer_exp(eid)
    if not e:
        raise HTTPException(404)
    n = (await req.json()).get('num')
    if n not in (None, ''):
        if not re.fullmatch(r'20\d{4}', str(n).strip()):
            raise HTTPException(400, 'El número son 6 cifras: el año y dos más, por ejemplo 202633')
        n = int(n)
        for r in con.execute('SELECT e.doc FROM extra x JOIN expedientes e ON e.id=x.exp WHERE x.num=? AND x.exp<>? AND e.borrado=0', (n, eid)):
            raise HTTPException(409, f"El {n} ya es de «{json.loads(r['doc'])['nombre']}»")
    elif extra(eid).get('num'):
        raise HTTPException(400, 'Este expediente ya tiene número')
    dar_numero(eid, n or None)
    try:
        if await carpeta_hoja(e) == carpeta_exp(e):   # archivado o movido: no se toca
            encolar('datos', eid, espera=5)
    except Exception as ex:  # noqa: BLE001
        log.warning('Nº de %s: %s', eid, ex)
    encolar('hoja', eid, espera=10)
    return {'num': extra(eid).get('num')}


# ---- fotos
@app.post('/api/expedientes/{eid}/fotos/{slot}')
async def foto(eid: str, slot: str, archivo: UploadFile = File(...), u=Depends(usuario)):
    e = leer_exp(eid)
    if not e or not puede(u, e):
        raise HTTPException(404)
    if not (slot in ('1', '2', '3', 'portada', 'muestras') or (slot.startswith('t') and slot[1:].isdigit())):
        raise HTTPException(400, 'Hueco de foto no válido')
    bruto = await archivo.read()
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(bruto))).convert('RGB')
    except Exception:  # noqa: BLE001
        raise HTTPException(400, 'No es una imagen')
    if max(im.size) > 2000:
        im.thumbnail((2000, 2000))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=85)
    (DATA / 'cola' / f'{eid}__{slot}.jpg').write_bytes(buf.getvalue())
    mini = DATA / 'miniaturas' / eid
    mini.mkdir(exist_ok=True)
    im.thumbnail((480, 480))
    im.save(mini / f'{slot}.jpg', 'JPEG', quality=70)
    con.execute('INSERT INTO fotos(exp,slot,t,estado,nombre) VALUES(?,?,?,?,NULL) ON CONFLICT(exp,slot) DO UPDATE SET t=excluded.t, estado=excluded.estado, error=NULL',
                (eid, slot, time.time() * 1000, 'pendiente'))
    con.execute("DELETE FROM cola WHERE tipo='foto' AND exp=? AND dato=?", (eid, json.dumps({'slot': slot})))
    encolar('foto', eid, {'slot': slot})
    return para(u, e)['fotos']


@app.get('/api/expedientes/{eid}/fotos/{slot}/mini')
def mini(eid: str, slot: str, u=Depends(usuario)):
    e = leer_exp(eid)
    f = DATA / 'miniaturas' / eid / f'{slot}.jpg'
    if not e or not puede(u, e) or not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})


@app.delete('/api/expedientes/{eid}/fotos/{slot}')
def quitar_foto(eid: str, slot: str, u=Depends(usuario)):
    e = leer_exp(eid)
    if not e or not puede(u, e):
        raise HTTPException(404)
    r = con.execute('SELECT * FROM fotos WHERE exp=? AND slot=?', (eid, slot)).fetchone()
    if r:
        con.execute("DELETE FROM cola WHERE tipo='foto' AND exp=? AND dato=?", (eid, json.dumps({'slot': slot})))
        (DATA / 'cola' / f'{eid}__{slot}.jpg').unlink(missing_ok=True)
        (DATA / 'miniaturas' / eid / f'{slot}.jpg').unlink(missing_ok=True)
        if r['estado'] == 'subida' and r['nombre']:
            encolar('borrar_foto', eid, {'ruta': f"{carpeta_exp(e)}/INFORME/Imagenes/{r['nombre']}"})
        con.execute('DELETE FROM fotos WHERE exp=? AND slot=?', (eid, slot))
        if slot.startswith('t'):
            encolar('renombrar', eid, espera=10)
    return para(u, e)['fotos']


# ---- biblioteca de marcos geológicos
@app.get('/api/marcos')
def marcos(u=Depends(admin)):
    return [json.loads(r['doc']) for r in con.execute('SELECT doc FROM marcos')]


@app.put('/api/marcos/{clave}')
async def marco(clave: str, req: Request, u=Depends(admin)):
    d = await req.json()
    con.execute('INSERT INTO marcos VALUES(?,?,?) ON CONFLICT(clave) DO UPDATE SET doc=excluded.doc, updated=excluded.updated',
                (clave, json.dumps(d, ensure_ascii=False), d.get('updated') or time.time() * 1000))
    return {'ok': True}


@app.post('/api/claude')
async def claude(req: Request, u=Depends(admin)):
    if not OPT['anthropic_api_key']:
        raise HTTPException(400, 'Sin clave de la API de Anthropic')
    d = await req.json()
    async with httpx.AsyncClient(timeout=120) as h:
        r = await h.post('https://api.anthropic.com/v1/messages', headers={
            'x-api-key': OPT['anthropic_api_key'], 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
            json={'model': OPT['claude_modelo'], 'max_tokens': 4000, 'messages': [{'role': 'user', 'content': d['prompt']}]})
    if r.status_code != 200:
        raise HTTPException(502, f'Claude: {r.text[:300]}')
    txt = ''.join(b.get('text', '') for b in r.json().get('content', []))
    ini, fin = txt.find('{'), txt.rfind('}')
    try:
        return json.loads(txt[ini:fin + 1])
    except Exception:  # noqa: BLE001
        raise HTTPException(502, 'Respuesta de Claude sin JSON')


# ---- usuarios (administración)
@app.get('/api/usuarios')
def usuarios(u=Depends(admin)):
    return [dict(id=r['id'], usuario=r['usuario'], nombre=r['nombre'], rol=r['rol'], activo=r['activo'])
            for r in con.execute('SELECT * FROM usuarios ORDER BY rol, nombre')]


@app.post('/api/usuarios')
async def nuevo_usuario(req: Request, u=Depends(admin)):
    d = await req.json()
    us, pw = str(d.get('usuario', '')).strip().lower(), str(d.get('password', ''))
    if not us or len(pw) < 6:
        raise HTTPException(400, 'Usuario y contraseña (mínimo 6 caracteres)')
    sal, h = hashpw(pw)
    try:
        con.execute('INSERT INTO usuarios(usuario,nombre,rol,sal,hash) VALUES(?,?,?,?,?)',
                    (us, d.get('nombre') or us, 'admin' if d.get('rol') == 'admin' else 'trabajador', sal, h))
    except sqlite3.IntegrityError:
        raise HTTPException(400, 'Ese usuario ya existe')
    return usuarios(u)


@app.put('/api/usuarios/{uid}')
async def cambiar_usuario(uid: int, req: Request, u=Depends(admin)):
    d = await req.json()
    if 'password' in d and d['password']:
        if len(d['password']) < 6:
            raise HTTPException(400, 'Mínimo 6 caracteres')
        sal, h = hashpw(d['password'])
        con.execute('UPDATE usuarios SET sal=?, hash=? WHERE id=?', (sal, h, uid))
        con.execute('DELETE FROM sesiones WHERE uid=?', (uid,))
    if 'activo' in d:
        if uid == u['id'] and not d['activo']:
            raise HTTPException(400, 'No puedes desactivarte a ti mismo')
        con.execute('UPDATE usuarios SET activo=? WHERE id=?', (1 if d['activo'] else 0, uid))
        if not d['activo']:
            con.execute('DELETE FROM sesiones WHERE uid=?', (uid,))
    if d.get('nombre'):
        con.execute('UPDATE usuarios SET nombre=? WHERE id=?', (d['nombre'], uid))
    return usuarios(u)


# ---- estado y OneDrive
@app.get('/api/estado')
async def estado(u=Depends(admin)):
    est = 'conectado' if od.conectado() else 'no conectado'
    if kv_get('od_device'):
        r = await od.comprobar()
        est = 'conectado' if r == 'ok' else ('esperando el código' if r == 'esperando' else f'error: {r}')
    cola = [dict(tipo=r['tipo'], exp=r['exp'], intentos=r['intentos'], error=r['error'])
            for r in con.execute('SELECT * FROM cola ORDER BY id LIMIT 50')]
    nombres = {r['id']: json.loads(r['doc'])['nombre'] for r in con.execute('SELECT id, doc FROM expedientes')}
    for c in cola:
        c['expediente'] = nombres.get(c['exp'], c['exp'])
    libre = shutil.disk_usage(DATA).free
    ocupado = sum(f.stat().st_size for f in DATA.rglob('*') if f.is_file())
    return {'onedrive': est, 'cuenta': kv_get('od_cuenta'), 'client_id': bool(OPT['onedrive_client_id']),
            'cola': cola, 'pendientes': con.execute('SELECT COUNT(*) n FROM cola').fetchone()['n'],
            'ocupado_mb': round(ocupado / 1e6, 1), 'libre_mb': round(libre / 1e6),
            'carpeta': OPT['carpeta_geotecnicos'], 'plantillas': OPT['carpeta_plantillas']}


@app.post('/api/onedrive/conectar')
async def od_conectar(u=Depends(admin)):
    try:
        return await od.iniciar()
    except NoConectado as ex:
        raise HTTPException(400, str(ex))
    except httpx.HTTPError as ex:
        raise HTTPException(502, f'Microsoft no responde: {ex}')


@app.post('/api/onedrive/desconectar')
def od_desconectar(u=Depends(admin)):
    od.desconectar()
    return {'ok': True}


@app.post('/api/cola/reintentar')
def reintentar(u=Depends(admin)):
    con.execute('UPDATE cola SET proximo=0, intentos=0')
    return {'ok': True}


@app.exception_handler(NoConectado)
async def _nc(_req, ex):
    return JSONResponse({'detail': str(ex)}, status_code=400)


# ---- la web (la misma que va dentro del APK)
if WEB.exists():
    app.mount('/', StaticFiles(directory=WEB, html=True), name='web')
else:
    @app.get('/')
    def sin_web():
        return Response('Falta la carpeta web', media_type='text/plain')
