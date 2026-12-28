"""Imágenes de situación del informe a partir de la referencia catastral.

imagen_ubicacion_1: plano del Catastro, de lejos. imagen_ubicacion_2: foto aérea (PNOA) de cerca con las
líneas del Catastro. En las dos, la parcela va marcada en azul. Servicios públicos: Catastro e IGN."""
import asyncio
import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

CAT = 'http://ovc.catastro.meh.es'
PNOA = 'https://www.ign.es/wms-inspire/pnoa-ma'
W, H = 1500, 1256                               # misma proporción que las que se hacían a mano
AZUL = (0, 0, 230)
GML = '{http://www.opengis.net/gml/3.2}'


class NoSePuede(Exception):
    """Mensaje para enseñar en la app."""


def referencias(texto) -> list[str]:
    """Referencias (14 primeros caracteres = la parcela) que hay en el campo; admite varias."""
    out = []
    for t in re.split(r'[,;/\n]+|\s+y\s+', str(texto or '').upper()):
        t = re.sub(r'[^0-9A-Z]', '', t)
        if len(t) in (14, 20) and t[:14] not in out:
            out.append(t[:14])
    return out


def _fuente(tam):
    for d in ('/usr/share/fonts/carlito', '/usr/share/fonts/truetype/crosextra', '/usr/share/fonts'):
        r = next(iter(Path(d).rglob('Carlito-Bold.ttf')), None) if Path(d).is_dir() else None
        if r:
            return ImageFont.truetype(str(r), tam)
    return ImageFont.load_default()


async def _pedir(h, url, params):
    for intento in range(3):
        try:
            r = await h.get(url, params=params)
            if r.status_code == 200:
                return r
        except httpx.HTTPError:
            pass
        await asyncio.sleep(2 * (intento + 1))
    raise NoSePuede(('El Catastro' if 'catastro' in url else 'El IGN') + ' no responde ahora. Prueba más tarde.')


def anillos(xml: bytes) -> list[list[tuple[float, float]]]:
    """Contornos (exteriores y huecos) de la parcela, en metros UTM."""
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError:
        return []
    out = []
    for p in raiz.iter(GML + 'posList'):
        v = [float(x) for x in (p.text or '').split()]
        if len(v) >= 6:
            out.append(list(zip(v[0::2], v[1::2])))
    return out


async def parcela(h, ref):
    for epsg in (25830, 25829, 25831):
        r = await _pedir(h, f'{CAT}/INSPIRE/wfsCP.aspx', {
            'service': 'wfs', 'version': '2.0.0', 'request': 'getfeature', 'StoredQuerie_id': 'GetParcel',
            'srsname': f'EPSG::{epsg}', 'refcat': ref})
        a = anillos(r.content)
        if a:
            return epsg, a
    raise NoSePuede(f'El Catastro no encuentra la parcela {ref}. Revisa la referencia.')


def encuadre(geo, factor, minimo):
    """Rectángulo del terreno con la proporción de la imagen, centrado en la parcela."""
    xs, ys = [x for a in geo for x, _ in a], [y for a in geo for _, y in a]
    ancho = max((max(xs) - min(xs)) * factor, (max(ys) - min(ys)) * factor * W / H, minimo)
    cx, cy, alto = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, ancho * H / W
    return cx - ancho / 2, cy - alto / 2, cx + ancho / 2, cy + alto / 2


async def _wms(h, url, epsg, caja, w, extra):
    r = await _pedir(h, url, {'SERVICE': 'WMS', 'VERSION': '1.1.1', 'REQUEST': 'GetMap', 'STYLES': '', 'SRS': f'EPSG:{epsg}',
                              'BBOX': ','.join(f'{v:.2f}' for v in caja), 'WIDTH': w, 'HEIGHT': round(w * H / W), **extra})
    try:
        return Image.open(io.BytesIO(r.content)).convert('RGBA')
    except Exception:  # noqa: BLE001
        raise NoSePuede(('El Catastro' if 'catastro' in url else 'El IGN') + ' no ha devuelto la imagen. Prueba más tarde.') from None


def _escala(ancho_m):
    """Longitud redonda para la barra de escala, cerca de la quinta parte de la imagen."""
    tope = ancho_m / 5
    return max((v for v in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 2000, 5000) if v <= tope), default=1)


def componer(fondo, lineas, geo, caja, credito) -> bytes:
    im = fondo.resize((W, H), Image.LANCZOS).convert('RGBA')
    if lineas is not None:
        im.alpha_composite(lineas.resize((W, H), Image.LANCZOS))
    k = W / (caja[2] - caja[0])
    capa = Image.new('RGBA', (W * 2, H * 2), (0, 0, 0, 0))              # al doble, para que la línea salga suave
    d = ImageDraw.Draw(capa)
    for a in geo:
        pts = [((x - caja[0]) * k * 2, (caja[3] - y) * k * 2) for x, y in a]
        d.line(pts + pts[:2], fill=AZUL + (255,), width=16, joint='curve')
    im.alpha_composite(capa.resize((W, H), Image.LANCZOS))
    d = ImageDraw.Draw(im)
    f, fp = _fuente(26), _fuente(20)
    m = _escala(caja[2] - caja[0])
    b = m * k
    d.rectangle((18, H - 66, 18 + b + 34, H - 14), fill=(255, 255, 255, 255))
    d.text((18 + (b + 34) / 2, H - 50), f'{m} m', font=f, fill=(0, 0, 0), anchor='mm')
    d.line((35, H - 26, 35 + b, H - 26), fill=(0, 0, 0), width=5)
    for x in (35, 35 + b):
        d.line((x, H - 33, x, H - 19), fill=(0, 0, 0), width=4)
    d.rectangle((W - 72, 14, W - 14, 100), fill=(255, 255, 255, 255))   # norte
    d.text((W - 43, 32), 'N', font=f, fill=(0, 0, 0), anchor='mm')
    d.polygon([(W - 43, 46), (W - 58, 92), (W - 43, 82), (W - 28, 92)], fill=(0, 0, 0))
    w = d.textlength(credito, font=fp)
    d.rectangle((W - w - 26, H - 38, W - 10, H - 10), fill=(255, 255, 255, 255))
    d.text((W - 18, H - 24), credito, font=fp, fill=(60, 60, 60), anchor='rm')
    s = io.BytesIO()
    im.convert('RGB').save(s, 'JPEG', quality=92)
    return s.getvalue()


async def hacer(texto_ref) -> tuple[bytes, bytes]:
    refs = referencias(texto_ref)
    if not refs:
        raise NoSePuede('La referencia catastral no es válida: tiene que tener 14 o 20 caracteres.')
    async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=15), follow_redirects=True) as h:
        epsg, geo = await parcela(h, refs[0])
        for ref in refs[1:]:
            e2, g2 = await parcela(h, ref)
            if e2 == epsg:
                geo += g2
        lejos, cerca = encuadre(geo, 3.5, 250), encuadre(geo, 1.7, 45)
        cat = {'LAYERS': 'Catastro', 'FORMAT': 'image/png'}
        plano = await _wms(h, f'{CAT}/Cartografia/WMS/ServidorWMS.aspx', epsg, lejos, 1200, cat)
        lineas = await _wms(h, f'{CAT}/Cartografia/WMS/ServidorWMS.aspx', epsg, cerca, 1000, {**cat, 'TRANSPARENT': 'TRUE'})
        foto = await _wms(h, PNOA, epsg, cerca, W, {'LAYERS': 'OI.OrthoimageCoverage', 'FORMAT': 'image/jpeg'})
    return (componer(plano, None, geo, lejos, '© Dirección General del Catastro'),
            componer(foto, lineas, geo, cerca, 'PNOA © Instituto Geográfico Nacional · © D.G. del Catastro'))


async def por_coordenadas(x, y, epsg=25830) -> dict:
    """Parcela que hay en un punto (para proponerla cuando solo se tiene la posición del GPS)."""
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as h:
        r = await _pedir(h, f'{CAT}/ovcservweb/OVCSWLocalizacionRC/OVCCoordenadas.asmx/Consulta_RCCOOR',
                         {'SRS': f'EPSG:{epsg}', 'Coordenada_X': x, 'Coordenada_Y': y})
    t = {}
    try:
        for n in ET.fromstring(r.content).iter():
            t.setdefault(n.tag.split('}')[-1], (n.text or '').strip())
    except ET.ParseError:
        pass
    if not t.get('pc1'):
        raise NoSePuede('En esa posición no hay ninguna parcela (puede caer en la calle).')
    return {'ref': t['pc1'] + t['pc2'], 'dir': t.get('ldt', '')}
