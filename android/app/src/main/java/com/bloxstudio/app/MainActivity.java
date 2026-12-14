package com.bloxstudio.app;

import android.annotation.SuppressLint;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import android.provider.MediaStore;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.MimeTypeMap;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.ProgressBar;
import android.widget.Toast;

import androidx.activity.OnBackPressedCallback;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.annotation.RequiresApi;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.content.ContextCompat;
import androidx.core.content.FileProvider;
import androidx.core.splashscreen.SplashScreen;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLDecoder;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * BLOX STUDIO. A thin, honest wrapper around the web product at
 * https://blox-studio-bot.fadehost.app - the site does the work, this app makes it
 * feel like an app: RTL Arabic, a splash that does not flash white, back inside the
 * site, links to Telegram/WhatsApp/mail in their own apps, pull to refresh, a real
 * offline screen, and films saved to the phone.
 */
public class MainActivity extends AppCompatActivity {

    private static final String HOME_URL = "https://blox-studio-bot.fadehost.app/";
    private static final String SITE_HOST = "blox-studio-bot.fadehost.app";
    private static final String UA_SUFFIX = " BloxStudioApp/1.0";

    private WebView web;
    private SwipeRefreshLayout swipe;
    private ProgressBar progress;
    private View errorView;

    private boolean firstPageLoaded = false;
    private boolean pageFailed = false;

    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());

    /** The app speaks Arabic whatever the phone is set to. */
    @Override
    protected void attachBaseContext(Context base) {
        Locale ar = new Locale("ar");
        Locale.setDefault(ar);
        Configuration cfg = new Configuration(base.getResources().getConfiguration());
        cfg.setLocale(ar);
        cfg.setLayoutDirection(ar);
        super.attachBaseContext(base.createConfigurationContext(cfg));
    }

    @Override
    protected void onCreate(@Nullable Bundle state) {
        SplashScreen splash = SplashScreen.installSplashScreen(this);
        super.onCreate(state);
        setContentView(R.layout.activity_main);
        splash.setKeepOnScreenCondition(() -> !firstPageLoaded);

        web = findViewById(R.id.web);
        swipe = findViewById(R.id.swipe);
        progress = findViewById(R.id.progress);
        errorView = findViewById(R.id.errorView);

        swipe.setColorSchemeColors(ContextCompat.getColor(this, R.color.gold),
                ContextCompat.getColor(this, R.color.muted));
        swipe.setOnRefreshListener(() -> {
            hideError();
            web.reload();
        });

        findViewById(R.id.retryBtn).setOnClickListener(v -> {
            hideError();
            web.reload();
        });
        findViewById(R.id.homeBtn).setOnClickListener(v -> {
            hideError();
            web.loadUrl(HOME_URL);
        });

        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);

        configureWeb();

        if (state != null) {
            web.restoreState(state);
        } else {
            web.loadUrl(HOME_URL);
        }

        // back goes back inside the site; only an empty history closes the app
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (web != null && web.canGoBack()) {
                    hideError();
                    web.goBack();
                } else {
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                }
            }
        });
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void configureWeb() {
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setUserAgentString(s.getUserAgentString() + UA_SUFFIX);

        web.setBackgroundColor(ContextCompat.getColor(this, R.color.navy));
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setWebViewClient(new SiteClient());
        web.setWebChromeClient(new SiteChrome());
        web.setDownloadListener(this::startDownload);
    }

    // ---------------------------------------------------------------- pages

    private class SiteClient extends WebViewClient {

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, @NonNull WebResourceRequest req) {
            Uri u = req.getUrl();
            if (req.isForMainFrame() && isSite(u)) {
                return false;
            }
            return route(u.toString());
        }

        @SuppressWarnings("deprecation")
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            Uri u = Uri.parse(url);
            if (isSite(u)) {
                return false;
            }
            return route(url);
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap favicon) {
            pageFailed = false;
            progress.setVisibility(View.VISIBLE);
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            progress.setVisibility(View.GONE);
            swipe.setRefreshing(false);
            if (!pageFailed) {
                hideError();
            }
            firstPageLoaded = true;
            CookieManager.getInstance().flush();
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
            if (req != null && req.isForMainFrame()) {
                pageFailed = true;
                showError();
            }
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest req, WebResourceResponse res) {
            if (req != null && req.isForMainFrame() && res != null && res.getStatusCode() >= 500) {
                pageFailed = true;
                showError();
            }
        }

        @Override
        public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
            handler.cancel();
            pageFailed = true;
            showError();
        }
    }

    /** target="_blank" links: send them through the same routing, never a second window. */
    private class SiteChrome extends WebChromeClient {
        @Override
        public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture, Message resultMsg) {
            final WebView probe = new WebView(MainActivity.this);
            probe.setWebViewClient(new WebViewClient() {
                @Override
                public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                    route(req.getUrl().toString());
                    v.post(v::destroy);
                    return true;
                }

                @SuppressWarnings("deprecation")
                @Override
                public boolean shouldOverrideUrlLoading(WebView v, String url) {
                    route(url);
                    v.post(v::destroy);
                    return true;
                }
            });
            WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
            transport.setWebView(probe);
            resultMsg.sendToTarget();
            return true;
        }
    }

    // ------------------------------------------------------------- routing

    private static boolean isSite(Uri u) {
        String host = u.getHost();
        if (host == null) {
            return false;
        }
        host = host.toLowerCase(Locale.ROOT);
        return host.equals(SITE_HOST) || host.equals("www." + SITE_HOST);
    }

    /**
     * @return true when the url was handed to something outside the WebView.
     */
    private boolean route(String rawUrl) {
        Uri u = Uri.parse(rawUrl);
        String scheme = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);

        if (scheme.equals("http") || scheme.equals("https")) {
            if (isSite(u)) {
                web.loadUrl(rawUrl);
                return true;
            }
            String host = u.getHost() == null ? "" : u.getHost().toLowerCase(Locale.ROOT);
            if (isWhatsAppHost(host)) {
                return openWhatsApp(rawUrl);
            }
            if (isTelegramHost(host)) {
                return openTelegram(rawUrl);
            }
            return openInBrowser(rawUrl);
        }
        if (scheme.equals("mailto")) {
            return openMail(rawUrl);
        }
        if (scheme.equals("tg") || scheme.equals("telegram")) {
            return openTelegram(rawUrl);
        }
        if (scheme.equals("whatsapp")) {
            return openWhatsApp(rawUrl);
        }
        if (scheme.equals("tel") || scheme.equals("sms") || scheme.equals("smsto")) {
            return launch(new Intent(Intent.ACTION_VIEW, u)) || openInBrowser(rawUrl);
        }
        return openInBrowser(rawUrl);
    }

    private static boolean isTelegramHost(String host) {
        return host.equals("t.me") || host.equals("telegram.me") || host.equals("telegram.dog")
                || host.equals("telesco.pe") || host.endsWith(".telegram.org");
    }

    private static boolean isWhatsAppHost(String host) {
        return host.equals("wa.me") || host.equals("whatsapp.com") || host.endsWith(".whatsapp.com");
    }

    private boolean openTelegram(String url) {
        Uri u = Uri.parse(url);
        String host = u.getHost() == null ? "" : u.getHost().toLowerCase(Locale.ROOT);
        List<String> segments = u.getPathSegments();
        if ((host.equals("t.me") || host.equals("telegram.me")) && segments.size() == 1) {
            Intent deep = new Intent(Intent.ACTION_VIEW,
                    Uri.parse("tg://resolve?domain=" + Uri.encode(segments.get(0))));
            if (launch(deep)) {
                return true;
            }
        }
        Intent direct = new Intent(Intent.ACTION_VIEW, u);
        direct.setPackage("org.telegram.messenger");
        if (launch(direct)) {
            return true;
        }
        if (launch(new Intent(Intent.ACTION_VIEW, u))) {
            return true;
        }
        return openInBrowser(url);
    }

    private boolean openWhatsApp(String url) {
        Uri u = Uri.parse(url);
        String host = u.getHost() == null ? "" : u.getHost().toLowerCase(Locale.ROOT);
        List<String> segments = u.getPathSegments();
        Uri target = u;
        if ((host.equals("wa.me") || host.equals("api.whatsapp.com")) && !segments.isEmpty()) {
            String last = segments.get(segments.size() - 1);
            if (last.matches("[0-9]{6,15}")) {
                target = Uri.parse("https://api.whatsapp.com/send?phone=" + last);
            }
        }
        for (String pkg : new String[]{"com.whatsapp", "com.whatsapp.w4b"}) {
            Intent i = new Intent(Intent.ACTION_VIEW, target);
            i.setPackage(pkg);
            if (launch(i)) {
                return true;
            }
        }
        if (launch(new Intent(Intent.ACTION_VIEW, target))) {
            return true;
        }
        return openInBrowser(url);
    }

    private boolean openMail(String url) {
        if (launch(new Intent(Intent.ACTION_SENDTO, Uri.parse(url)))) {
            return true;
        }
        return openInBrowser(url);
    }

    private boolean openInBrowser(String url) {
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
        i.addCategory(Intent.CATEGORY_BROWSABLE);
        if (launch(i)) {
            return true;
        }
        toast(getString(R.string.download_failed));
        return true;
    }

    private boolean launch(Intent intent) {
        try {
            startActivity(intent);
            return true;
        } catch (ActivityNotFoundException | SecurityException e) {
            return false;
        }
    }

    // --------------------------------------------------------- error screen

    private void showError() {
        progress.setVisibility(View.GONE);
        swipe.setRefreshing(false);
        firstPageLoaded = true;
        errorView.setVisibility(View.VISIBLE);
        errorView.setAlpha(0f);
        errorView.animate().alpha(1f).setDuration(150).start();
    }

    private void hideError() {
        pageFailed = false;
        if (errorView.getVisibility() == View.VISIBLE) {
            errorView.setVisibility(View.GONE);
        }
    }

    // ------------------------------------------------------------- download

    private static class Saved {
        final Uri uri;
        final String mime;

        Saved(Uri uri, String mime) {
            this.uri = uri;
            this.mime = mime;
        }
    }

    /** Fires for the site's «تحميل» link, which points at GET /film/&lt;id&gt;.mp4. */
    private void startDownload(String url, String userAgent, String contentDisposition,
                               String mimeType, long contentLength) {
        if (url == null) {
            return;
        }
        String scheme = Uri.parse(url).getScheme();
        scheme = scheme == null ? "" : scheme.toLowerCase(Locale.ROOT);
        if (!scheme.equals("http") && !scheme.equals("https")) {
            toast(getString(R.string.download_failed));
            return;
        }
        final String name = fileNameFor(url, contentDisposition, mimeType);
        final String mime = (mimeType == null || mimeType.trim().isEmpty()) ? "video/mp4" : mimeType;
        toast(getString(R.string.downloading));

        io.execute(() -> {
            try {
                Saved saved = fetchAndSave(url, userAgent, name, mime);
                ui.post(() -> {
                    toast(getString(R.string.download_saved));
                    openSaved(saved);
                });
            } catch (Exception e) {
                ui.post(() -> toast(getString(R.string.download_failed)));
            }
        });
    }

    private Saved fetchAndSave(String url, String ua, String name, String mime) throws IOException {
        String current = url;
        HttpURLConnection conn = null;
        InputStream in = null;
        for (int hop = 0; hop < 6; hop++) {
            conn = (HttpURLConnection) new URL(current).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(20000);
            conn.setReadTimeout(30000);
            if (ua != null && !ua.isEmpty()) {
                conn.setRequestProperty("User-Agent", ua);
            }
            conn.setRequestProperty("Accept", "*/*");
            String cookie = CookieManager.getInstance().getCookie(current);
            if (cookie != null && !cookie.isEmpty()) {
                conn.setRequestProperty("Cookie", cookie);
            }
            int code = conn.getResponseCode();
            if (code >= 300 && code < 400) {
                String location = conn.getHeaderField("Location");
                conn.disconnect();
                conn = null;
                if (location == null) {
                    break;
                }
                current = new URL(new URL(current), location).toString();
                continue;
            }
            if (code != HttpURLConnection.HTTP_OK) {
                conn.disconnect();
                throw new IOException("HTTP " + code);
            }
            in = conn.getInputStream();
            break;
        }
        if (in == null) {
            throw new IOException("no body");
        }
        try {
            return saveStream(in, name, mime);
        } finally {
            try {
                in.close();
            } catch (IOException ignored) {
                // nothing useful to do
            }
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private Saved saveStream(InputStream in, String name, String mime) throws IOException {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            return saveViaMediaStore(in, name, mime);
        }
        return saveViaFiles(in, name, mime);
    }

    /** API 29+: public Downloads/BLOX STUDIO, no storage permission needed. */
    @RequiresApi(Build.VERSION_CODES.Q)
    private Saved saveViaMediaStore(InputStream in, String name, String mime) throws IOException {
        ContentResolver cr = getContentResolver();
        ContentValues values = new ContentValues();
        values.put(MediaStore.Downloads.DISPLAY_NAME, name);
        values.put(MediaStore.Downloads.MIME_TYPE, mime);
        values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/BLOX STUDIO");
        values.put(MediaStore.Downloads.IS_PENDING, 1);
        Uri item = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (item == null) {
            throw new IOException("media store refused the file");
        }
        boolean ok = false;
        try {
            OutputStream out = cr.openOutputStream(item);
            if (out == null) {
                throw new IOException("no output stream");
            }
            try {
                copy(in, out);
                ok = true;
            } finally {
                out.close();
            }
        } finally {
            if (!ok) {
                cr.delete(item, null, null);
            }
        }
        ContentValues done = new ContentValues();
        done.put(MediaStore.Downloads.IS_PENDING, 0);
        cr.update(item, done, null, null);
        return new Saved(item, mime);
    }

    /** API 24-28: the app's own Downloads folder, still no permission needed. */
    private Saved saveViaFiles(InputStream in, String name, String mime) throws IOException {
        File dir = new File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), "BLOX STUDIO");
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException("cannot create " + dir);
        }
        File file = new File(dir, name);
        try (OutputStream out = new FileOutputStream(file)) {
            copy(in, out);
        }
        Uri uri = FileProvider.getUriForFile(this, getPackageName() + ".files", file);
        return new Saved(uri, mime);
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buffer = new byte[64 * 1024];
        int read;
        while ((read = in.read(buffer)) > 0) {
            out.write(buffer, 0, read);
        }
        out.flush();
    }

    private void openSaved(Saved saved) {
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(saved.uri, saved.mime);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        if (!launch(i)) {
            toast(getString(R.string.no_video_app));
        }
    }

    private String fileNameFor(String url, String contentDisposition, String mime) {
        String name = null;
        if (contentDisposition != null) {
            for (String part : contentDisposition.split(";")) {
                String token = part.trim();
                String lower = token.toLowerCase(Locale.ROOT);
                if (lower.startsWith("filename*=")) {
                    String value = token.substring("filename*=".length()).trim();
                    int idx = value.lastIndexOf("''");
                    if (idx >= 0) {
                        value = value.substring(idx + 2);
                    }
                    try {
                        name = URLDecoder.decode(value, "UTF-8");
                    } catch (Exception ignored) {
                        // keep looking
                    }
                } else if (lower.startsWith("filename=")) {
                    name = token.substring("filename=".length()).trim().replace("\"", "");
                }
            }
        }
        if (name == null || name.isEmpty()) {
            List<String> segments = Uri.parse(url).getPathSegments();
            if (segments.size() >= 2 && "film".equals(segments.get(0))) {
                name = "blox-" + segments.get(1);
            } else if (!segments.isEmpty()) {
                name = segments.get(segments.size() - 1);
            }
        }
        if (name == null || name.isEmpty()) {
            name = "blox-film";
        }
        name = name.replaceAll("[\\\\/:*?\"<>|]", "_");
        if (!name.contains(".")) {
            String ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime);
            name = name + "." + (ext == null ? "mp4" : ext);
        }
        return name;
    }

    // ------------------------------------------------------------ lifecycle

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) {
            web.onPause();
        }
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) {
            web.onResume();
        }
    }

    @Override
    protected void onSaveInstanceState(@NonNull Bundle outState) {
        super.onSaveInstanceState(outState);
        if (web != null) {
            web.saveState(outState);
        }
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        if (web != null) {
            swipe.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
