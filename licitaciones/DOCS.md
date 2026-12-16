# Licitaciones

Cada día, a la hora que pongas en la configuración (por defecto a las **20:00**), revisa los datos abiertos de la
Plataforma de Contratación del Sector Público (perfiles alojados en la Plataforma y plataformas autonómicas agregadas)
y apunta en un Excel de OneDrive las licitaciones de **control de calidad en obras** de **Castilla-La Mancha**.

Es independiente de Golpeos DPSH: tiene su propia conexión a OneDrive y no comparte nada con él.

## Puesta en marcha

1. Instala el complemento, activa **Iniciar al arrancar** y **Mostrar en la barra lateral**, e inícialo.
2. Abre **Licitaciones** en la barra lateral de Home Assistant → **Conectar OneDrive** → abre el enlace, pon el código y entra con tu cuenta de Microsoft.
3. Pulsa **Buscar las abiertas de antes**: repasa los últimos 45 días y apunta las que siguen en plazo (tarda un rato). Desde entonces va solo cada día. Úsalo también si cambias zonas o palabras clave.

## El Excel

`OneDrive\Licitaciones\Licitaciones_control_calidad.xlsx`. Solo salen las que **se pueden presentar**: en plazo o
con anuncio previo (el plazo está a punto de abrir). Cada revisión añade las nuevas, actualiza el plazo de las que ya
están y **quita las cerradas** (plazo acabado, adjudicadas, anuladas…), con sus notas. La columna **Notas** es tuya y
puedes añadir columnas propias. No borres la columna **ID**, que es la que evita duplicados.

Si tienes el Excel abierto en el ordenador justo cuando se actualiza, OneDrive puede crear una copia en conflicto;
ciérralo antes de las 20:00 o simplemente quédate con la versión más reciente.

## Qué entra

- **Zona:** lugar de ejecución en Castilla-La Mancha (NUTS `ES42`) o, si no viene, organismo con código postal de
  Albacete, Ciudad Real, Cuenca, Guadalajara o Toledo.
- **Estado:** en plazo (sin haber pasado la hora límite) o anuncio previo.
- **Tema:** CPV de laboratorio, ensayos, control técnico o geotecnia, o alguna de las palabras clave en un contrato de obras. Se mira también cada lote: si solo encaja un lote (p. ej. «Lote 4: Control calidad de obra»), sale en la columna **Lote** con el importe de ese lote.
- **Dudosas:** las que tienen la palabra pero no está claro que sean de obras salen en el panel y no se apuntan. Si
  rellenas `anthropic_api_key`, Claude las revisa y apunta las que sí encajan (cuesta céntimos al día).

Todo se cambia en la pestaña **Configuración** (hora, archivo, CPV, palabras clave, zona).
