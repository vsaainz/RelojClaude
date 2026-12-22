package com.victor.relojclaude;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.speech.tts.TextToSpeech;

import org.json.JSONObject;
import org.vosk.LibVosk;
import org.vosk.LogLevel;
import org.vosk.Model;
import org.vosk.Recognizer;
import org.vosk.android.RecognitionListener;
import org.vosk.android.SpeechService;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;

/**
 * "Oye Claude" de principio a fin:
 *   1. Escucha permanente de la palabra clave (Vosk, gramatica restringida).
 *   2. Al oirla, abre el overlay y pasa a DICTADO libre: muestra en vivo lo que dices.
 *   3. Cuando callas, manda tu frase al PC (/api/claude, Claude Code con tu suscripcion)
 *      y muestra + lee la respuesta. Luego vuelve a escuchar la palabra clave.
 * No toca "OK Google": el micro admite captura a la vez.
 */
public class WakeService extends Service implements RecognitionListener {

    private static final String CH = "reloj_claude_wake";
    private static final String GRAMMAR = "[\"oye claude\", \"oye claudio\", \"[unk]\"]";
    private static final String PCBASE = "http://192.168.1.213:5055";

    private Model model;
    private SpeechService speech;
    private Recognizer recActual;
    private final Handler main = new Handler(Looper.getMainLooper());
    private TextToSpeech tts;
    private boolean ttsListo = false;
    private String clave = "";

    private boolean capturando = false;
    private String comando = "";
    private long lastTrigger = 0;

    private final Runnable finPorSilencio = new Runnable() {
        public void run() { if (capturando) finalizarComando(comando); }
    };
    private final Runnable finPorMaximo = new Runnable() {
        public void run() { if (capturando) finalizarComando(comando); }
    };

    @Override
    public void onCreate() {
        super.onCreate();
        arrancarForeground();
        // Clave para /api/claude (fichero local del dispositivo, no va en el repo).
        try {
            File f = new File(getFilesDir(), "claude.key");
            if (f.exists()) {
                BufferedReader br = new BufferedReader(new InputStreamReader(new java.io.FileInputStream(f)));
                String l = br.readLine(); br.close();
                if (l != null) clave = l.trim();
            }
        } catch (Exception e) { android.util.Log.e("WakeService", "clave: " + e.getMessage()); }
        // Voz (lectura de la respuesta).
        try {
            tts = new TextToSpeech(this, new TextToSpeech.OnInitListener() {
                public void onInit(int status) {
                    if (status == TextToSpeech.SUCCESS) {
                        try { tts.setLanguage(new Locale("es", "ES")); } catch (Exception e) {}
                        ttsListo = true;
                    }
                }
            });
        } catch (Exception e) { android.util.Log.e("WakeService", "tts: " + e.getMessage()); }
        // Motor Vosk.
        try {
            LibVosk.setLogLevel(LogLevel.WARNINGS);
            model = new Model(getFilesDir().getAbsolutePath() + "/voskmodel");
            escucharPalabra();
        } catch (Exception e) {
            android.util.Log.e("WakeService", "init: " + e.getMessage(), e);
        }
    }

    private void arrancarForeground() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CH, "Reloj Claude", NotificationManager.IMPORTANCE_MIN);
            if (nm != null) nm.createNotificationChannel(ch);
        }
        Notification.Builder b = (Build.VERSION.SDK_INT >= 26)
            ? new Notification.Builder(this, CH) : new Notification.Builder(this);
        Notification n = b.setContentTitle("Reloj Claude")
            .setContentText("Escuchando \"Oye Claude\"")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .build();
        startForeground(1, n);
    }

    // --- Escucha de la palabra clave ---
    private void escucharPalabra() {
        cambiarReconocedor(GRAMMAR);
        capturando = false;
    }

    // --- Dictado libre de la orden ---
    private void escucharComando() {
        comando = "";
        cambiarReconocedor(null);   // null = vocabulario completo
        capturando = true;
        main.removeCallbacks(finPorMaximo);
        main.postDelayed(finPorMaximo, 12000);          // tope duro
        reiniciarSilencio();
    }

    private void reiniciarSilencio() {
        main.removeCallbacks(finPorSilencio);
        main.postDelayed(finPorSilencio, 3500);         // si callas 3,5 s, cierra la frase
    }

    private void cambiarReconocedor(String grammar) {
        try {
            if (speech != null) { speech.stop(); speech.shutdown(); speech = null; }
            if (recActual != null) { recActual.close(); recActual = null; }
            recActual = (grammar == null) ? new Recognizer(model, 16000.0f)
                                          : new Recognizer(model, 16000.0f, grammar);
            speech = new SpeechService(recActual, 16000.0f);
            speech.startListening(this);
        } catch (Exception e) {
            android.util.Log.e("WakeService", "cambiarReconocedor: " + e.getMessage(), e);
        }
    }

    // --- Palabra clave detectada ---
    private void disparar(String hyp) {
        if (hyp == null || !hyp.contains("claud")) return;
        long now = System.currentTimeMillis();
        if (now - lastTrigger < 2500) return;
        lastTrigger = now;
        Intent i = new Intent(this, WebViewActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        i.putExtra("okclaude", true);
        startActivity(i);
        // Pasar a dictado tras un momento (que el overlay salga y se suelte el micro).
        main.postDelayed(new Runnable() { public void run() { escucharComando(); } }, 350);
    }

    private static String texto(String json, String campo) {
        try { return new JSONObject(json).optString(campo, ""); } catch (Exception e) { return ""; }
    }

    private static String limpiar(String t) {
        if (t == null) return "";
        t = t.trim();
        String low = t.toLowerCase(Locale.ROOT);
        String[] pre = {"oye claudio", "oye claude", "claudio", "claude", "oye"};
        for (String p : pre) { if (low.startsWith(p)) { t = t.substring(p.length()).trim(); break; } }
        return t;
    }

    @Override
    public void onPartialResult(String hypothesis) {
        if (!capturando) { disparar(hypothesis); return; }
        String p = limpiar(texto(hypothesis, "partial"));
        if (p.length() > 0) { reiniciarSilencio(); WebViewActivity.ejecutar("if(window.ovParcial)ovParcial(" + jsStr(p) + ");"); }
    }

    @Override
    public void onResult(String hypothesis) {
        if (!capturando) { disparar(hypothesis); return; }
        String t = limpiar(texto(hypothesis, "text"));
        if (t.length() > 0) { comando = t; finalizarComando(t); }
    }

    @Override public void onFinalResult(String hypothesis) { }
    @Override public void onError(Exception e) { android.util.Log.e("WakeService", "err", e); }
    @Override public void onTimeout() { }

    // --- Fin de la orden: enviar al PC y responder ---
    private void finalizarComando(final String ordenRaw) {
        if (!capturando) return;
        capturando = false;
        main.removeCallbacks(finPorSilencio);
        main.removeCallbacks(finPorMaximo);
        final String orden = limpiar(ordenRaw);
        if (orden.length() < 2) {
            WebViewActivity.ejecutar("if(window.ovNada)ovNada();");
            main.postDelayed(new Runnable() { public void run() { escucharPalabra(); } }, 1500);
            return;
        }
        WebViewActivity.ejecutar("if(window.ovPensando)ovPensando(" + jsStr(orden) + ");");
        new Thread(new Runnable() { public void run() {
            final String resp = preguntarAlPc(orden);
            main.post(new Runnable() { public void run() {
                WebViewActivity.ejecutar("if(window.ovRespuesta)ovRespuesta(" + jsStr(resp) + ");");
                hablar(resp);
                escucharPalabra();   // volver a escuchar la palabra clave
            }});
        }}).start();
    }

    private String preguntarAlPc(String orden) {
        HttpURLConnection c = null;
        try {
            URL u = new URL(PCBASE + "/api/claude");
            c = (HttpURLConnection) u.openConnection();
            c.setRequestMethod("POST");
            c.setConnectTimeout(6000);
            c.setReadTimeout(130000);
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            c.setRequestProperty("X-Clave", clave);
            byte[] cuerpo = ("{\"texto\":" + jsStr(orden) + "}").getBytes("UTF-8");
            OutputStream os = c.getOutputStream(); os.write(cuerpo); os.close();
            int code = c.getResponseCode();
            java.io.InputStream is = (code >= 200 && code < 300) ? c.getInputStream() : c.getErrorStream();
            StringBuilder sb = new StringBuilder();
            if (is != null) {
                BufferedReader br = new BufferedReader(new InputStreamReader(is, "UTF-8"));
                String l; while ((l = br.readLine()) != null) sb.append(l);
                br.close();
            }
            if (code == 403) return "La voz de Claude esta desactivada en el PC.";
            String r = texto(sb.toString(), "respuesta");
            return (r.length() > 0) ? r : "No he podido responder.";
        } catch (Exception e) {
            return "No llego al PC. Comprueba que esta encendido.";
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private void hablar(String t) {
        try {
            if (ttsListo && t != null && t.length() > 0)
                tts.speak(t, TextToSpeech.QUEUE_FLUSH, null, "rc");
        } catch (Exception e) { }
    }

    /** Escapa una cadena para meterla como literal JS/JSON. */
    private static String jsStr(String s) {
        if (s == null) return "\"\"";
        StringBuilder b = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char ch = s.charAt(i);
            switch (ch) {
                case '\\': b.append("\\\\"); break;
                case '"': b.append("\\\""); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default:
                    if (ch < 0x20) b.append(String.format("\\u%04x", (int) ch));
                    else b.append(ch);
            }
        }
        return b.append("\"").toString();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) { return START_STICKY; }
    @Override public IBinder onBind(Intent intent) { return null; }

    @Override
    public void onDestroy() {
        super.onDestroy();
        main.removeCallbacksAndMessages(null);
        if (speech != null) { speech.stop(); speech.shutdown(); }
        if (recActual != null) recActual.close();
        if (model != null) model.close();
        if (tts != null) { tts.stop(); tts.shutdown(); }
    }
}
