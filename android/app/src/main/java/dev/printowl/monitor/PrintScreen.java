package dev.printowl.monitor;

import android.graphics.Bitmap;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.Locale;

import static dev.printowl.monitor.Ui.*;

/** The live screen is updated in place so a new frame never interrupts scrolling. */
final class PrintScreen {
    final MainActivity ui;
    final boolean demo;
    final TextView job, state, percent, remaining, layer, receipt, nozzle, bed, material;
    final TextView cameraState, placeholder, visionState, observation, notice, recording;
    final ImageView camera;
    final View progress;
    final LinearLayout alertBox, learningBox, historyBox;
    final TextView normalCount, tangleCount, generalCount, lastTraining, trainingPlan;
    private String pendingIncident = "";
    private Bitmap frame;
    private String frameId = "", receivedAt = "";

    PrintScreen(MainActivity ui, boolean demo) {
        this.ui = ui;
        this.demo = demo;
        LinearLayout status = ui.card();
        LinearLayout top = ui.row(status, 0);
        job = ui.lead(top, "출력 상태", 18, WHITE);
        job.setPadding(0, 0, ui.dp(8), 0);
        state = ui.chip(top, "연결 중");
        LinearLayout stats = ui.row(status, 6);
        percent = ui.lead(stats, "—", 38, WHITE);
        LinearLayout info = ui.column();
        ui.add(stats, info, WRAP, WRAP, 0, 0);
        remaining = ui.line(info, "남은 시간  —", 15, MINT, true, 0);
        layer = ui.line(info, "레이어  —", 13, SOFT, false, 2);
        remaining.setGravity(Gravity.END);
        layer.setGravity(Gravity.END);
        LinearLayout track = ui.row(status, 10);
        track.setWeightSum(1);
        track.setBackground(ui.round(0xff334751, 5));
        progress = new View(ui);
        progress.setBackground(ui.round(MINT, 5));
        ui.add(track, progress, 0, ui.dp(7), 0, 0);
        receipt = ui.line(status, "프린터 응답 대기 중", 12, SOFT, false, 10);

        alertBox = ui.card();
        alertBox.setBackground(ui.round(0xff392d25, 20));
        alertBox.setVisibility(View.GONE);
        LinearLayout video = ui.card();
        LinearLayout title = ui.row(video, 0);
        ui.lead(title, "카메라", 17, WHITE);
        cameraState = ui.chip(title, "수신 대기");
        FrameLayout viewport = new FrameLayout(ui) {
            @Override protected void onMeasure(int width, int height) {
                int h = Math.min(MeasureSpec.getSize(width) * 9 / 16, ui.dp(342));
                super.onMeasure(width, MeasureSpec.makeMeasureSpec(h, MeasureSpec.EXACTLY));
            }
        };
        viewport.setBackground(ui.round(BG, 12));
        viewport.setClipToOutline(true);
        ui.add(video, viewport, FILL, WRAP, 0, 12);
        camera = new ImageView(ui);
        camera.setContentDescription(demo ? "모의 출력 그림" : "프린터 카메라");
        camera.setScaleType(ImageView.ScaleType.FIT_CENTER);
        viewport.addView(camera, FILL, FILL);
        placeholder = ui.label("카메라 연결 대기 중", 14, SOFT, false);
        placeholder.setGravity(Gravity.CENTER);
        viewport.addView(placeholder, FILL, FILL);
        if (demo) {
            camera.setImageResource(R.drawable.planter);
            cameraState.setText("모의 화면");
            placeholder.setVisibility(View.GONE);
        } else {
            camera.setOnClickListener(v -> { if (frame != null) ui.inspectFrame(frame, cameraState.getText()); });
        }
        LinearLayout temps = ui.row(video, 14);
        nozzle = metric(temps, "노즐");
        bed = metric(temps, "베드");
        material = metric(temps, "필라멘트");

        LinearLayout vision = ui.card();
        LinearLayout summary = ui.row(vision, 0);
        ui.lead(summary, "출력 감시", 17, WHITE);
        visionState = ui.chip(summary, "대기");
        observation = ui.line(vision, "", 14, WHITE, false, 9);
        recording = ui.line(vision, "", 13, SOFT, false, 5);
        ui.line(vision, "엉킴이나 들뜸은 카메라로도 확인하세요.", 13, SOFT, false, 6);
        historyBox = ui.card();
        historyBox.setVisibility(View.GONE);
        learningBox = ui.card();
        ui.line(learningBox, "사진과 자동 학습", 17, WHITE, true, 0);
        LinearLayout counts = ui.row(learningBox, 12);
        normalCount = metric(counts, "정상");
        tangleCount = metric(counts, "실제 엉킴");
        generalCount = metric(counts, "일반 실패");
        normalCount.setTextColor(MINT);
        tangleCount.setTextColor(AMBER);
        lastTraining = ui.line(learningBox, "", 14, WHITE, false, 14);
        trainingPlan = ui.line(learningBox, "", 13, SOFT, false, 6);
        learningBox.setVisibility(View.GONE);
        notice = ui.line(ui.body, "", 14, AMBER, false, 12);
        notice.setVisibility(View.GONE);
    }

    private TextView metric(LinearLayout parent, String name) {
        LinearLayout box = ui.column();
        ui.add(parent, box, 0, WRAP, 1, 0);
        ui.line(box, name, 12, SOFT, false, 0);
        return ui.line(box, "—", 15, WHITE, true, 3);
    }

    static String value(JSONObject obj, String key, String fallback) {
        if (obj == null || obj.isNull(key)) return fallback;
        String v = obj.optString(key, "").trim();
        return v.isEmpty() ? fallback : v;
    }

    static String time(String date) {
        try {
            return OffsetDateTime.parse(date).atZoneSameInstant(ZoneId.systemDefault())
                    .format(DateTimeFormatter.ofPattern("HH:mm:ss", Locale.ROOT));
        } catch (DateTimeParseException e) { return "시각 미확인"; }
    }

    static String stateLabel(String code) {
        switch (code) {
            case "PRINTING": return "출력 중";
            case "IDLE": return "출력 대기";
            case "COMPLETED": return "출력 완료";
            case "FAILED": return "출력 실패";
            case "CANCELED": return "출력 취소";
            case "PAUSED": return "일시 정지";
            default: return "상태 미확인";
        }
    }

    static String duration(int mins) {
        if (mins < 0) return "남은 시간  —";
        return (mins >= 60 ? mins / 60 + "시간 " : "") + mins % 60 + "분 남음";
    }

    private static String temp(JSONObject p, String key, boolean fresh) {
        String current = value(p, key + "_c", "—");
        String target = fresh ? value(p, key + "_target_c", "") : "";
        return current + (target.isEmpty() ? "" : " / " + target) + "°";
    }

    void update(JSONObject data) {
        JSONObject p = data.optJSONObject("print");
        JSONObject vision = data.optJSONObject("vision");
        boolean fresh = Boolean.TRUE.equals(p.opt("status_fresh"));
        String code = p.optString("job_state");
        job.setText(value(p, "job_name", "프린터 상태"));
        state.setText(fresh ? stateLabel(code) : "최근 관측값");
        int accent = !fresh || code.equals("PAUSED") ? AMBER : code.equals("FAILED") ? RED : MINT;
        state.setTextColor(accent);
        double pct = p.optDouble("progress_pct", -1);
        boolean hasPct = pct >= 0 && pct <= 100;
        percent.setText(hasPct ? value(p, "progress_pct", "") + "%" : "—");
        LinearLayout.LayoutParams size = (LinearLayout.LayoutParams) progress.getLayoutParams();
        size.weight = hasPct ? (float) pct / 100 : 0;
        progress.setLayoutParams(size);
        progress.setBackground(ui.round(accent, 5));
        remaining.setText(duration(fresh && ("PRINTING".equals(code) || "PAUSED".equals(code))
                ? p.optInt("remaining_min", -1) : -1));
        layer.setText(ui.getString(R.string.layers, value(p, "layer", "—"), value(p, "total_layers", "—")));
        String source;
        switch (p.optString("source")) {
            case "live-lan": source = "P1S 직접 수신"; break;
            case "replay": source = "재생"; break;
            case "mock": source = "모의 출력"; break;
            case "live": source = "수동 입력"; break;
            default: source = "출처 미확인";
        }
        receipt.setText(demo ? "모의 출력  ·  PLA Basic" : source + "  ·  "
                + (fresh ? "상태 수신 " : "마지막 수신 ") + time(p.optString("status_received_at")));
        receipt.setTextColor(fresh ? SOFT : AMBER);
        nozzle.setText(temp(p, "nozzle", fresh));
        bed.setText(temp(p, "bed", fresh));
        material.setText(fresh ? value(p.optJSONObject("filament"), "material", "—") : "—");
        String monitor;
        switch (vision.optString("state")) {
            case "monitoring": monitor = "감시 중"; break;
            case "analyzing": monitor = "판독 중"; break;
            case "disabled": monitor = "감시 꺼짐"; break;
            case "unavailable": monitor = "감시 불가"; break;
            default: monitor = "감시 대기";
        }
        visionState.setText(monitor);
        observation.setText(value(vision, "observation", "아직 판독 결과가 없어요."));
        recording.setText(value(vision, "recording", ""));
        recording.setVisibility(recording.length() == 0 ? View.GONE : View.VISIBLE);
        notice.setVisibility(View.GONE);
        JSONObject learning = vision.optJSONObject("learning");
        showLearning(learning);
        showHistory(vision.optJSONObject("notifications"));
        showAlert(vision.optJSONObject("alert"), learning);
    }

    private void showHistory(JSONObject info) {
        historyBox.setVisibility(info == null ? View.GONE : View.VISIBLE);
        historyBox.removeAllViews();
        if (info == null) return;
        ui.line(historyBox, "경고 발송 기록", 17, WHITE, true, 0);
        boolean set = info.optBoolean("configured");
        ui.line(historyBox, set ? "ntfy 설정됨 · 수락은 휴대폰 수신과 다를 수 있어요." : "ntfy가 설정되지 않았어요.", 13, SOFT, false, 6);
        org.json.JSONArray recent = info.optJSONArray("recent");
        if (!set || recent == null) return;
        if (info.optBoolean("unavailable") || recent.length() == 0)
            ui.line(historyBox, info.optBoolean("unavailable") ? "기록 확인 불가" : "최근 7일간 발송 기록이 없어요.", 14, WHITE, false, 8);
        for (int j=0; j<Math.min(recent.length(), 8); j++) {
            JSONObject r = recent.optJSONObject(j);
            if (r == null || r.optLong("at") <= 0 || r.optLong("at") >= 4102444800L) continue;
            String outcome = r.optString("result");
            String label = outcome.equals("accepted") ? "서비스 수락" : outcome.equals("rejected") ? "거절" :
                    outcome.equals("withdrawn") ? "발송 철회" : "수락 미확인";
            String stamp = java.time.Instant.ofEpochSecond(r.optLong("at")).atZone(ZoneId.systemDefault())
                    .format(DateTimeFormatter.ofPattern("M/d HH:mm:ss"));
            ui.line(historyBox, stamp + "  ·  " + r.optInt("slot") + "차  ·  " + label, 14, WHITE, false, 8);
        }
    }

    private void showLearning(JSONObject data) {
        learningBox.setVisibility(View.GONE);
        if (data == null) return;
        for (String key : new String[]{"normal", "loose_filament", "general", "normal_jobs", "loose_filament_jobs"}) {
            if (data.optInt(key, -1) < 0 || data.optInt(key) > 300) return;
        }
        normalCount.setText(ui.getString(R.string.photo_count, data.optInt("normal")));
        tangleCount.setText(ui.getString(R.string.photo_count, data.optInt("loose_filament")));
        generalCount.setText(ui.getString(R.string.photo_count, data.optInt("general")));
        boolean midnight = data.optBoolean("midnight");
        String when = midnight ? "아직 없음" : "확인 불가";
        if (!data.isNull("last_trained_at")) {
            try {
                when = OffsetDateTime.parse(data.optString("last_trained_at")).atZoneSameInstant(ZoneId.systemDefault())
                        .format(DateTimeFormatter.ofPattern("yyyy.MM.dd HH:mm", Locale.ROOT));
            } catch (DateTimeParseException invalid) { when = "시각 미확인"; }
        }
        lastTraining.setText(ui.getString(R.string.last_training, when));
        int normal = data.optInt("normal_jobs"), tangle = data.optInt("loose_filament_jobs");
        String plan = midnight ? "새 자료가 있으면 매일 00:00에 학습합니다.\n" : "";
        if (midnight && (normal < 2 || tangle < 2)) {
            plan += "서로 다른 출력이 각각 2건 필요해요. 정상 " + normal + "건 · 엉킴 " + tangle + "건\n";
        }
        trainingPlan.setText(ui.getString(R.string.training_plan, plan));
        learningBox.setVisibility(View.VISIBLE);
    }

    boolean canConfirmTangle(String id) { return !id.isEmpty() && id.equals(pendingIncident); }

    private void showAlert(JSONObject alert, JSONObject learning) {
        pendingIncident = "";
        alertBox.removeAllViews();
        alertBox.setVisibility(alert == null ? View.GONE : View.VISIBLE);
        if (alert == null) return;
        boolean reviewed = alert.optBoolean("reviewed_normal") || "normal".equals(alert.optString("example"));
        String id = alert.optString("id");
        ui.line(alertBox, reviewed ? "정상으로 기록됨" : value(alert, "title", "출력 확인 필요"), 17, AMBER, true, 0);
        ui.line(alertBox, value(alert, "detail", "경고 당시 장면을 확인하세요."), 14, WHITE, false, 6);
        String extra = value(alert, "notice", "");
        if (!extra.isEmpty()) ui.line(alertBox, extra, 13, AMBER, false, 7);
        if (!demo && id.matches(MonitorApi.INCIDENT)) {
            String stamp = time(alert.optString("received_at"));
            boolean saved = learning != null && learning.optBoolean("tangle_saved");
            boolean pending = !reviewed && !saved && "pending".equals(alert.optString("example"));
            if (pending) pendingIncident = id;
            if (saved) ui.line(alertBox, "실제 엉킴으로 저장됨 · 감시는 계속됩니다", 14, MINT, true, 6);
            ui.button(alertBox, "경고 사진 보기  ·  " + stamp, false,
                    () -> ui.inspectAlert(id, stamp, reviewed, pending, learning != null));
        }
    }

    boolean hasFrame(String id) { return frame != null && id.equals(frameId); }

    boolean alreadyReceived(String id, String stamp) { return id.equals(frameId) && stamp.equals(receivedAt); }

    void setFrame(String id, Bitmap image, String stamp) {
        frame = image;
        frameId = id;
        receivedAt = stamp;
        camera.setImageBitmap(image);
        placeholder.setVisibility(View.GONE);
        cameraState.setText(ui.getString(R.string.picture_time, time(stamp)));
        cameraState.setTextColor(MINT);
    }

    void clearFrame(String reason) {
        frame = null;
        // Keep only the receipt and hash so an expired server snapshot cannot revive the image.
        camera.setImageDrawable(null);
        placeholder.setVisibility(View.VISIBLE);
        placeholder.setText(reason);
        cameraState.setText("수신 대기");
        cameraState.setTextColor(SOFT);
    }

    void disconnected(String reason) {
        pendingIncident = "";
        historyBox.setVisibility(View.GONE);
        learningBox.setVisibility(View.GONE);
        clearFrame("새 사진 대기 중");
        state.setText("연결 확인");
        state.setTextColor(AMBER);
        remaining.setText(duration(-1));
        visionState.setText("수신 중단");
        receipt.setText("연결 중단  ·  마지막 관측값");
        receipt.setTextColor(AMBER);
        material.setText("—");
        observation.setText(reason);
        recording.setVisibility(View.GONE);
        alertBox.setVisibility(View.GONE);
        notice.setText("연결을 다시 시도하고 있어요.");
        notice.setVisibility(View.VISIBLE);
    }
}
