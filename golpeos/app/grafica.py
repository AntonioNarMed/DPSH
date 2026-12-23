"""Gráfica de golpeo con el mismo aspecto que la del Excel (Penetrometro_DPSH.xlsm, pestañas DPSHn).

En el PC el generador exporta la gráfica del propio Excel; en el servidor no hay Excel, así que se
dibuja aquí igual: barras horizontales azules, profundidad 0,00 → 5,80 hacia abajo, eje de golpes
0-100 arriba y el número de golpes en blanco al final de cada barra."""
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

W, H = 1350, 1792                              # mismo tamaño que la exportada desde Excel
AZUL, GRIS, TEXTO, BORDE = '#73AADB', '#D9D9D9', '#404040', '#BFBFBF'
_fuentes = {f.name for f in font_manager.fontManager.ttflist}
FUENTE = next((f for f in ('Calibri', 'Carlito', 'DejaVu Sans') if f in _fuentes), 'sans-serif')


def dibujar(golpeos, destino, filas=30, paso=0.2):
    """golpeos: [(profundidad, nº golpes)] del ensayo; destino: ruta .png."""
    por_z = {round(float(z), 2): n for z, n in golpeos}
    zs = [round(i * paso, 2) for i in range(filas)]
    ns = [por_z.get(z) for z in zs]
    plt.rcParams['font.family'] = FUENTE
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = fig.add_axes([172 / W, 1 - 1763 / H, 1127 / W, 1620 / H])
    y = list(range(filas))
    vals = [n if isinstance(n, (int, float)) and n > 0 else 0 for n in ns]
    ax.barh(y, vals, height=0.575, color=AZUL, zorder=2)
    for i, v in enumerate(vals):
        if v:
            ax.text(min(v, 100) - 1.0, i, f'{v:g}', ha='right', va='center', color='white',
                    fontsize=12, fontweight='bold', zorder=3)
    ax.set_ylim(filas - 0.5, -0.5)
    ax.set_xlim(0, 100)
    ax.set_yticks(y)
    ax.set_yticklabels([f'{z:.2f}'.replace('.', ',') for z in zs], fontsize=26, color=TEXTO)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.xaxis.tick_top()
    ax.tick_params(axis='x', labelsize=26, colors=TEXTO, length=0, pad=10)
    ax.tick_params(axis='y', length=0, pad=10)
    ax.grid(axis='x', color=GRIS, linewidth=1.3, zorder=0)
    for lado in ('right', 'bottom'):
        ax.spines[lado].set_visible(False)
    for lado in ('left', 'top'):
        ax.spines[lado].set_color('#000000')
        ax.spines[lado].set_linewidth(1.6)
    fig.text(735 / W, 1 - 18 / H, 'Nº de Golpes', ha='center', va='top', fontsize=22, fontweight='bold', color=TEXTO)
    fig.text(12 / W, 0.5, 'Profundidad', ha='left', va='center', rotation=90, fontsize=16, fontweight='bold', color=TEXTO)
    fig.patches.append(plt.Rectangle((0, 0), 1, 1, transform=fig.transFigure, fill=False, edgecolor=BORDE, linewidth=1.5))
    fig.savefig(destino, facecolor='white')
    plt.close(fig)
    return destino
