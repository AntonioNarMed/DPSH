package es.golpeos.dpsh;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.core.content.FileProvider;
import androidx.webkit.WebViewAssetLoader;

import java.io.File;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * La app es la misma web que sirve la Raspberry, metida dentro del APK para que abra
 * aunque no haya cobertura. Los datos van al servidor que se configura al entrar.
 */
public class MainActivity extends Activity {

    private static final String CONFIGURAR = "https://appassets.androidplatform.net/assets/web/index.html";
    private static final int ELEGIR_FOTO = 1;

    private WebView web;
    private ValueCallback<Uri[]> callbackFotos;
    private Uri fotoCamara;
    private SharedPreferences prefs;

    /** Dirección de la Raspberry (http://100.x.y.z:8099) o "" si aún no está puesta. */
    private String servidor() {
        return prefs.getString("servidor", "");
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.parseColor("#24343d"));

        prefs = getSharedPreferences("golpeos", MODE_PRIVATE);
        web = new WebView(this);
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setMediaPlaybackRequiresUserGesture(true);
        // la página va por https (dentro del APK) y la Raspberry por http dentro de Tailscale
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setSupportMultipleWindows(false);

        final WebViewAssetLoader cargador = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                // la web sale de dentro del APK aunque la dirección sea la de la Raspberry:
                // así abre sin cobertura y todo es del mismo sitio (sin bloqueos del navegador)
                Uri srv = Uri.parse(servidor());
                if (srv.getHost() != null && srv.getHost().equals(u.getHost()) && srv.getPort() == u.getPort()
                        && "GET".equals(request.getMethod())) {
                    String ruta = u.getPath() == null ? "/" : u.getPath();
                    if (!ruta.startsWith("/api/")) return deAssets(ruta);
                }
                return cargador.shouldInterceptRequest(u);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if ("appassets.androidplatform.net".equals(u.getHost())) return false;
                Uri srv = Uri.parse(servidor());
                if (srv.getHost() != null && srv.getHost().equals(u.getHost()) && srv.getPort() == u.getPort()) return false;
                // enlaces de fuera (hoja del IGME, inicio de sesión de Microsoft…): al navegador
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (ActivityNotFoundException ignored) {
                }
                return true;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (callbackFotos != null) callbackFotos.onReceiveValue(null);
                callbackFotos = callback;
                return abrirSelector(params);
            }
        });

        web.addJavascriptInterface(new Puente(), "GolpeosAndroid");

        if (savedInstanceState != null) web.restoreState(savedInstanceState);
        else abrir();
    }

    private void abrir() {
        String s = servidor();
        web.loadUrl(s.isEmpty() ? CONFIGURAR : s + "/");
    }

    private WebResourceResponse deAssets(String ruta) {
        if (ruta.equals("/") || ruta.isEmpty()) ruta = "/index.html";
        if (ruta.contains("..")) return null;
        try {
            InputStream in = getAssets().open("web" + ruta);
            String tipo = ruta.endsWith(".html") ? "text/html" : ruta.endsWith(".js") ? "text/javascript"
                    : ruta.endsWith(".css") ? "text/css" : ruta.endsWith(".png") ? "image/png"
                    : ruta.endsWith(".svg") ? "image/svg+xml" : ruta.endsWith(".json") ? "application/json" : "application/octet-stream";
            return new WebResourceResponse(tipo, "utf-8", in);
        } catch (Exception e) {
            return null;
        }
    }

    /** Cámara directamente si el campo lo pide (foto de cada DPSH); si no, cámara o galería. */
    private boolean abrirSelector(WebChromeClient.FileChooserParams params) {
        Intent camara = null;
        try {
            File dir = new File(getCacheDir(), "fotos");
            dir.mkdirs();
            File f = new File(dir, "foto_" + System.currentTimeMillis() + ".jpg");
            fotoCamara = FileProvider.getUriForFile(this, "es.golpeos.dpsh.fotos", f);
            camara = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            camara.putExtra(MediaStore.EXTRA_OUTPUT, fotoCamara);
            camara.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (Exception e) {
            fotoCamara = null;
        }

        Intent elegir;
        if (params.isCaptureEnabled() && camara != null) {
            elegir = camara;
        } else {
            Intent galeria = new Intent(Intent.ACTION_GET_CONTENT);
            galeria.addCategory(Intent.CATEGORY_OPENABLE);
            galeria.setType("image/*");
            if (params.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE) {
                galeria.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            }
            elegir = Intent.createChooser(galeria, "Foto");
            if (camara != null) elegir.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{camara});
        }
        try {
            startActivityForResult(elegir, ELEGIR_FOTO);
            return true;
        } catch (ActivityNotFoundException e) {
            callbackFotos = null;
            return false;
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode != ELEGIR_FOTO || callbackFotos == null) {
            super.onActivityResult(requestCode, resultCode, data);
            return;
        }
        Uri[] res = null;
        if (resultCode == RESULT_OK) {
            List<Uri> lista = new ArrayList<>();
            if (data != null && data.getClipData() != null) {
                ClipData c = data.getClipData();
                for (int i = 0; i < c.getItemCount(); i++) lista.add(c.getItemAt(i).getUri());
            } else if (data != null && data.getData() != null) {
                lista.add(data.getData());
            } else if (fotoCamara != null) {
                lista.add(fotoCamara);
            }
            if (!lista.isEmpty()) res = lista.toArray(new Uri[0]);
        }
        callbackFotos.onReceiveValue(res);
        callbackFotos = null;
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        web.saveState(outState);
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    /** La web pregunta por aquí si está dentro del APK. */
    private class Puente {
        @JavascriptInterface
        public String version() {
            return BuildConfig.VERSION_NAME;
        }

        /** "" vuelve a la pantalla de poner servidor. */
        @JavascriptInterface
        public void setServidor(String url) {
            String u = url == null ? "" : url.trim().replaceAll("/+$", "");
            prefs.edit().putString("servidor", u).apply();
            runOnUiThread(MainActivity.this::abrir);
        }
    }
}
