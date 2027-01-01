package dev.printowl.monitor;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;

import org.json.JSONObject;

import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/** Explicit two-hour sync session. No boot receiver, image downloads, or printer actions. */
public final class AlertService extends Service {
    static final String ALERTS = "printowl.alerts";
    static final String SYNC = "printowl.watch";
    static final long DURATION = 2 * 60 * 60 * 1000L;
    private static final int WATCH = 34, WARNING = 35;
    static volatile boolean running;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ScheduledExecutorService worker = Executors.newSingleThreadScheduledExecutor();
    private final Runnable expire = this::stopSelf;
    private NotificationManager manager;
    private MonitorApi api;
    private long deadline;
    private String sent = "";
    private boolean unavailable;
    private boolean stopped;

    static void channels(NotificationManager m) {
        m.createNotificationChannel(new NotificationChannel(SYNC, "상태 확인 중", NotificationManager.IMPORTANCE_LOW));
        m.createNotificationChannel(new NotificationChannel(ALERTS, "출력 경고", NotificationManager.IMPORTANCE_HIGH));
    }

    static boolean enabled(NotificationManager m) {
        return m.areNotificationsEnabled() && m.getNotificationChannel(ALERTS) != null
                && m.getNotificationChannel(ALERTS).getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    static String due(JSONObject data, long now) {
        try {
            JSONObject p = data.getJSONObject("print"), c = p.getJSONObject("camera");
            JSONObject alert = data.getJSONObject("vision").getJSONObject("alert");
            int slot = alert.getInt("reminder_number");
            String id = alert.getString("id");
            if (!"live-lan".equals(p.optString("source")) || !"PRINTING".equals(p.optString("job_state"))
                    || !p.optBoolean("status_fresh") || !c.optBoolean("fresh")
                    || !Boolean.FALSE.equals(alert.opt("reviewed_normal"))
                    || !id.matches(MonitorApi.INCIDENT) || slot < 1 || slot > 6) return null;
            for (String time : new String[]{p.getString("status_received_at"), c.getString("received_at")}) {
                long age = now - OffsetDateTime.parse(time).toInstant().getEpochSecond();
                if (age < -10 || age > 60) return null;
            }
            return id + "/" + slot;
        } catch (Exception invalid) { return null; }
    }

    private Notification notification(boolean warning) {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP), PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder builder = new Notification.Builder(this, warning ? ALERTS : SYNC)
                .setSmallIcon(R.drawable.ic_print).setContentTitle(warning ? "printowl · 출력 확인" : "printowl · 직접 알림")
                .setContentText(warning ? "출력 이상이 의심돼요. 카메라를 확인하세요." :
                        unavailable ? "서버 연결 확인 중 · 알림이 늦어질 수 있어요." : "선택한 프린터 확인 중 · 최대 2시간")
                .setContentIntent(open).setVisibility(Notification.VISIBILITY_PRIVATE)
                .setOngoing(!warning).setAutoCancel(warning);
        if (!warning) {
            PendingIntent end = PendingIntent.getService(this, 1, new Intent(this, AlertService.class)
                    .setAction("stop"), PendingIntent.FLAG_IMMUTABLE);
            builder.addAction(new Notification.Action.Builder(null, "알림 종료", end).build());
        }
        return builder.build();
    }

    private boolean samePrinter() {
        SharedPreferences p = getSharedPreferences("printowl", MODE_PRIVATE);
        return api != null && api.origin.equals(p.getString("origin", ""))
                && api.printer.equals(p.getString("printer", "main"));
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        if (intent == null || !"start".equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (api != null) return START_NOT_STICKY;
        manager = getSystemService(NotificationManager.class);
        channels(manager);
        try {
            startForeground(WATCH, notification(false));
            SharedPreferences prefs = getSharedPreferences("printowl", MODE_PRIVATE);
            api = new MonitorApi(prefs.getString("origin", ""), prefs.getString("printer", "main"));
            if (!enabled(manager)) { stopSelf(); return START_NOT_STICKY; }
        } catch (RuntimeException error) { stopSelf(); return START_NOT_STICKY; }
        running = true;
        deadline = SystemClock.elapsedRealtime() + DURATION;
        main.postDelayed(expire, DURATION);
        worker.scheduleWithFixedDelay(() -> {
            if (SystemClock.elapsedRealtime() >= deadline || !samePrinter()) {
                main.post(this::stopSelf);
                return;
            }
            try {
                JSONObject data = api.status();
                main.post(() -> update(data));
            } catch (Exception failure) { main.post(() -> update(null)); }
        }, 0, 12, TimeUnit.SECONDS);
        return START_NOT_STICKY;
    }

    private void update(JSONObject data) {
        if (stopped) return;
        if (!samePrinter() || SystemClock.elapsedRealtime() >= deadline || !enabled(manager)) {
            stopSelf();
            return;
        }
        try {
            if (unavailable != (data == null)) {
                unavailable = data == null;
                manager.notify(WATCH, notification(false));
            }
            if (data == null) return;
            String key = due(data, Instant.now().getEpochSecond());
            if (key == null) manager.cancel(WARNING);
            else if (!key.equals(sent)) {
                manager.notify(WARNING, notification(true));
                sent = key;
            }
        } catch (SecurityException ignored) { stopSelf(); }
    }

    @Override public void onTimeout(int startId, int fgsType) { stopSelf(); }
    @Override public IBinder onBind(Intent intent) { return null; }
    @Override public void onDestroy() {
        stopped = true;
        running = false;
        main.removeCallbacksAndMessages(null);
        worker.shutdownNow();
        if (manager != null) manager.cancel(WARNING);
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }
}
