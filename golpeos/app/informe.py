"""Genera el informe de Word de un expediente en el servidor.

Usa el mismo generar_informe.py y la misma Plantilla_Informe.docx de la carpeta de plantillas de OneDrive
(una sola copia para todos los expedientes) con los datos de la carpeta del expediente:
INFORME/Datos_informe.xlsx, INFORME/Imagenes y el Excel de ensayos de DPSH. El Word resultante, el
registro y las gráficas vuelven a INFORME del expediente."""
import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path

EJECUTOR = Path(__file__).with_name('ejecutar_informe.py')


class FaltaArchivo(Exception):
    pass


async def _bajar_varios(od, pares, en_paralelo=4):
    sem = asyncio.Semaphore(en_paralelo)

    async def uno(origen, destino):
        async with sem:
            b = await od.bajar(origen)
            if b is not None:
                destino.write_bytes(b)

    await asyncio.gather(*(uno(o, d) for o, d in pares))


def _resumen(registro: str) -> tuple[list[str], list[str]]:
    errores = [ln.strip() for ln in registro.splitlines() if '❌' in ln]
    avisos = [ln.strip() for ln in registro.splitlines() if '⚠' in ln]
    return errores, avisos


async def generar(od, base: str, plantillas: str, num=None) -> dict:
    with tempfile.TemporaryDirectory(prefix='informe_') as tmp:
        t = Path(tmp)
        inf, img, dpsh = t / 'INFORME', t / 'INFORME' / 'Imagenes', t / 'DPSH'
        img.mkdir(parents=True)
        dpsh.mkdir()
        for nombre in ('generar_informe.py', 'Plantilla_Informe.docx'):
            b = await od.bajar(f'{plantillas}/INFORME/{nombre}')
            if b is None:
                raise FaltaArchivo(f'No está {nombre} en {plantillas}/INFORME')
            (inf / nombre).write_bytes(b)
        b = await od.bajar(f'{base}/INFORME/Datos_informe.xlsx')
        if b is None:
            raise FaltaArchivo('El expediente no tiene INFORME/Datos_informe.xlsx')
        (inf / 'Datos_informe.xlsx').write_bytes(b)
        pares = [(f'{base}/INFORME/Imagenes/{h["name"]}', img / h['name'])
                 for h in await od.hijos(f'{base}/INFORME/Imagenes')
                 if 'file' in h and not h['name'].lower().startswith('grafica_dpshb')]
        pares += [(f'{base}/DPSH/{h["name"]}', dpsh / h['name'])
                  for h in await od.hijos(f'{base}/DPSH')
                  if 'file' in h and h['name'].lower().endswith('.xlsm') and not h['name'].startswith('~$')]
        await _bajar_varios(od, pares)

        proc = await asyncio.to_thread(
            subprocess.run, [sys.executable, str(EJECUTOR), str(inf / 'generar_informe.py'), str(num or '')],
            cwd=inf, input='', capture_output=True, text=True, timeout=600)
        f_reg = inf / 'registro_informe.txt'
        registro = f_reg.read_text(encoding='utf-8', errors='replace') if f_reg.exists() else ''
        if not registro:
            registro = (proc.stdout or '') + '\n' + (proc.stderr or '')
        salida = inf / 'Informe_generado.docx'
        ok = salida.exists() and '✅' in registro
        errores, avisos = _resumen(registro)
        if not ok and not errores:
            errores = [(proc.stderr or proc.stdout or 'El generador terminó sin crear el informe').strip().splitlines()[-1][:300]]

        await od.subir(f'{base}/INFORME/registro_informe.txt', registro.encode('utf-8'))
        if ok:
            for g in sorted(img.glob('grafica_dpshb*.png')):
                await od.subir(f'{base}/INFORME/Imagenes/{g.name}', g.read_bytes())
            await od.subir(f'{base}/INFORME/Informe_generado.docx', salida.read_bytes())
        return {'ok': ok, 'errores': errores[:5], 'avisos': avisos[:10]}
