"""OneDrive personal a través de Microsoft Graph (inicio de sesión con código de dispositivo)."""
import time
from urllib.parse import quote

import httpx

LOGIN = 'https://login.microsoftonline.com/consumers/oauth2/v2.0'
GRAPH = 'https://graph.microsoft.com/v1.0'
SCOPE = 'Files.ReadWrite offline_access'


class NoConectado(Exception):
    pass


class OneDrive:
    def __init__(self, client_id: str, kv_get, kv_set):
        self.client_id = client_id
        self.kv_get, self.kv_set = kv_get, kv_set
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=20))

    # ------------------------------------------------------------ conexión
    def conectado(self) -> bool:
        return bool(self.kv_get('od_refresh'))

    async def iniciar(self) -> dict:
        if not self.client_id:
            raise NoConectado('Falta el identificador de la aplicación de Microsoft (onedrive_client_id) en la configuración.')
        r = await self.http.post(f'{LOGIN}/devicecode', data={'client_id': self.client_id, 'scope': SCOPE})
        r.raise_for_status()
        d = r.json()
        self.kv_set('od_device', d['device_code'])
        self.kv_set('od_device_hasta', str(time.time() + int(d.get('expires_in', 900))))
        return {'codigo': d['user_code'], 'url': d['verification_uri'], 'mensaje': d.get('message', '')}

    async def comprobar(self) -> str:
        """'ok', 'esperando' o mensaje de error."""
        dev = self.kv_get('od_device')
        if not dev:
            return 'ok' if self.conectado() else 'sin iniciar'
        r = await self.http.post(f'{LOGIN}/token', data={
            'grant_type': 'urn:ietf:params:oauth:grant-type:device_code', 'client_id': self.client_id, 'device_code': dev})
        d = r.json()
        if r.status_code == 200:
            self._guardar(d)
            self.kv_set('od_device', '')
            me = await self.get_json(f'{GRAPH}/me/drive')
            self.kv_set('od_cuenta', (me.get('owner', {}).get('user', {}) or {}).get('displayName', ''))
            return 'ok'
        if d.get('error') in ('authorization_pending', 'slow_down'):
            return 'esperando'
        self.kv_set('od_device', '')
        return d.get('error_description', d.get('error', 'error'))

    def desconectar(self):
        for k in ('od_refresh', 'od_access', 'od_caduca', 'od_cuenta', 'od_device'):
            self.kv_set(k, '')

    def _guardar(self, d):
        self.kv_set('od_access', d['access_token'])
        self.kv_set('od_caduca', str(time.time() + int(d.get('expires_in', 3600)) - 120))
        if d.get('refresh_token'):
            self.kv_set('od_refresh', d['refresh_token'])

    async def token(self) -> str:
        if not self.conectado():
            raise NoConectado('OneDrive no está conectado.')
        if float(self.kv_get('od_caduca') or 0) > time.time():
            return self.kv_get('od_access')
        r = await self.http.post(f'{LOGIN}/token', data={
            'grant_type': 'refresh_token', 'client_id': self.client_id,
            'refresh_token': self.kv_get('od_refresh'), 'scope': SCOPE})
        if r.status_code != 200:
            if r.json().get('error') == 'invalid_grant':
                self.desconectar()
                raise NoConectado('La sesión de OneDrive ha caducado: vuelve a conectarlo.')
            r.raise_for_status()
        self._guardar(r.json())
        return self.kv_get('od_access')

    async def _req(self, metodo, url, **kw):
        h = kw.pop('headers', {})
        h['Authorization'] = 'Bearer ' + await self.token()
        r = await self.http.request(metodo, url, headers=h, **kw)
        if r.status_code == 401:            # token revocado entre medias: se renueva una vez
            self.kv_set('od_caduca', '0')
            h['Authorization'] = 'Bearer ' + await self.token()
            r = await self.http.request(metodo, url, headers=h, **kw)
        return r

    async def get_json(self, url):
        r = await self._req('GET', url)
        r.raise_for_status()
        return r.json()

    # ------------------------------------------------------------ rutas
    @staticmethod
    def ruta(p: str) -> str:
        p = p.strip('/')
        return f'{GRAPH}/me/drive/root:/' + '/'.join(quote(s, safe='') for s in p.split('/')) + ':'

    async def item(self, p: str) -> dict | None:
        r = await self._req('GET', self.ruta(p))
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    async def carpeta(self, p: str) -> dict:
        """Crea la carpeta (y las de encima) si no existe."""
        it = await self.item(p)
        if it:
            return it
        padre, _, nombre = p.strip('/').rpartition('/')
        url = f'{GRAPH}/me/drive/root/children' if not padre else f'{GRAPH}/me/drive/items/{(await self.carpeta(padre))["id"]}/children'
        r = await self._req('POST', url, json={'name': nombre, 'folder': {}, '@microsoft.graph.conflictBehavior': 'fail'})
        if r.status_code == 409:
            return await self.item(p)
        r.raise_for_status()
        return r.json()

    async def subir(self, p: str, datos: bytes):
        padre = p.strip('/').rpartition('/')[0]
        if padre:
            await self.carpeta(padre)
        if len(datos) <= 4 * 1024 * 1024:
            r = await self._req('PUT', self.ruta(p) + '/content', content=datos)
            r.raise_for_status()
            return r.json()
        r = await self._req('POST', self.ruta(p) + '/createUploadSession',
                            json={'item': {'@microsoft.graph.conflictBehavior': 'replace'}})
        r.raise_for_status()
        url, tam, trozo = r.json()['uploadUrl'], len(datos), 5 * 1024 * 1024
        for ini in range(0, tam, trozo):
            parte = datos[ini:ini + trozo]
            r = await self.http.put(url, content=parte, headers={
                'Content-Range': f'bytes {ini}-{ini + len(parte) - 1}/{tam}'})
            r.raise_for_status()
        return r.json()

    async def hijos(self, p: str) -> list[dict]:
        """Archivos y carpetas dentro de una carpeta ([] si no existe)."""
        url = self.ruta(p) + '/children?$select=name,file,folder,size&$top=500'
        out = []
        while url:
            r = await self._req('GET', url)
            if r.status_code == 404:
                return []
            r.raise_for_status()
            j = r.json()
            out += j.get('value', [])
            url = j.get('@odata.nextLink')
        return out

    async def bajar(self, p: str) -> bytes | None:
        r = await self._req('GET', self.ruta(p) + '/content', follow_redirects=True)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.content

    async def borrar(self, p: str):
        r = await self._req('DELETE', self.ruta(p))
        if r.status_code not in (204, 404):
            r.raise_for_status()

    async def renombrar(self, p: str, nombre: str):
        r = await self._req('PATCH', self.ruta(p), json={'name': nombre})
        if r.status_code == 404:
            return False
        r.raise_for_status()
        return True

    async def copiar(self, origen: str, destino: str):
        """Copia un archivo si en el destino no existe ya (la copia la termina OneDrive por su cuenta)."""
        if await self.item(destino):
            return 'ya estaba'
        src = await self.item(origen)
        if not src:
            return 'no existe el original'
        padre_p, _, nombre = destino.strip('/').rpartition('/')
        padre = await self.carpeta(padre_p)
        r = await self._req('POST', f'{GRAPH}/me/drive/items/{src["id"]}/copy', json={
            'parentReference': {'driveId': padre['parentReference']['driveId'], 'id': padre['id']}, 'name': nombre})
        if r.status_code not in (202, 200):
            r.raise_for_status()
        return 'copiado'
