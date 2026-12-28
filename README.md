# Golpeos DPSH

App de campo para los ensayos DPSH: golpeos, fotos y datos del cliente. Funciona en el móvil (APK) y en el PC (navegador). Todo pasa por la Raspberry y acaba solo en la carpeta del expediente en OneDrive.

```
Móvil (APK) ─┐                       ┌─ Geotecnicos\<expediente>\DPSH\golpeos_dpsh.csv
             ├─ Tailscale ─ Raspberry ┼─ ...\INFORME\Imagenes\imagen_dpl1.jpg, foto_trabajo1.jpg…
PC (web) ────┘   (complemento HA)     └─ ...\INFORME\Datos_informe.xlsx
```

- **En la Raspberry no se acumulan fotos.** Cada foto se sube a OneDrive y se borra; solo queda una miniatura (~25 KB). Si no hay internet, las fotos esperan en cola.
- **Al crear un expediente** se crea su carpeta en OneDrive con las plantillas copiadas (Excel del DPSH, Datos_informe, plantilla del informe…).
- **Trabajadores**: usuario propio, ven solo los expedientes que les asignes y solo golpeos y fotos. No ven datos del cliente ni tienen acceso a Home Assistant ni a tu OneDrive.
- **Sin cobertura en campo**: el APK abre igual y guarda en el móvil; lo envía al volver la cobertura.

## Contenido

| Carpeta | Qué es |
|---|---|
| `golpeos/` | Complemento de Home Assistant (servidor Python + la web) |
| `licitaciones/` | Complemento aparte: revisión diaria de licitaciones de control de calidad en obras → Excel en OneDrive |
| `android/` | App Android (la misma web dentro de un APK) |
| `.github/workflows/apk.yml` | GitHub compila el APK en cada cambio |
| `golpeos/app/situacion.py` | Imágenes de situación del informe (Catastro y PNOA) a partir de la referencia catastral |
| `golpeos/app/hoja.py` | Hoja de resultados del DPSH en PDF (DPSH\Hoja_DPSH.pdf de cada expediente) |
| `tools/adaptar_web.py` | Genera `golpeos/web/index.html` a partir de la web original |

---

## Puesta en marcha (una sola vez)

### 1. Registrar la app en Microsoft (para que la Raspberry escriba en tu OneDrive)

1. Entra en <https://portal.azure.com> con tu cuenta de Microsoft (la del OneDrive). Si te lo pide, crea la cuenta gratuita de Azure; no hace falta pagar nada.
2. Busca **Registros de aplicaciones** → **Nuevo registro**.
   - Nombre: `Golpeos DPSH`
   - Tipos de cuenta: **Solo cuentas personales de Microsoft**
   - URI de redirección: déjalo vacío → **Registrar**.
3. Copia el **Id. de aplicación (cliente)**: es el `onedrive_client_id`.
4. **Autenticación** → *Configuración avanzada* → **Permitir flujos de clientes públicos: Sí** → Guardar.
5. **Permisos de API** → Agregar → Microsoft Graph → *Permisos delegados* → `Files.ReadWrite` y `offline_access` → Agregar.

### 2. Instalar el complemento en Home Assistant

1. **Ajustes → Complementos → Tienda de complementos** → menú ⋮ → **Repositorios** → pega la dirección de este repositorio de GitHub → Añadir.
2. Busca **Golpeos DPSH** → Instalar (tarda unos minutos la primera vez).
3. Pestaña **Configuración**:
   - `admin_password`: tu contraseña para la app.
   - `onedrive_client_id`: el del paso 1.
   - `carpeta_geotecnicos` y `carpeta_plantillas`: ya vienen con tus rutas (`Geotecnicos` y `Geotecnicos/Plantillas/Informe geotécnico`).
   - `anthropic_api_key` (opcional): para los borradores de marco geológico de localidades nuevas.
4. **Iniciar**, y activa *Iniciar al arrancar* y *Watchdog*.

### 3. Entrar y conectar OneDrive

1. Con Tailscale activo, abre en el PC `http://<IP Tailscale de la Raspberry>:8099` (la IP 100.x.y.z sale en la app de Tailscale).
2. Entra con `admin` y tu contraseña.
3. Abajo, **Administración → OneDrive → Conectar OneDrive**: sale un código y un enlace; ábrelo, pon el código y acepta con tu cuenta de Microsoft. Listo para siempre.

### 4. El APK

1. En GitHub, pestaña **Releases** del repositorio → descarga `GolpeosDPSH-1.0.N.apk` desde el móvil.
2. Ábrelo y permite *instalar apps de esta fuente* cuando lo pida.
3. Primera vez: pon la dirección de la Raspberry (`100.x.y.z`; el puerto 8099 se añade solo) y luego tu usuario.
4. Las actualizaciones se instalan encima, sin perder nada (por eso la firma va en los secretos de GitHub, ver abajo).

### 5. Trabajadores

1. Administración → **Usuarios** → nombre, usuario y contraseña → *Añadir trabajador*.
2. En cada expediente, **Quién hace este expediente** → márcalo.
3. Tailscale: desde la consola de Tailscale **comparte** solo la Raspberry con su correo (*Share*). Él instala Tailscale en su móvil, acepta, e instala el APK.

### 6. Excel del DPSH

Importa en el Excel de la plantilla (Alt+F11 → Archivo → Importar) `ImportarCampo.bas` y `ActualizarDatos.bas` (están en `Plantillas\Informe geotécnico\DPSH`). Al abrir el Excel de un expediente, si la app ha dejado golpeos nuevos en `DPSH\golpeos_dpsh.csv`, pregunta y los pasa a DATOS.

---

## Firma del APK (secretos de GitHub)

Para que el APK se pueda actualizar encima del anterior tiene que firmarse siempre con la misma llave. En el repositorio: **Settings → Secrets and variables → Actions → New repository secret**:

- `GOLPEOS_KEYSTORE_B64`: el contenido de `golpeos.jks.b64`
- `GOLPEOS_KEYSTORE_PASSWORD`: la contraseña de la llave

Guarda una copia de la llave y la contraseña fuera de GitHub: si se pierden, el siguiente APK obliga a desinstalar el anterior.

## Desarrollo

```bash
cd golpeos/app
pip install fastapi uvicorn httpx openpyxl pillow python-multipart
mkdir -p /tmp/gdata && echo '{"admin_password":"prueba123"}' > /tmp/gdata/options.json
GOLPEOS_DATA=/tmp/gdata GOLPEOS_WEB=../web uvicorn main:app --port 8099
```
