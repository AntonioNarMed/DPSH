"""Convierte la web del artefacto de claude.ai en la web de la app (servidor propio + APK)."""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding='utf-8').read()


def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (a[:80], s.count(a))
    s = s.replace(a, b)


def cortar(ini, fin, nuevo=''):
    """Sustituye desde 'ini' (incluido) hasta 'fin' (excluido)."""
    global s
    i = s.index(ini)
    j = s.index(fin, i)
    s = s[:i] + nuevo + s[j:]


# ------------------------------------------------------------------ cabecera
rep("  $('fecha').value = e.fecha || '';", "  $('fecha').value = e.fecha || '';\n  pintarInf(e);")
rep('<title>Golpeos DPSH de campo</title>', '<title>Golpeos DPSH</title>\n<meta name="theme-color" content="#24343d">')
s = re.sub(r'<meta name="claude:search"[^>]*>\n', '', s)
rep('''  <div class="sync" id="sync">Guardado en este dispositivo</div>
</header>''', '''  <div class="sync" id="sync">Guardado en este dispositivo</div>
  <div class="who"><span id="quien"></span> <button class="lnk" id="salir" type="button">Cerrar sesión</button></div>
</header>''')
rep('.sync{font-size:13px;opacity:.85;margin-top:6px}', '''.sync{font-size:13px;opacity:.85;margin-top:6px}
.who{font-size:13px;opacity:.85;margin-top:2px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.lnk{background:none;border:0;color:inherit;text-decoration:underline;font:inherit;padding:4px 0;cursor:pointer}
.login{position:fixed;inset:0;z-index:50;background:var(--bg);display:grid;place-items:center;padding:20px}
.login form{width:min(420px,100%);display:grid;gap:12px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px}
.login h2{margin:0;font:700 28px/1.1 "Barlow Condensed",sans-serif}
.login label{display:grid;gap:4px;font-size:14px;color:var(--mute)}
.login input{min-height:48px;border-radius:8px;border:1px solid var(--line);background:var(--bg);padding:0 12px;font-size:17px;color:var(--ink)}
.login .err{color:#a33;font-size:14px;min-height:1.2em}
.login small{color:var(--mute);font-size:13px}''')

# superficie del solar (la plantilla del informe la tiene)
rep('''    <label>Superficie construida (m²)<input data-c="superficie" inputmode="decimal"></label>''',
    '''    <label>Superficie del solar (m²)<input data-c="superficie_solar" inputmode="decimal"></label>
    <label>Superficie construida (m²)<input data-c="superficie" inputmode="decimal"></label>''')

# ------------------------------------------------------------------ fotos y sección de Excel
rep('<p>Se guardan con el nombre que usa el informe y van en el ZIP, dentro de la carpeta Imagenes.</p>',
    '<p>Se guardan con el nombre que usa el informe y van solas a INFORME\\Imagenes del expediente en OneDrive.</p>')
cortar('  <h2>Pasar al Excel de ensayos</h2>', '  <div class="acts">', '''  <h2>Pasar al Excel de ensayos</h2>
  <p>No hay que hacer nada: los golpeos se guardan en <b>DPSH\\golpeos_dpsh.csv</b> de la carpeta del expediente en OneDrive y, al abrir el Excel del DPSH, la macro los pasa a la pestaña DATOS. Las fotos van a INFORME\\Imagenes y los datos del cliente a Datos_informe.xlsx.</p>
  <p>Si hiciera falta a mano, copia cada ensayo y pégalo en DATOS (C16 para el DPSH 1, F16 para el DPSH 2, I16 para el DPSH 3).</p>
''')
rep('''    <button class="btn" id="zip" type="button" hidden>Descargar todo (ZIP)</button>
    <button class="btn" id="xls" type="button" hidden>Descargar Datos_informe.xlsx</button>
    <button class="btn" id="csv" type="button" hidden>Descargar CSV</button>
''', '''    <button class="btn solo-admin" id="enviar" type="button">Enviar a OneDrive ahora</button>
    <button class="btn solo-admin pri" id="infBtn" type="button">Generar informe de Word</button>
''')
rep('''<script src="https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js"></script>
''', '')

# ------------------------------------------------------------------ administración (al final de main)
rep('''  <div class="msg" id="msg" role="status"></div>
</section>
</main>''', '''  <div class="msg" id="msg" role="status"></div>
  <div class="msg solo-admin" id="infEst" role="status"></div>
</section>

<style>
.adm{background:var(--card);border:1px solid var(--line);border-radius:14px}
.adm summary{list-style:none;cursor:pointer;padding:14px;min-height:52px;display:flex;flex-wrap:wrap;gap:4px 12px;justify-content:space-between;align-items:center}
.adm summary::-webkit-details-marker{display:none}
.adm summary b{font:700 22px/1.1 "Barlow Condensed",sans-serif}
.adm summary span{font-size:14px;color:var(--mute)}
.adm .in{padding:0 14px 14px;display:grid;gap:14px}
.adm h3{margin:0;font:700 18px/1.1 "Barlow Condensed",sans-serif}
.adm p,.adm li{font-size:15px;margin:0}
.adm ul{margin:0;padding-left:18px;display:grid;gap:4px}
.adm .fila{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.adm input{min-height:44px;border-radius:8px;border:1px solid var(--line);background:var(--bg);padding:0 10px;font-size:16px;color:var(--ink)}
.adm .cod{font:700 28px/1 "Barlow Condensed",sans-serif;letter-spacing:.08em;user-select:all}
.adm .chk{display:flex;gap:8px;align-items:center;min-height:40px;font-size:16px}
.adm .chk input{min-height:0;width:22px;height:22px}
.adm .us{display:grid;gap:6px}
.adm .u{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;border-top:1px solid var(--line);padding-top:6px}
.adm .u .btn{min-height:40px;font-size:15px;padding:0 10px}
@media(min-width:820px){.adm{grid-column:1/-1}}
</style>
<details class="adm solo-admin" id="adm">
  <summary><b>Administración</b><span id="admRes"></span></summary>
  <div class="in">
    <div>
      <h3>Quién hace este expediente</h3>
      <p>Los trabajadores solo ven los expedientes marcados aquí, y solo los golpeos y las fotos.</p>
      <div id="asig"></div>
    </div>
    <div>
      <h3>OneDrive</h3>
      <p id="odEst">Comprobando…</p>
      <div class="fila" id="odAcc"></div>
      <div id="odCod" hidden><p>Entra en <a id="odUrl" target="_blank" rel="noopener"></a>, pon este código y acepta con tu cuenta de Microsoft:</p><p class="cod" id="odCode"></p></div>
    </div>
    <div>
      <h3>Pendiente de pasar a OneDrive</h3>
      <ul id="cola"></ul>
      <div class="fila"><button class="btn" id="reintentar" type="button">Reintentar ahora</button></div>
    </div>
    <div>
      <h3>Usuarios</h3>
      <div class="us" id="usuarios"></div>
      <div class="fila" style="margin-top:8px">
        <input id="uNom" placeholder="Nombre" autocomplete="off">
        <input id="uUs" placeholder="Usuario" autocomplete="off" autocapitalize="none">
        <input id="uPw" placeholder="Contraseña (6 o más)" autocomplete="new-password">
        <button class="btn" id="uAdd" type="button">Añadir trabajador</button>
      </div>
    </div>
  </div>
</details>
</main>

<div class="login" id="login" hidden>
  <form id="fLogin" autocomplete="on">
    <h2>Golpeos DPSH</h2>
    <label id="lSrv">Servidor<input id="srv" inputmode="url" autocapitalize="none" placeholder="http://100.x.y.z:8099"></label>
    <label>Usuario<input id="lUs" autocomplete="username" autocapitalize="none" required></label>
    <label>Contraseña<input id="lPw" type="password" autocomplete="current-password" required></label>
    <div class="err" id="lErr" role="alert"></div>
    <button class="btn" type="submit">Entrar</button>
    <small>El servidor es la Raspberry: con Tailscale activo, su dirección 100.x.y.z y el puerto 8099.</small>
    <button class="lnk" id="cambiarSrv" type="button" hidden>Cambiar de servidor</button>
  </form>
</div>''')

# ------------------------------------------------------------------ capa del servidor
rep("let store = {}, curId = null, ens = 1, tramo = 0, buf = '', db = null, col = null, timer = null, assets = null, dl = null;",
    r"""let store = {}, curId = null, ens = 1, tramo = 0, buf = '', db = null, col = null, timer = null, assets = null, dl = null;
// ---- servidor propio (la Raspberry)
const APK = !!window.GolpeosAndroid;
const CONFIG_APK = APK && /androidplatform\.net$/.test(location.hostname);   // primera vez: falta la dirección del servidor
const SRV_KEY = 'golpeos-servidor', TK_KEY = 'golpeos-token', YO_KEY = 'golpeos-yo';
let API = CONFIG_APK ? '' : location.protocol.startsWith('http') ? location.origin : (localStorage.getItem(SRV_KEY) || '');
let token = localStorage.getItem(TK_KEY) || '';
let yo = null; try { yo = JSON.parse(localStorage.getItem(YO_KEY) || 'null'); } catch (e) { yo = null; }
const esAdmin = () => !!yo && yo.rol === 'admin';
class ErrApi extends Error { constructor(m, st) { super(m); this.st = st; } }
async function api(metodo, ruta, cuerpo, form) {
  if (!API || !token) throw new ErrApi('sin sesión', 0);
  const h = { Authorization: 'Bearer ' + token };
  if (cuerpo && !form) h['Content-Type'] = 'application/json';
  const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), form ? 120000 : 20000);
  let r;
  try { r = await fetch(API + ruta, { method: metodo, headers: h, body: form ? cuerpo : (cuerpo ? JSON.stringify(cuerpo) : undefined), signal: ctl.signal }); }
  catch (e) { throw new ErrApi('sin conexión', 0); } finally { clearTimeout(t); }
  if (r.status === 401) {
    // antes de echar al usuario, se comprueba otra vez la sesión (un fallo puntual no debe cerrarla)
    let sigue = false;
    try { sigue = (await fetch(API + '/api/yo', { headers: { Authorization: 'Bearer ' + token } })).ok; } catch (e) { sigue = true; }
    if (!sigue) { pedirLogin('La sesión ha caducado: vuelve a entrar.'); throw new ErrApi('sesión', 401); }
    throw new ErrApi('Fallo puntual del servidor, se reintentará', 503);
  }
  let d = null; try { d = await r.json(); } catch (e) {}
  if (!r.ok) throw new ErrApi((d && d.detail) || ('Error ' + r.status), r.status);
  return d;
}
const miniUrl = (id, slot, t) => `${API}/api/expedientes/${encodeURIComponent(id)}/fotos/${encodeURIComponent(slot)}/mini?token=${encodeURIComponent(token)}&v=${t || 0}`;""")

# guardar(): marca el expediente como pendiente de subir y sube todos los pendientes
cortar('function guardar() {', 'function render() {', r"""function guardar() {
  E().updated = Date.now(); E().sucio = true;
  try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) {}
  $('sync').textContent = token ? 'Guardando en el servidor…' : 'Guardado en este dispositivo';
  clearTimeout(timer);
  timer = setTimeout(subir, 1200);
}
function guardarLocal() { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) {} }
// lo que viene del servidor manda en las fotos; las que aún no han salido del móvil se conservan
function fotosDe(srvFotos, id) {
  const f = { ...(srvFotos || {}) };
  for (const key of Object.keys(locales)) { const [i, k] = key.split('|'); if (i === id && !f[k]) f[k] = { pend: true, t: Date.now() }; }
  return f;
}
let subiendo = false;
async function subir() {
  if (!token || subiendo) return;
  subiendo = true;
  let fallo = false;
  try {
    for (const e of Object.values(store)) {
      if (!e.sucio || e.ejemplo) continue;
      if (!esAdmin() && !e.srv) continue;
      const enviado = e.updated;
      try {
        const { fotos, sucio, srv, ...cuerpo } = e;
        const r = await api('PUT', '/api/expedientes/' + encodeURIComponent(e.id), cuerpo);
        const l = store[e.id]; if (!l) continue;
        l.srv = true; l.fotos = fotosDe(r.fotos, e.id);
        if (l.updated === enviado) l.sucio = false;
        if ((r.updated || 0) > (l.updated || 0)) { store[e.id] = { ...r, srv: true, fotos: fotosDe(r.fotos, e.id) }; }
      } catch (err) {
        if (err.st === 410 || err.st === 404) { delete store[e.id]; continue; }
        fallo = true; if (err.st) $('msg').textContent = 'El servidor no ha aceptado «' + e.nombre + '»: ' + err.message;
      }
    }
    guardarLocal();
    $('sync').textContent = fallo ? 'Sin conexión con el servidor: guardado en este dispositivo, se enviará al volver la cobertura' : 'Guardado en el servidor';
  } finally { subiendo = false; }
  if (!store[curId]) { curId = Object.keys(store)[0]; if (!curId) curId = nuevoExp('Ejemplo · parcela de prueba'); }
  render();
}
async function sincronizar() {
  if (!token) return;
  let lista;
  try { lista = await api('GET', '/api/expedientes'); }
  catch (err) { $('sync').textContent = 'Sin conexión con el servidor: trabajando en este dispositivo'; return; }
  const ids = new Set(lista.map(r => r.id));
  for (const r of lista) {
    const l = store[r.id];
    if (!l || !l.sucio || (r.updated || 0) > (l.updated || 0)) store[r.id] = { ...r, srv: true, fotos: fotosDe(r.fotos, r.id) };
    else l.fotos = fotosDe(r.fotos, r.id);
  }
  for (const l of Object.values(store)) if (l.srv && !ids.has(l.id) && !l.ejemplo) delete store[l.id];   // borrado o ya no asignado
  const reales = Object.values(store).filter(x => !x.ejemplo);
  if (reales.length) for (const x of Object.values(store)) if (x.ejemplo) delete store[x.id];
  if (!store[curId]) { const o = Object.values(store).sort((a, b) => (b.updated || 0) - (a.updated || 0))[0]; curId = o ? o.id : nuevoExp('Ejemplo · parcela de prueba'); ens = 1; tramo = inicio(); buf = ''; }
  guardarLocal();
  await subir();
  if (esAdmin()) cargarMarcos();
}

""")

rep("  curId = nuevoExp(n); ens = 1; tramo = 0; buf = ''; guardar(); render();",
    "  for (const x of Object.values(store)) if (x.ejemplo) delete store[x.id];\n  curId = nuevoExp(n); ens = 1; tramo = 0; buf = ''; guardar(); render(); if (esAdmin()) pintarAsig();")
# nuevo expediente: solo el administrador; el nombre es el de la carpeta de OneDrive
rep("""  const n = await dialogo('Nombre del expediente (como la carpeta, por ejemplo «26.12.10 - Almagro»):', '', true);
  if (!n) return;""", """  const n = await dialogo('Nombre del expediente. Será el nombre de su carpeta en OneDrive (por ejemplo «26.12.10 - Almagro»):', '', true);
  if (!n) return;
  if (/[\\\\/:*?"<>|]/.test(n)) { $('msg').textContent = 'El nombre no puede llevar \\\\ / : * ? " < > |'; return; }
  if (Object.values(store).some(x => !x.ejemplo && x.nombre.trim().toLowerCase() === n.trim().toLowerCase())) { $('msg').textContent = 'Ya hay un expediente con ese nombre.'; return; }""")
rep("""  delete store[curId];
  try { if (col) await col.doc(e.id).delete(); } catch (err) {}""", """  if (e.srv) { try { await api('DELETE', '/api/expedientes/' + encodeURIComponent(e.id)); } catch (err) { $('msg').textContent = 'No se ha podido borrar en el servidor: ' + err.message; return; } }
  delete store[curId];""")
rep("if (!(await dialogo(`¿Borrar «${e.nombre}» con sus golpeos, fotos y datos del cliente? No se puede deshacer.`, '', false))) return;",
    "if (!(await dialogo(`¿Borrar «${e.nombre}» de la app (golpeos, miniaturas y datos del cliente)? La carpeta de OneDrive no se toca.`, '', false))) return;")

# fotos: al servidor en vez de a los «assets» de claude.ai
rep("  const src = loc ? loc.url : (f && f.id ? '/_blob/' + f.id : '');", "  const src = srcFoto(e, String(ens));")
rep("  return loc ? loc.url : (f && f.id ? '/_blob/' + f.id : '');",
    "  return loc ? loc.url : (f && f.estado && token ? miniUrl(e.id, slot, f.t) : '');")
rep("""  const pend = slot && locales[fKey(e.id, slot)] ? ' · pendiente de subir' : '';""",
    """  const f = slot ? (e.fotos || {})[slot] : null;
  const pend = slot && locales[fKey(e.id, slot)] ? ' · en el móvil, se enviará con cobertura'
    : f && f.estado === 'subida' ? ' · en OneDrive ✓' : f && f.estado === 'pendiente' ? (f.error ? ' · OneDrive dio error, se reintenta' : ' · subiendo a OneDrive…') : '';""")
rep("  return `foto_trabajo${ordenTrabajo(e).indexOf(slot) + 1}.jpg`;", """  const f = (e.fotos || {})[slot];
  if (f && f.nombre && !locales[fKey(e.id, slot)]) return f.nombre;
  return `foto_trabajo${ordenTrabajo(e).indexOf(slot) + 1}.jpg`;""")
cortar('async function subirFoto(id, k) {', 'async function pendientes() {', r"""async function subirFoto(id, k) {
  const key = fKey(id, k), loc = locales[key];
  if (!loc || !token || !store[id]) return;
  if (!store[id].srv) { await subir(); if (!store[id] || !store[id].srv) return; }
  try {
    const fd = new FormData(); fd.append('archivo', loc.blob, 'foto.jpg');
    const fotos = await api('POST', `/api/expedientes/${encodeURIComponent(id)}/fotos/${encodeURIComponent(k)}`, fd, true);
    URL.revokeObjectURL(loc.url); delete locales[key]; await idbDo('readwrite', st => st.delete(key));
    if (store[id]) { store[id].fotos = fotosDe(fotos, id); guardarLocal(); }
    $('msg').textContent = 'Foto enviada al servidor; pasa sola a OneDrive.';
  } catch (err) { $('msg').textContent = err.st ? 'El servidor no ha aceptado la foto: ' + err.message : 'La foto queda guardada en el móvil y se enviará cuando haya conexión.'; }
  render();
}
""")
rep("  if (assets) await subirFoto(id, slot); else $('msg').textContent = 'Foto guardada en el móvil; se subirá a tu cuenta cuando haya conexión.';",
    "  if (token) await subirFoto(id, slot); else $('msg').textContent = 'Foto guardada en el móvil; se enviará al servidor cuando entres.';")
rep("""  E().fotos = E().fotos || {}; if (!E().fotos[slot]) E().fotos[slot] = { pend: true, t: Date.now() };
  guardar(); render();""", """  E().fotos = E().fotos || {}; if (!E().fotos[slot]) E().fotos[slot] = { pend: true, t: Date.now() };
  guardarLocal(); render();""")
rep("""  if (f && f.id && assets) { try { await assets.delete(f.id); } catch (err) {} }
  if (e.fotos) delete e.fotos[slot];
  guardar(); render();""", """  if (f && f.estado) {
    try { e.fotos = fotosDe(await api('DELETE', `/api/expedientes/${encodeURIComponent(e.id)}/fotos/${encodeURIComponent(slot)}`), e.id); }
    catch (err) { $('msg').textContent = 'No se ha podido quitar en el servidor: ' + err.message; return; }
  } else if (e.fotos) delete e.fotos[slot];
  guardarLocal(); render();""")
rep("""  const f = (e.fotos || {})[k];
  if (!f || !f.id) return null;
  try { const r = await fetch('/_blob/' + f.id); return r.ok ? await r.blob() : null; } catch (err) { return null; }""",
    """  return null;""")
cortar("$('zip').addEventListener('click', async () => {", "window.addEventListener('online', pendientes);", '')
rep("window.addEventListener('online', pendientes);", "window.addEventListener('online', () => { pendientes(); sincronizar(); });")

# descargas sueltas (Excel/CSV) ya no hacen falta: OneDrive lo recibe todo
cortar("const avisoMarco = () =>", "function csvTexto() {", '')
cortar("function xlsxDatos() {", "function csvTexto() {", '') if 'function xlsxDatos() {' in s else None

# biblioteca de marcos y Claude: en el servidor
rep("  if (mgCol) mgCol.doc(k.replace(/[^a-z0-9]+/g, '_')).set(JSON.parse(JSON.stringify(mgLib[k]))).catch(() => {});",
    "  if (token && esAdmin()) api('PUT', '/api/marcos/' + encodeURIComponent(k), mgLib[k]).catch(() => {});")
rep("    const r = await sample.json(prompt, { modelTier: 'complex' });", "    const r = await api('POST', '/api/claude', { prompt });")

# arranque: sin claude.ai
cortar('// cuenta de Claude: guarda en la nube y sincroniza el móvil con el ordenador', 'tramo = inicio();', r"""async function cargarMarcos() {
  try {
    const lista = await api('GET', '/api/marcos');
    let ch = false;
    for (const r of lista) { if (!r || !r.texto) continue; const k = clave(r.localidad); if (!mgLib[k] || (r.updated || 0) > (mgLib[k].updated || 0)) { mgLib[k] = r; ch = true; } }
    for (const [k, l] of Object.entries(mgLib)) { const r = lista.find(d => clave(d.localidad) === k); if (!r || (l.updated || 0) > (r.updated || 0)) api('PUT', '/api/marcos/' + encodeURIComponent(k), l).catch(() => {}); }
    if (ch) try { localStorage.setItem(MG_KEY, JSON.stringify(mgLib)); } catch (e) {}
  } catch (err) {}
}

// ---- sesión
function pedirLogin(txt) {
  token = ''; localStorage.removeItem(TK_KEY);
  $('lSrv').hidden = !CONFIG_APK;
  document.querySelectorAll('#fLogin label:not(#lSrv)').forEach(l => { l.hidden = CONFIG_APK; l.querySelector('input').required = !CONFIG_APK; });
  $('fLogin').querySelector('button').textContent = CONFIG_APK ? 'Guardar servidor' : 'Entrar';
  $('cambiarSrv').hidden = !APK || CONFIG_APK;
  $('srv').value = API; $('lErr').textContent = txt || ''; $('login').hidden = false;
  if (yo) $('lUs').value = yo.usuario;
}
function aplicarRol() {
  document.querySelectorAll('.solo-admin').forEach(el => { el.hidden = !esAdmin(); });
  $('cli').hidden = !esAdmin(); $('nuevo').hidden = !esAdmin(); $('borrar').hidden = !esAdmin();
  $('quien').textContent = yo ? `${yo.nombre} (${yo.rol === 'admin' ? 'administrador' : 'trabajador'})` + (APK ? ' · ' + location.host : '') : '';
  sample = yo && yo.claude ? true : null; mgPintar();
}
$('fLogin').addEventListener('submit', async ev => {
  ev.preventDefault();
  const srv = ($('lSrv').hidden ? API : $('srv').value.trim()).replace(/\/+$/, '');
  let base = /^https?:\/\//.test(srv) ? srv : 'http://' + srv;
  if (CONFIG_APK) {
    if (!/:\d+$/.test(base)) base += ':8099';
    window.GolpeosAndroid.setServidor(base);          // la app se vuelve a abrir ya con la dirección de la Raspberry
    return;
  }
  $('lErr').textContent = 'Entrando…';
  try {
    const r = await fetch(base + '/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ usuario: $('lUs').value.trim(), password: $('lPw').value }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { $('lErr').textContent = d.detail || 'No se ha podido entrar'; return; }
    if (yo && yo.id !== d.usuario.id) { for (const x of Object.values(store)) if (x.srv) delete store[x.id]; guardarLocal(); }
    API = base; token = d.token; yo = d.usuario;
    localStorage.setItem(SRV_KEY, API); localStorage.setItem(TK_KEY, token); localStorage.setItem(YO_KEY, JSON.stringify(yo));
    $('lPw').value = ''; $('login').hidden = true;
    try { yo = { ...yo, ...(await api('GET', '/api/yo')) }; localStorage.setItem(YO_KEY, JSON.stringify(yo)); } catch (e) {}
    aplicarRol(); await sincronizar(); await pendientes();
  } catch (err) { $('lErr').textContent = 'No se encuentra el servidor. ¿Está Tailscale activo y la dirección bien puesta?'; }
});
$('cambiarSrv').addEventListener('click', () => { if (window.GolpeosAndroid) window.GolpeosAndroid.setServidor(''); });
$('salir').addEventListener('click', async () => {
  if (Object.values(store).some(x => x.sucio && !x.ejemplo) && !(await dialogo('Hay cambios sin enviar al servidor. Si cierras la sesión se quedan en este móvil hasta que vuelvas a entrar. ¿Cerrar sesión?', '', false))) return;
  try { await api('POST', '/api/logout'); } catch (e) {}
  pedirLogin('');
});

// ---- administración
let asigUsuarios = [];
async function cargarAdmin() {
  if (!esAdmin() || !token) return;
  try {
    const [st, us] = await Promise.all([api('GET', '/api/estado'), api('GET', '/api/usuarios')]);
    asigUsuarios = us;
    $('admRes').textContent = `OneDrive: ${st.onedrive}` + (st.pendientes ? ` · ${st.pendientes} pendiente(s)` : '');
    $('odEst').textContent = st.onedrive === 'conectado' ? `Conectado${st.cuenta ? ' como ' + st.cuenta : ''}. Carpeta: ${st.carpeta}.`
      : !st.client_id ? 'Falta el identificador de la aplicación de Microsoft (onedrive_client_id) en la configuración del complemento.'
      : 'Estado: ' + st.onedrive + '.';
    $('odAcc').innerHTML = st.onedrive === 'conectado' ? '<button class="btn" type="button" data-od="desconectar">Desconectar</button>' : (st.client_id ? '<button class="btn" type="button" data-od="conectar">Conectar OneDrive</button>' : '');
    if (st.onedrive === 'conectado') $('odCod').hidden = true;
    $('cola').innerHTML = st.cola.length ? st.cola.map(c => `<li>${esc({ foto: 'Foto', csv: 'Golpeos (CSV)', datos: 'Datos_informe.xlsx', carpeta: 'Crear carpeta y copiar plantillas', renombrar: 'Renumerar fotos de trabajo', borrar_foto: 'Borrar foto' }[c.tipo] || c.tipo)} · ${esc(c.expediente)}${c.error ? ' · <i>' + esc(c.error) + '</i>' : ''}</li>`).join('') : '<li>Nada pendiente.</li>';
    $('usuarios').innerHTML = us.map(u => `<div class="u"><span><b>${esc(u.nombre)}</b> · ${esc(u.usuario)} · ${u.rol === 'admin' ? 'administrador' : 'trabajador'}${u.activo ? '' : ' · <i>desactivado</i>'}</span><span class="fila">`
      + `<button class="btn" type="button" data-u="${u.id}" data-acc="pw">Cambiar contraseña</button>`
      + (u.id !== yo.id ? `<button class="btn" type="button" data-u="${u.id}" data-acc="act">${u.activo ? 'Desactivar' : 'Activar'}</button>` : '') + '</span></div>').join('');
    pintarAsig();
  } catch (err) { $('odEst').textContent = 'No se puede consultar el servidor: ' + err.message; }
}
function pintarAsig() {
  const e = E(), tr = asigUsuarios.filter(u => u.rol !== 'admin' && u.activo);
  $('asig').innerHTML = tr.length ? tr.map(u => `<label class="chk"><input type="checkbox" data-asig="${u.id}"${(e.asignados || []).includes(u.id) ? ' checked' : ''}> ${esc(u.nombre)}</label>`).join('')
    : '<p>No hay trabajadores: añádelos abajo.</p>';
}
$('asig').addEventListener('change', ev => {
  const c = ev.target.closest('[data-asig]'); if (!c) return;
  const id = +c.dataset.asig, a = new Set(E().asignados || []);
  c.checked ? a.add(id) : a.delete(id); E().asignados = [...a]; guardar();
});
$('odAcc').addEventListener('click', async ev => {
  const b = ev.target.closest('[data-od]'); if (!b) return;
  try {
    if (b.dataset.od === 'conectar') {
      const d = await api('POST', '/api/onedrive/conectar');
      $('odUrl').href = /^https:\/\//.test(d.url) ? d.url : 'https://microsoft.com/devicelogin'; $('odUrl').textContent = d.url; $('odCode').textContent = d.codigo; $('odCod').hidden = false;
      const t0 = Date.now(), iv = setInterval(async () => { await cargarAdmin(); if (!$('odCod').hidden && Date.now() - t0 < 900000) return; clearInterval(iv); }, 5000);
    } else if (await dialogo('¿Desconectar OneDrive? Lo pendiente esperará hasta que lo vuelvas a conectar.', '', false)) { await api('POST', '/api/onedrive/desconectar'); }
  } catch (err) { $('odEst').textContent = err.message; }
  cargarAdmin();
});
$('reintentar').addEventListener('click', async () => { try { await api('POST', '/api/cola/reintentar'); } catch (e) {} setTimeout(cargarAdmin, 3000); });
$('enviar').addEventListener('click', async () => {
  await subir();
  try { await api('POST', `/api/expedientes/${encodeURIComponent(E().id)}/enviar`); $('msg').textContent = 'En cola: carpeta, golpeos y Datos_informe.xlsx van a OneDrive en unos segundos.'; }
  catch (err) { $('msg').textContent = E().srv ? 'No se ha podido: ' + err.message : 'El expediente aún no está en el servidor (sin conexión).'; }
  cargarAdmin();
});
// ---- informe de Word generado en el servidor (con la plantilla única de Plantillas)
let infTimer = null;
function textoInf(x) {
  if (!x || !x.estado) return '';
  const h = x.t ? new Date(x.t * 1000).toLocaleString('es-ES', { day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
  if (x.estado === 'en cola') return 'Informe: en cola…';
  if (x.estado === 'generando') return 'Informe: generándolo en el servidor…';
  if (x.estado === 'hecho') return `Informe generado (${h}): INFORME\\Informe_generado.docx en la carpeta del expediente.` + ((x.avisos || []).length ? ' Avisos: ' + x.avisos.join(' · ') : '');
  return `No se ha podido generar el informe (${h}): ` + ((x.errores || []).join(' · ') || 'error');
}
function pintarInf(e) {
  const el = $('infEst'); if (!el) return;
  el.hidden = !esAdmin();
  const n = e.num ? `Nº de expediente: ${e.num}. ` : '';
  el.textContent = n + textoInf(e.informe);
  $('infBtn').disabled = !!(e.informe && ['en cola', 'generando'].includes(e.informe.estado));
}
async function vigilarInf(id) {
  clearTimeout(infTimer);
  try {
    const x = await api('GET', `/api/expedientes/${encodeURIComponent(id)}/informe`);
    if (store[id]) { store[id].informe = x; if (curId === id) pintarInf(store[id]); }
    if (x && ['en cola', 'generando'].includes(x.estado)) infTimer = setTimeout(() => vigilarInf(id), 3000);
  } catch (err) { if (curId === id) $('infEst').textContent = 'No se puede consultar el informe: ' + err.message; }
}
$('infBtn').addEventListener('click', async () => {
  const id = E().id;
  await subir();
  if (!E().srv) { $('infEst').textContent = 'El expediente aún no está en el servidor (sin conexión).'; return; }
  if (!(await dialogo('Antes de generar el informe, si has cambiado algo en el Excel del DPSH, ábrelo y guárdalo en el PC para que se recalcule. ¿Generar ahora?', '', false))) return;
  try { const x = await api('POST', `/api/expedientes/${encodeURIComponent(id)}/informe`); E().informe = x; pintarInf(E()); vigilarInf(id); }
  catch (err) { $('infEst').textContent = 'No se ha podido: ' + err.message; }
});
$('uAdd').addEventListener('click', async () => {
  try {
    await api('POST', '/api/usuarios', { nombre: $('uNom').value.trim(), usuario: $('uUs').value.trim(), password: $('uPw').value });
    $('uNom').value = $('uUs').value = $('uPw').value = ''; $('msg').textContent = 'Trabajador añadido. Márcalo en «Quién hace este expediente».';
  } catch (err) { $('msg').textContent = err.message; }
  cargarAdmin();
});
$('usuarios').addEventListener('click', async ev => {
  const b = ev.target.closest('[data-u]'); if (!b) return;
  const u = asigUsuarios.find(x => x.id === +b.dataset.u);
  try {
    if (b.dataset.acc === 'pw') { const pw = await dialogo(`Nueva contraseña para ${u.nombre} (6 o más caracteres):`, '', true); if (!pw) return; await api('PUT', '/api/usuarios/' + u.id, { password: pw }); $('msg').textContent = 'Contraseña cambiada.'; }
    else await api('PUT', '/api/usuarios/' + u.id, { activo: !u.activo });
  } catch (err) { $('msg').textContent = err.message; }
  cargarAdmin();
});
$('adm').addEventListener('toggle', () => { if ($('adm').open) cargarAdmin(); });

// ---- arranque
if (token && API && !CONFIG_APK) { aplicarRol(); sincronizar().then(pendientes); } else pedirLogin('');
setInterval(() => { if (document.visibilityState === 'visible' && token) { sincronizar(); if ($('adm').open) cargarAdmin(); } }, 30000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && token) sincronizar(); });
pendientes();

""")
# al cambiar de expediente, refrescar la asignación
rep("$('expSel').addEventListener('change', () => { curId = $('expSel').value; ens = 1; tramo = inicio(); buf = ''; render(); });",
    "$('expSel').addEventListener('change', () => { curId = $('expSel').value; ens = 1; tramo = inicio(); buf = ''; render(); if (esAdmin()) pintarAsig(); });")

assert 'claude.use' not in s and '/_blob/' not in s, 'quedan restos de claude.ai'

# ====================================================================== v2
# Pantalla de inicio (nuevo expediente + lista), colores que entiende cualquier móvil,
# aspecto tipo app de Claude con la marca GEOMAT, y trabajadores que pueden crear expedientes.

# ---- colores: sin light-dark() (el WebView de muchos Android no lo entiende)
s = re.sub(r':root\{color-scheme:light dark;[^}]*\}', """
:root{color-scheme:light dark;
  --bg:#faf9f5;--card:#ffffff;--ink:#1f1e1d;--mute:#6f6e69;--line:#e6e3d9;
  --ochre:#2e2202;--ochre2:#f0ede4;--steel:#2e2202;--red:#c4372a;--gris:#8c9297;
  --pri:#2e2202;--onpri:#ffffff;--campo:#ffffff;--sombra:0 1px 2px rgba(31,30,29,.06),0 2px 8px rgba(31,30,29,.04)}
@media (prefers-color-scheme: dark){:root{
  --bg:#262624;--card:#30302e;--ink:#f3f1ea;--mute:#a6a49c;--line:#41413d;
  --ochre:#d9c9a8;--ochre2:#3b3529;--steel:#efe6d2;--red:#ef6a5c;--gris:#9aa0a5;
  --pri:#efe6d2;--onpri:#262624;--campo:#262624;--sombra:none}}
""", s, count=1)
s = s.replace('color:light-dark(#f6f1e7,#14181a)', 'color:var(--ink)')
s = s.replace('background:light-dark(#f6f1e7,#e9e4d8);color:#1f2a30', 'background:var(--campo);color:var(--ink);border:1px solid var(--line)')
assert 'light-dark(' not in s, 'queda light-dark'

# ---- letra del sistema (como la app de Claude; funciona sin internet)
s = re.sub(r'<link rel="stylesheet" href="https://fonts\.googleapis\.com[^>]*>\n', '', s)
SANS = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'
s = s.replace('"Barlow Condensed",Barlow,sans-serif', SANS).replace('"Barlow Condensed",sans-serif', SANS)
s = s.replace('Barlow,system-ui,sans-serif', SANS).replace('Barlow,sans-serif', SANS)
s = s.replace('<meta name="theme-color" content="#24343d">', '<meta name="theme-color" content="#2e2202">\n<link rel="icon" href="img/icono.png">')

# ---- cabecera del expediente: volver a la lista + nombre
rep('.top{background:var(--steel);color:var(--ink);', '.top{background:var(--bg);color:var(--ink);border-bottom:1px solid var(--line);')
rep('.top .btn{background:var(--ochre);border-color:var(--ochre);color:#1f2a30}', """.top .btn,.pri{background:var(--pri)!important;border-color:var(--pri)!important;color:var(--onpri)!important}
.barra{display:flex;align-items:center;justify-content:space-between;gap:12px}
.volver{background:none;border:0;color:var(--ink);font:600 16px/1 system-ui,sans-serif;padding:10px 4px;min-height:44px;cursor:pointer;display:flex;align-items:center;gap:6px}
.volver::before{content:"\\2039";font-size:28px;line-height:16px;margin-top:-3px}
.logochico{height:30px;width:auto;display:block}
.top h1{margin-top:4px}
.btn{box-shadow:var(--sombra)}
body.en-inicio .top,body.en-inicio main{display:none}
body:not(.en-inicio) .inicio{display:none}""")
rep("""<header class="top">
  <h1>Golpeos DPSH de campo</h1>
  <div class="exp">
    <select id="expSel" aria-label="Expediente"></select>
    <input id="fecha" type="date" aria-label="Fecha del ensayo">
    <button class="btn" id="nuevo" type="button">Nuevo expediente</button>
  </div>
  <div class="sync" id="sync">Guardado en este dispositivo</div>
  <div class="who"><span id="quien"></span> <button class="lnk" id="salir" type="button">Cerrar sesión</button></div>
</header>""", """<section class="inicio" id="inicio" aria-label="Expedientes">
  <div class="ini-top">
    <picture><source srcset="img/logo_oscuro.png" media="(prefers-color-scheme: dark)"><img class="logo" src="img/logo.png" alt="GEOMAT · Laboratorio de geotecnia y materiales"></picture>
  </div>
  <button class="btn pri grande" id="nuevo" type="button">＋ Nuevo expediente</button>
  <div class="ini-cab"><h2>Expedientes</h2><input id="buscar" type="search" placeholder="Buscar…" aria-label="Buscar expediente" autocomplete="off"></div>
  <div class="lista" id="lista"></div>
  <p class="ini-sync" id="syncInicio"></p>
  <div class="who"><span id="quien"></span> <button class="lnk" id="salir" type="button">Cerrar sesión</button></div>
</section>

<header class="top">
  <div class="barra">
    <button class="volver" id="volver" type="button">Expedientes</button>
    <picture><source srcset="img/icono_oscuro.png" media="(prefers-color-scheme: dark)"><img class="logochico" src="img/icono.png" alt=""></picture>
  </div>
  <h1 id="titulo">Expediente</h1>
  <div class="exp">
    <select id="expSel" aria-label="Expediente" hidden></select>
    <label class="flab">Fecha del ensayo <input id="fecha" type="date"></label>
  </div>
  <div class="sync" id="sync">Guardado en este dispositivo</div>
</header>""")
rep('main{display:grid;gap:16px;', """.inicio{max-width:760px;margin:0 auto;padding:max(20px,env(safe-area-inset-top)) max(16px,env(safe-area-inset-right)) calc(28px + env(safe-area-inset-bottom)) max(16px,env(safe-area-inset-left));display:grid;gap:16px}
.ini-top{display:flex;justify-content:center;padding:8px 0 4px}
.logo{width:min(320px,80vw);height:auto;display:block}
.grande{min-height:60px;font-size:19px;border-radius:14px}
.ini-cab{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:6px}
.ini-cab h2{margin:0;font:600 26px/1.1 ui-serif,Georgia,"Times New Roman",serif;letter-spacing:-.01em}
.ini-cab input{min-height:42px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--ink);padding:0 12px;font-size:16px;width:min(220px,50%)}
.lista{display:grid;gap:10px}
.item{display:grid;gap:4px;text-align:left;width:100%;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:14px 16px;cursor:pointer;box-shadow:var(--sombra);font:inherit}
.item:active{transform:scale(.995)}
.item b{font-size:17px}
.item .l2{font-size:14px;color:var(--mute)}
.item .l3{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
.chip{font-size:13px;padding:3px 9px;border-radius:999px;background:var(--ochre2);color:var(--ink)}
.chip.rech{background:transparent;border:1px solid var(--line)}
.chip.pend{background:transparent;border:1px dashed var(--mute);color:var(--mute)}
.vacio{color:var(--mute);text-align:center;padding:24px 8px;border:1px dashed var(--line);border-radius:14px}
.ini-sync{margin:0;color:var(--mute);font-size:13px;text-align:center}
.inicio .who{justify-content:center;color:var(--mute)}
.flab{display:flex;align-items:center;gap:8px;font-size:14px;color:var(--mute)}
main{display:grid;gap:16px;""")

# ---- administración: a la pantalla de inicio; la asignación, dentro del expediente
i = s.index('<details class="adm solo-admin" id="adm">'); j = s.index('</details>', i) + len('</details>')
adm = s[i:j]
s = s[:i] + """<details class="adm solo-admin" id="asigBox">
  <summary><b>Quién hace este expediente</b><span>Trabajadores</span></summary>
  <div class="in"><p>Los trabajadores solo ven los expedientes marcados aquí (y los que crean ellos), y solo los golpeos y las fotos.</p><div id="asig"></div></div>
</details>""" + s[j:]
a0 = adm.index('    <div>\n      <h3>Quién hace este expediente</h3>'); a1 = adm.index('    <div>\n      <h3>OneDrive</h3>')
adm = adm[:a0] + adm[a1:]
rep('  <p class="ini-sync" id="syncInicio"></p>', adm + '\n  <p class="ini-sync" id="syncInicio"></p>')
rep('@media(min-width:820px){.adm{grid-column:1/-1}}', '@media(min-width:820px){.adm{grid-column:1/-1}}\n.inicio .adm{margin-top:8px}')

rep('.inicio .who{justify-content:center;color:var(--mute)}', '.inicio .who{justify-content:center;color:var(--mute)}\n.login .btn[type=submit]{background:var(--pri);border-color:var(--pri);color:var(--onpri);min-height:52px;font-size:17px}')
# botones de color de acento: texto que se lea sobre el marrón (y sobre el crema en modo oscuro)
s = s.replace('background:var(--ochre);border-color:var(--ochre);color:#1f2a30;font-size:24px', 'background:var(--pri);border-color:var(--pri);color:var(--onpri);font-size:clamp(16px,4.6vw,22px)')
s = s.replace('background:var(--ochre);border-color:var(--ochre);color:#1f2a30', 'background:var(--pri);border-color:var(--pri);color:var(--onpri)')
assert 'color:#1f2a30' not in s
s = s.replace('.bar .f{position:absolute;inset:0 auto 0 0;background:var(--ochre);', '.bar .f{position:absolute;inset:0 auto 0 0;background:var(--gris);')
# ---- inicio de sesión con el logo
rep('    <h2>Golpeos DPSH</h2>', """    <picture><source srcset="img/logo_oscuro.png" media="(prefers-color-scheme: dark)"><img class="logo" src="img/logo.png" alt="GEOMAT" style="width:100%;max-width:300px;margin:0 auto 4px"></picture>
    <h2>Golpeos DPSH</h2>""")

# ---- lógica de pantallas
rep("const esAdmin = () => !!yo && yo.rol === 'admin';", r"""const esAdmin = () => !!yo && yo.rol === 'admin';
let vista = 'inicio';
const fechaCorta = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || ''); return m ? `${+m[3]}/${+m[2]}/${m[1]}` : ''; };
function pintarLista() {
  const q = ($('buscar').value || '').trim().toLowerCase();
  const xs = Object.values(store).filter(x => !x.ejemplo)
    .filter(x => !q || [x.nombre, x.cli && x.cli.localidad, x.cli && x.cli.cliente].some(t => (t || '').toLowerCase().includes(q)))
    .sort((a, b) => (b.updated || 0) - (a.updated || 0));
  $('lista').innerHTML = xs.length ? xs.map(x => {
    const ds = [1, 2, 3].map(i => (x.dpsh && x.dpsh[i]) || []).map((a, i) => a.length ? `<span class="chip${a[a.length - 1] >= (x.rechazo || 100) ? ' rech' : ''}">DPSH ${i + 1} · ${(a.length * 0.2).toFixed(1).replace('.', ',')} m</span>` : '').join('');
    const nf = Object.keys(x.fotos || {}).length;
    const l2 = [fechaCorta(x.fecha), x.cli && x.cli.localidad, x.cli && x.cli.cliente].filter(Boolean).map(esc).join(' · ');
    return `<button class="item" type="button" data-abrir="${esc(x.id)}"><b>${esc(x.nombre)}</b>${l2 ? `<span class="l2">${l2}</span>` : ''}<span class="l3">${ds || '<span class="chip pend">Sin golpeos</span>'}${nf ? `<span class="chip">${nf} foto${nf > 1 ? 's' : ''}</span>` : ''}${x.sucio ? '<span class="chip pend">Pendiente de enviar</span>' : ''}</span></button>`;
  }).join('') : `<div class="vacio">${q ? 'Ningún expediente coincide con la búsqueda.' : 'Todavía no hay expedientes. Pulsa «Nuevo expediente» para empezar.'}</div>`;
}
function irInicio() {
  vista = 'inicio'; document.body.classList.add('en-inicio'); pintarLista(); window.scrollTo(0, 0);
}
function abrirExp(id) {
  if (!store[id]) return;
  curId = id; ens = 1; tramo = inicio(); buf = ''; vista = 'exp';
  document.body.classList.remove('en-inicio'); render(); window.scrollTo(0, 0);
  try { history.pushState({ v: 'exp' }, ''); } catch (e) {}
  if (esAdmin() && token) api('GET', '/api/usuarios').then(us => { asigUsuarios = us; pintarAsig(); }).catch(() => {});
}""")
rep("  $('expSel').innerHTML = Object.values(store).sort((a, b) => b.updated - a.updated)",
    """  $('titulo').textContent = e.nombre;
  if (vista === 'inicio') pintarLista();
  $('expSel').innerHTML = Object.values(store).sort((a, b) => b.updated - a.updated)""")
rep("  curId = nuevoExp(n); ens = 1; tramo = 0; buf = ''; guardar(); render(); if (esAdmin()) pintarAsig();",
    "  curId = nuevoExp(n); ens = 1; tramo = 0; buf = ''; guardar(); abrirExp(curId);")
rep("""  curId = Object.values(store).sort((a, b) => b.updated - a.updated)[0].id; ens = 1; tramo = 0;
  try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (err) {}
  render();""", """  curId = Object.values(store).sort((a, b) => b.updated - a.updated)[0].id; ens = 1; tramo = 0;
  try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (err) {}
  irInicio();""")
# los trabajadores también crean expedientes (y los envían al servidor)
rep("      if (!esAdmin() && !e.srv) continue;\n", "")
rep("        if (err.st === 410 || err.st === 404) { delete store[e.id]; continue; }",
    "        if (err.st === 410 || err.st === 404) { delete store[e.id]; continue; }\n        if (err.st === 409 && !e.srv) { delete store[e.id]; if (curId === e.id) { curId = Object.keys(store)[0] || nuevoExp('Ejemplo · parcela de prueba'); irInicio(); } dialogo('No se ha creado «' + e.nombre + '»: ' + err.message + '.', '', false); continue; }")
rep("  $('cli').hidden = !esAdmin(); $('nuevo').hidden = !esAdmin(); $('borrar').hidden = !esAdmin();",
    "  $('cli').hidden = !esAdmin(); $('borrar').hidden = !esAdmin();")
rep("$('adm').addEventListener('toggle', () => { if ($('adm').open) cargarAdmin(); });", r"""$('adm').addEventListener('toggle', () => { if ($('adm').open) cargarAdmin(); });
$('lista').addEventListener('click', ev => { const b = ev.target.closest('[data-abrir]'); if (b) abrirExp(b.dataset.abrir); });
$('buscar').addEventListener('input', pintarLista);
$('volver').addEventListener('click', () => { if (history.state && history.state.v === 'exp') history.back(); else irInicio(); });
window.addEventListener('popstate', () => { if (vista === 'exp') irInicio(); });
new MutationObserver(() => { $('syncInicio').textContent = $('sync').textContent; }).observe($('sync'), { childList: true, characterData: true, subtree: true });""")
rep("if (token && API && !CONFIG_APK) { aplicarRol(); sincronizar().then(pendientes); } else pedirLogin('');",
    "irInicio();\nif (token && API && !CONFIG_APK) { aplicarRol(); sincronizar().then(pendientes); } else pedirLogin('');")
rep("    aplicarRol(); await sincronizar(); await pendientes();", "    aplicarRol(); irInicio(); await sincronizar(); await pendientes(); pintarLista();")

s = s.replace('<style>\n', '<style>\n[hidden]{display:none!important}\n', 1)
open(dst, 'w', encoding='utf-8').write(s)
print('ok', len(s))
