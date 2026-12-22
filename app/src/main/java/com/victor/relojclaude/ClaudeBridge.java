package com.victor.relojclaude;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.webkit.JavascriptInterface;
import android.widget.Toast;

/**
 * Puente JS <-> Android. De momento solo un aviso de prueba.
 * Aqui se iran enganchando las acciones reales: arrancar/parar apps del PC,
 * luces (Google Home), Home Assistant, Spotify y el "OK Claude".
 */
public class ClaudeBridge {

    private final Context ctx;

    public ClaudeBridge(Context ctx) {
        this.ctx = ctx;
    }

    @JavascriptInterface
    public void toast(final String msg) {
        Toast.makeText(ctx, msg, Toast.LENGTH_SHORT).show();
    }

    @JavascriptInterface
    public String ping() {
        return "ok";
    }

    /** Sonido corto de confirmacion al activarse "OK Claude" (tono nativo, suena siempre). */
    @JavascriptInterface
    public void beep() {
        try {
            final android.media.ToneGenerator tg =
                new android.media.ToneGenerator(android.media.AudioManager.STREAM_MUSIC, 85);
            tg.startTone(android.media.ToneGenerator.TONE_PROP_BEEP2, 180);
            new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(
                new Runnable() { public void run() { try { tg.release(); } catch (Exception ignored) {} } },
                500);
        } catch (Exception e) {
            android.util.Log.e("ClaudeBridge", "beep: " + e.getMessage());
        }
    }

    /** Prueba de convivencia del microfono: intenta capturar ~0,6s y devuelve la amplitud maxima.
     *  Sirve para comprobar si podemos escuchar ("OK Claude") sin romper el "OK Google" de la mano.
     *  Resultado: "ok:amp=NNN" si captura, o "fail:motivo" si no puede abrir el micro. */
    @JavascriptInterface
    public String micProbe() {
        android.media.AudioRecord ar = null;
        try {
            int sr = 16000;
            int min = android.media.AudioRecord.getMinBufferSize(sr,
                android.media.AudioFormat.CHANNEL_IN_MONO,
                android.media.AudioFormat.ENCODING_PCM_16BIT);
            if (min <= 0) return "fail:minbuf=" + min;
            ar = new android.media.AudioRecord(
                android.media.MediaRecorder.AudioSource.MIC, sr,
                android.media.AudioFormat.CHANNEL_IN_MONO,
                android.media.AudioFormat.ENCODING_PCM_16BIT, min * 2);
            if (ar.getState() != android.media.AudioRecord.STATE_INITIALIZED) {
                ar.release(); return "fail:noinit";
            }
            ar.startRecording();
            short[] buf = new short[min];
            int maxamp = 0; long t = System.currentTimeMillis();
            while (System.currentTimeMillis() - t < 600) {
                int n = ar.read(buf, 0, buf.length);
                if (n < 0) { ar.stop(); ar.release(); return "fail:read=" + n; }
                for (int i = 0; i < n; i++) { int a = Math.abs(buf[i]); if (a > maxamp) maxamp = a; }
            }
            ar.stop(); ar.release();
            return "ok:amp=" + maxamp;
        } catch (Exception e) {
            if (ar != null) { try { ar.release(); } catch (Exception ignored) {} }
            return "fail:" + e.getMessage();
        }
    }

    /** Vuelve a la ESFERA REAL de Google (donde funciona "Hey Google").
     *  OJO: el intent HOME genérico abre com.google.assistant.core/.launcher.SystemLauncherShim,
     *  que en este reloj se queda EN NEGRO. La esfera de verdad es AssistantLauncherActivity,
     *  así que la lanzamos explícitamente y solo caemos al HOME genérico si fallara. */
    @JavascriptInterface
    public void goHome() {
        if (!(ctx instanceof Activity)) return;
        final Activity act = (Activity) ctx;
        act.runOnUiThread(new Runnable() {
            @Override public void run() {
                // 1) Esfera real del Asistente (la buena)
                try {
                    Intent clock = new Intent(Intent.ACTION_MAIN);
                    clock.setComponent(new ComponentName(
                        "com.google.assistant.launcher",
                        "com.google.assistant.surfaces.clock.launcher.AssistantLauncherActivity"));
                    clock.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    act.startActivity(clock);
                    return;
                } catch (Exception ignored) {}
                // 2) Respaldo: HOME genérico del sistema
                try {
                    Intent home = new Intent(Intent.ACTION_MAIN);
                    home.addCategory(Intent.CATEGORY_HOME);
                    home.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                    act.startActivity(home);
                    return;
                } catch (Exception ignored) {}
                // 3) Último recurso: mandar nuestra app al fondo
                act.moveTaskToBack(true);
            }
        });
    }
}
