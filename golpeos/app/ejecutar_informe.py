"""Ejecuta generar_informe.py (el de la carpeta de plantillas) en el servidor.

Lo carga como módulo y cambia solo dos cosas: no espera a «Pulsa Enter» y, como aquí no hay Excel
para exportar sus gráficas, las dibuja con el mismo aspecto (grafica.py)."""
import builtins
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import grafica  # noqa: E402

script, num = sys.argv[1], (sys.argv + [''])[2]
sys.argv = [script]
builtins.input = lambda *a, **k: ''
spec = importlib.util.spec_from_file_location('generar_informe', script)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def graficas_servidor(xl_path, ensayos, golpeos, carpeta):
    carpeta = Path(carpeta)
    carpeta.mkdir(exist_ok=True)
    salida = {}
    for e in ensayos:
        if golpeos.get(e):
            salida[e] = Path(grafica.dibujar(golpeos[e], carpeta / f'grafica_dpshb{e}.png'))
    print('   📊 Gráficas dibujadas en el servidor (mismo aspecto que las del Excel)')
    return salida


g.graficas_desde_excel = graficas_servidor
if num:                                                 # el nº de expediente es el de la app, no el del Excel
    leer = g.leer_excel_ensayos

    def leer_con_numero(*a, **k):
        r = leer(*a, **k)
        for c in (r if isinstance(r, tuple) else (r,)):
            if isinstance(c, dict):
                c['expediente'] = num
        return r

    g.leer_excel_ensayos = leer_con_numero
g.main()
