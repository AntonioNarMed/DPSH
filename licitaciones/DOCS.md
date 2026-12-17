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

## Hoja «Obras adjudicadas»

Obras (contratos de tipo obras) de tus zonas que se adjudican: obra, organismo, constructora adjudicataria, CIF,
importe y fecha. Son posibles clientes: en muchas obras el control de calidad lo contrata la constructora.
La columna **Control de calidad** dice si el anuncio lo menciona (p. ej. en los criterios de adjudicación) o si no
consta. Las filas no se quitan; se actualizan al formalizarse el contrato.

En las dos hojas hay enlaces al **pliego administrativo**, al **pliego técnico** y a **otros documentos** (proyecto, anexos…)
cuando el anuncio los trae. Si la licitación viene de una plataforma autonómica, los enlaces llevan a esa plataforma.

## Qué entra

- **Zona:** manda el lugar de ejecución (NUTS de la configuración). Solo si la licitación no lo indica se mira el código
  postal del organismo (muchos organismos estatales tienen sede en Madrid y contratan en toda España).
- **Estado:** en plazo (sin haber pasado la hora límite) o anuncio previo.
- **Tema:** CPV de laboratorio, ensayos, control técnico o geotecnia, o alguna de las palabras clave en un contrato de obras. Se mira también cada lote: si solo encaja un lote (p. ej. «Lote 4: Control calidad de obra»), sale en la columna **Lote** con el importe de ese lote.
- **Se descartan** inspecciones de ascensores, ITV, análisis de agua, mantenimiento, commissioning…, la obra en sí y
  los contratos de proyecto o dirección facultativa (salvo que el control de calidad sea un lote aparte).
- **Dudosas:** las que tienen la palabra pero no está claro que sean de obras salen en el panel y no se apuntan. Si
  rellenas `anthropic_api_key`, Claude las revisa y apunta las que sí encajan (cuesta céntimos al día).

Todo se cambia en la pestaña **Configuración** (hora, archivo, CPV, palabras clave, zona).
