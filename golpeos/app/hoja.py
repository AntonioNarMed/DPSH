"""Hoja de resultados de los ensayos DPSH-B en PDF (una página por ensayo), hecha en el servidor.

Tiene el mismo aspecto que las fichas DPSH1-3 del Excel (Penetrometro_DPSH.xlsm): cabecera, tabla de golpeos
y barras; y añade lo que pide la UNE-EN ISO 22476-2 (par de giro, inclinación, ritmo, paradas, motivo del
final…). Lo que falta sale con una línea para rellenarlo a mano."""
import datetime as dt
import io
import re
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

N, STEP = 30, 0.2
AZUL, GRIS, LINEA, TEXTO, SUAVE = HexColor('#73AADB'), HexColor('#EDF1F4'), HexColor('#A9B3BC'), HexColor('#222222'), HexColor('#555555')
OSCURO, ROJO = HexColor('#1F3A4D'), HexColor('#C0392B')
NORMA = 'UNE-EN ISO 22476-2:2008 y A1:2014'


def _fuentes():
    for d in ('/usr/share/fonts/carlito', '/usr/share/fonts/truetype/crosextra', '/usr/share/fonts'):
        r = next(iter(Path(d).rglob('Carlito-Regular.ttf')), None) if Path(d).is_dir() else None
        if r and (r.parent / 'Carlito-Bold.ttf').exists():
            pdfmetrics.registerFont(TTFont('Carlito', str(r)))
            pdfmetrics.registerFont(TTFont('Carlito-Bold', str(r.parent / 'Carlito-Bold.ttf')))
            return 'Carlito', 'Carlito-Bold'
    return 'Helvetica', 'Helvetica-Bold'


F, FB = _fuentes()


def coma(x, d=2):
    return f'{x:.{d}f}'.replace('.', ',')


def _txt(v):
    return '' if v is None else str(v).strip()


def _num(v):
    try:
        return float(_txt(v).replace(',', '.'))
    except ValueError:
        return None


def _fecha(iso):
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', _txt(iso))
    return f'{m[3]}/{m[2]}/{m[1]}' if m else _txt(iso)


def golpeos(e, k):
    d = e.get('dpsh') or {}
    a = [x for x in (d.get(str(k)) or d.get(int(k)) or [])][:N]
    while a and a[-1] is None:
        a.pop()
    return a


def _lab(e, k):
    x = e.get('lab') or {}
    return x.get('com') or {}, x.get(str(k)) or {}


def nivel_agua(e):
    nf = _txt(e.get('nf'))
    if not nf:
        return ''
    return 'No aparece' if nf.lower() in ('no hay', 'no') else f"A {nf.replace('.', ',')} m"


def final(e, k):
    """Motivo del final: si acaba en rechazo se pone solo."""
    a, r = golpeos(e, k), int(e.get('rechazo') or 100)
    if a and (a[-1] or 0) >= r:
        return f'Rechazo: {r} golpes en un tramo de 20 cm'
    return _txt(_lab(e, k)[1].get('motivo'))


def faltan(e, k):
    """Lo que pide la norma y no está puesto, para avisar en la app."""
    a = golpeos(e, k)
    if not a:
        return []
    com, x = _lab(e, k)
    out = [] if e.get('num') else ['nº de expediente']
    out += [t for c, t in (('operador', 'operador'), ('tiempo', 'tiempo que hacía'), ('puntaza', 'tipo de puntaza'), ('maza', 'comprobar maza y caída'),
                          ('varillas', 'comprobar varillas')) if not _txt(com.get(c))]
    out += [t for c, t in (('cota', 'cota'), ('diam', 'diámetro de la puntaza'), ('incl', 'inclinación'),
                           ('ritmo', 'golpes por minuto')) if not _txt(x.get(c))]
    if not (_txt(x.get('pos')) or _txt(x.get('utm'))):
        out.append('posición o coordenadas')
    metros = int(len(a) * STEP + 1e-6)
    sin = [str(m) for m in range(1, metros + 1) if not _txt(x.get(f'par{m}'))]
    if sin:
        out.append('par de giro del metro ' + ', '.join(sin))
    if not _txt(e.get('nf')):
        out.append('nivel freático')
    if not final(e, k):
        out.append('motivo del final')
    if any(v is None for v in a):
        out.append('hay tramos sin golpes')
    d, i, r = _num(x.get('diam')), _num(x.get('incl')), _num(x.get('ritmo'))
    if d is not None and d < 49:
        out.append('puntaza gastada (menos de 49 mm)')
    if i is not None and i > 2:
        out.append('inclinación de más del 2 %: la norma manda parar' if i <= 5 else 'inclinación de más del 5 %: no vale')
    if r is not None and not 15 <= r <= 30:
        out.append('ritmo fuera de 15 a 30 golpes por minuto')
    return out


class Hoja:
    def __init__(self, c):
        self.c = c

    def t(self, x, y, s, tam=8.5, b=False, col=TEXTO, al='l', ancho=None):
        f = FB if b else F
        s = _txt(s)
        while ancho and tam > 6 and pdfmetrics.stringWidth(s, f, tam) > ancho:
            tam -= 0.25
        self.c.setFont(f, tam)
        self.c.setFillColor(col)
        {'l': self.c.drawString, 'r': self.c.drawRightString, 'c': self.c.drawCentredString}[al](x, y, s)

    def caja(self, x, y, w, h, relleno=None):
        self.c.setStrokeColor(LINEA)
        self.c.setLineWidth(0.5)
        if relleno:
            self.c.setFillColor(relleno)
        self.c.rect(x, y, w, h, fill=1 if relleno else 0)

    def dato(self, x, y, w, h, et, val, we):
        """Etiqueta a la izquierda y valor a la derecha; el texto largo baja a dos líneas."""
        self.caja(x, y, we, h, GRIS)
        self.caja(x + we, y, w - we, h)
        self.t(x + 3, y + h / 2 - 2.8, et, 8, True, ancho=we - 5)
        val = _txt(val)
        for tam in (8.5, 8, 7.5, 7, 6.5):
            ls = simpleSplit(val, F, tam, w - we - 6)
            if len(ls) * (tam + 1) <= h - 1:
                break
        ls = ls[:max(1, int((h - 1) // (tam + 1)))]
        y0 = y + h / 2 + (len(ls) - 1) * (tam + 1) / 2 - tam * 0.33
        for i, s in enumerate(ls):
            self.t(x + we + 3, y0 - i * (tam + 1), s, tam)


def pagina(c, e, k, logo, texto_decl):
    h = Hoja(c)
    W, H = A4
    M = 34
    A = W - 2 * M
    cli = e.get('cli') or {}
    com, x = _lab(e, k)
    a = golpeos(e, k)
    rech = int(e.get('rechazo') or 100)
    # cabecera
    if logo and Path(logo).exists():
        im = ImageReader(str(logo))
        iw, ih = im.getSize()
        c.drawImage(im, M, H - 30 - 38, 38 * iw / ih, 38, mask='auto')
    h.t(W - M, H - 38, 'Geomat Laboratorio', 11, True, al='r')
    h.t(W - M, H - 49, 'C/ Nieves, 26. 13260 Bolaños de Calatrava (Ciudad Real)', 8, col=SUAVE, al='r')
    h.t(W - M, H - 59, '626 554 405 · geomat@geomatlaboratorio.com', 8, col=SUAVE, al='r')
    if texto_decl:
        h.t(W - M, H - 69, texto_decl, 7.5, col=SUAVE, al='r', ancho=A * .62)
    y = H - 94
    c.setFillColor(OSCURO)
    c.rect(M, y, A, 17, fill=1, stroke=0)
    h.t(W / 2, y + 5, f'ENSAYO DE PENETRACIÓN DINÁMICA SUPERPESADA DPSH-B Nº {k} · {NORMA}', 10, True, white, 'c', A - 10)
    # datos
    g = 8
    w1 = (A - g) * .56
    w2 = A - g - w1
    al = 15
    obra = '. '.join(t.rstrip('. ') for t in (_txt(cli.get('direccion')), _txt(cli.get('localidad'))) if t)
    if _txt(cli.get('localidad')) and _txt(cli.get('localidad')).lower() in _txt(cli.get('direccion')).lower():
        obra = _txt(cli.get('direccion'))
    cota = _txt(x.get('cota'))
    izq = [('Nº expediente', e.get('num')),
           ('Fecha del ensayo', _fecha(e.get('fecha'))), ('Cliente', cli.get('cliente')),
           ('Tipo de obra', cli.get('obra') or cli.get('construccion_a_realizar')), ('Dirección', obra),
           ('Posición', x.get('pos')), ('UTM ETRS89', x.get('utm')), ('Cota (m)', cota), ('Nivel freático', nivel_agua(e)), ('Tiempo', com.get('tiempo')),
           ('Operador', com.get('operador'))]
    diam = _num(x.get('diam'))
    der = [('Equipo', 'EQ-15, fabricación propia'), ('Peso de la maza', '63,5 kg'), ('Altura de caída', '75 cm'),
           ('Puntaza', '20 cm², 90°' + (f", {_txt(com.get('puntaza')).lower()}" if _txt(com.get('puntaza')) else '')),
           ('Diámetro medido', f'{coma(diam, 1)} mm' if diam else ''), ('Varillaje', '32 mm'), ('Intervalo de golpeo', '20 cm'),
           ('Comprobación', {'Sí': 'Maza y caída: comprobadas', 'No': 'Maza y caída: sin comprobar'}.get(_txt(com.get('maza')), '')),
           ('Varillas', {'Sí': 'Rectas, comprobadas', 'No': 'No están rectas'}.get(_txt(com.get('varillas')), '')),
           ('Inclinación', f"{_txt(x.get('incl')).replace('.', ',')} %" if _txt(x.get('incl')) else ''),
           ('Golpes por minuto', x.get('ritmo'))]
    y -= 5
    for i in range(11):
        yy = y - (i + 1) * al
        h.dato(M, yy, w1, al, izq[i][0], izq[i][1], 74)
        h.dato(M + w1 + g, yy, w2, al, der[i][0], der[i][1], 84)
    y -= 11 * al + 8
    # tabla y barras
    fila, cab = 13.2, 18
    cw = (62, 38, 46)
    tw = sum(cw)
    xs = [M, M + cw[0], M + cw[0] + cw[1], M + tw]
    h.caja(M, y - cab, tw, cab, GRIS)
    for i, s in enumerate(('Profundidad (m)', 'N20', 'Par (Nm)')):
        h.t((xs[i] + xs[i + 1]) / 2, y - cab + 6, s, 8, True, al='c')
    gx, gw = M + tw + 14, A - tw - 14 - 4
    top = y - cab
    bot = top - N * fila
    c.setLineWidth(0.5)
    for v in range(0, 101, 20):
        px = gx + gw * v / 100
        c.setStrokeColor(LINEA if v else TEXTO)
        c.line(px, top, px, bot)
        h.t(px, top + 3, v, 8, al='c')
    h.t(gx + gw / 2, top + 12, 'Nº de golpes', 8, True, al='c')
    for i in range(N):
        yy = top - (i + 1) * fila
        for j in range(3):
            h.caja(xs[j], yy, cw[j], fila)
        h.t((xs[0] + xs[1]) / 2, yy + 4, f'{coma(i * STEP)} a {coma((i + 1) * STEP)}', 8, al='c')
        if i < len(a) and a[i] is not None:
            n, r = a[i], a[i] >= rech
            h.t((xs[1] + xs[2]) / 2, yy + 4, f'{n} R' if r else n, 8.5, True, ROJO if r else TEXTO, 'c')
            bw = gw * min(n, 100) / 100
            c.setFillColor(ROJO if r else AZUL)
            c.rect(gx, yy + 2, bw, fila - 4, fill=1, stroke=0)
            if n:
                dentro = bw > 16
                h.t(gx + bw + (-3 if dentro else 3), yy + 4, n, 8, True, white if dentro else TEXTO, 'r' if dentro else 'l')
        if (i + 1) % 5 == 0:
            m = (i + 1) // 5
            h.t((xs[2] + xs[3]) / 2, yy + 4, _txt(x.get(f'par{m}')).replace('.', ','), 8.5, al='c')
    c.setStrokeColor(TEXTO)
    c.setLineWidth(0.8)
    for m in range(1, 7):                               # raya más marcada cada metro
        c.line(M, top - m * 5 * fila, M + tw, top - m * 5 * fila)
    y = bot - 8
    # pie de datos
    fin = coma(len(a) * STEP) + ' m' if a else ''
    h.dato(M, y - al, w1 * .62, al, 'Prof. alcanzada', fin, 74)
    h.dato(M + w1 * .62 + g, y - al, A - w1 * .62 - g, al, 'Motivo del final', final(e, k), 74)
    y -= al + 4
    h.dato(M, y - al, A, al, 'Paradas > 5 min', x.get('paradas'), 74)
    y -= al + 4
    h.dato(M, y - 30, A, 30, 'Observaciones', ' '.join(_txt((e.get('obs') or {}).get(str(k))).split()), 74)
    y -= 30 + 12
    h.t(M, y, 'R = rechazo. Par: el mayor medido al girar las varillas en cada metro.', 7, col=SUAVE)
    h.t(M, y - 9, 'Resultados referidos solo al punto ensayado. No se puede reproducir en parte sin permiso escrito del laboratorio.', 7, col=SUAVE)
    h.t(W - M, y, 'Fdo.: Antonio Naranjo Medina, director técnico', 8.5, True, al='r')
    h.t(M, 16, f"Hoja hecha el {dt.date.today():%d/%m/%Y} con la aplicación Golpeos DPSH", 6.5, col=SUAVE)


def pdf(e, logo=None, texto_decl='') -> bytes | None:
    """PDF con una página por ensayo con golpeos; None si no hay ninguno."""
    ks = [k for k in (1, 2, 3) if golpeos(e, k)]
    if not ks:
        return None
    b = io.BytesIO()
    c = canvas.Canvas(b, pagesize=A4, pageCompression=1)
    c.setTitle(f"Hoja DPSH · {e.get('nombre', '')}")
    c.setAuthor('Geomat Laboratorio')
    for k in ks:
        pagina(c, e, k, logo, texto_decl)
        c.showPage()
    c.save()
    return b.getvalue()
