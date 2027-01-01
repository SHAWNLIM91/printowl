package dev.printowl.monitor;

import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.function.Consumer;

import static dev.printowl.monitor.PrintScreen.value;

public final class MainActivity extends Ui {
    static final String LIVE = "print", MORE = "more", SETTINGS = "settings";
    private static final int FRAME_TTL_MS = 8000;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService network = Executors.newFixedThreadPool(3);
    private final List<Future<?>> tasks = new ArrayList<>();
    private int generation;
    private boolean active, saving;
    private SharedPreferences prefs;
    private JSONObject demo;
    private JSONObject directory;
    private TextView chooser;
    private PrintScreen live;
    private String screen = LIVE;
    private AlertDialog dialog;
    private EditText address;
    private String draft;
    private String month = "";
    private int page = 1;
    private MonitorApi api;
    private static final int PICK_PHOTO = 10;
    private MonitorApi selectingPhoto;
    private int galleryPage;
    private final Runnable expire = () -> live.clearFrame("최근 사진이 만료됐어요.");
    private final Runnable statusExpired = () -> live.disconnected("새 상태를 기다리고 있어요.");

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("printowl", MODE_PRIVATE);
        if (state != null) screen = state.getString("screen", LIVE);
        try {
            if (prefs.contains("origin")) api = new MonitorApi(prefs.getString("origin", ""),
                    prefs.getString("printer", "main"));
        } catch (IllegalArgumentException invalid) {
            prefs.edit().clear().apply();
        }
        try (InputStream in = getAssets().open("demo.json")) {
            demo = new JSONObject(new String(MonitorApi.read(in, 65536), StandardCharsets.UTF_8));
        } catch (Exception brokenAsset) {
            throw new IllegalStateException("모의 자료를 읽을 수 없습니다.", brokenAsset);
        }
        buildShell();
        chooser = label("", 14, MINT, true);
        chooser.setGravity(Gravity.CENTER);
        chooser.setMinHeight(dp(48));
        chooser.setMaxWidth(dp(152));
        chooser.setMaxLines(1);
        chooser.setEllipsize(TextUtils.TruncateAt.END);
        pad(chooser, 13, 6);
        clickable(chooser, GREEN, 16, () -> {
            if (api == null) open(SETTINGS);
            else loadPrinters(true);
        });
        add(header, chooser, WRAP, WRAP, 0, 0);
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            setRecentsScreenshotEnabled(false);
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::back);
        }
    }

    private void back() {
        if (LIVE.equals(screen)) finish();
        else open(LIVE);
    }

    // API 26–32 only. Newer versions use the platform dispatcher registered above.
    @android.annotation.SuppressLint("GestureBackNavigation")
    @Override public void onBackPressed() { back(); }

    @Override protected void onStart() {
        super.onStart();
        active = true;
        if (api == null && screen.equals("failures")) screen = LIVE;
        open(screen);
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putString("screen", screen);
        super.onSaveInstanceState(state);
    }

    @Override protected void onStop() {
        active = false;
        if (address != null) draft = address.getText().toString();
        clearPage();
        super.onStop();
    }

    @Override protected void onDestroy() {
        network.shutdownNow();
        super.onDestroy();
    }

    private void clearPage() {
        generation++;
        main.removeCallbacksAndMessages(null);
        for (Future<?> task : tasks) task.cancel(true);
        tasks.clear();
        if (dialog != null) dialog.dismiss();
        dialog = null;
        live = null;
        address = null;
        body.removeAllViews();
        navigation.removeAllViews();
        chooser.setEnabled(true);
    }

    /** Results from previous screens, printers or foreground sessions cannot update a new view. */
    private <T> void runRead(Callable<T> work, Consumer<T> ok, Consumer<Exception> failed) {
        final int ticket = generation;
        tasks.removeIf(Future::isDone);
        tasks.add(network.submit(() -> {
            try {
                T result = work.call();
                main.post(() -> { if (active && ticket == generation) ok.accept(result); });
            } catch (Exception error) {
                main.post(() -> { if (active && ticket == generation) failed.accept(error); });
            }
        }));
    }

    void show(AlertDialog.Builder builder) {
        if (dialog != null) dialog.dismiss();
        dialog = builder.show();
    }

    void open(String section) {
        if (address != null) getSystemService(InputMethodManager.class)
                .hideSoftInputFromWindow(address.getWindowToken(), 0);
        if (!section.equals(SETTINGS)) draft = null;
        clearPage();
        screen = section;
        if (!section.equals("failures")) galleryPage = 0;
        if (!"jobs".equals(section)) { page = 1; month = ""; }
        scroller.scrollTo(0, 0);
        navItem("출력", R.drawable.ic_print, LIVE.equals(section), () -> open(LIVE));
        navItem("대시보드", R.drawable.ic_dashboard, "dashboard".equals(section), () -> open("dashboard"));
        navItem("점검", R.drawable.ic_preflight, "preflight".equals(section), () -> open("preflight"));
        navItem("작업 기록", R.drawable.ic_jobs, "jobs".equals(section), () -> open("jobs"));
        navItem("더보기", R.drawable.ic_more, MORE.equals(section) || section.equals("materials")
                || section.equals("maintenance") || section.equals("failures") || SETTINGS.equals(section), () -> open(MORE));
        refreshChooser();
        if (api == null && !SETTINGS.equals(section)) {
            TextView banner = line(body, "데모  ·  모의 데이터로 둘러보고 있어요", 13, AMBER, true, 4);
            banner.setGravity(Gravity.CENTER);
            pad(banner, 4, 6);
            banner.setBackground(round(0xff302a23, 12));
        }
        switch (section) {
            case LIVE:
                live = new PrintScreen(this, api == null);
                if (api == null) live.update(demo);
                else {
                    if (directory == null) loadPrinters(false);
                    poll();
                }
                break;
            case SETTINGS: settings(); break;
            case MORE: more(); break;
            case "failures": gallery(); break;
            default: records(section);
        }
    }

    private void poll() {
        MonitorApi client = api;
        long start = SystemClock.uptimeMillis();
        runRead(client::status, data -> {
            main.removeCallbacks(statusExpired);
            if (SystemClock.uptimeMillis() - start > FRAME_TTL_MS) {
                live.disconnected("응답 지연");
                schedule();
                return;
            }
            live.update(data);
            main.postAtTime(statusExpired, start + 12000);
            JSONObject camera = data.optJSONObject("print").optJSONObject("camera");
            String id = MonitorApi.frameId(camera);
            if (id.isEmpty()) {
                main.removeCallbacks(expire);
                live.clearFrame(value(camera, "status_label", "카메라 수신 대기 중"));
                schedule();
            } else if (live.alreadyReceived(id, camera.optString("received_at"))) {
                schedule();
            } else {
                runRead(() -> client.frame(id), photo -> {
                    if (SystemClock.uptimeMillis() - start < FRAME_TTL_MS) {
                        live.setFrame(id, photo, camera.optString("received_at"));
                        main.removeCallbacks(expire);
                        main.postAtTime(expire, start + FRAME_TTL_MS);
                    }
                    schedule();
                }, error -> {
                    // A frame may have changed between the snapshot and JPEG requests.
                    if (!(error instanceof MonitorApi.Status) || ((MonitorApi.Status) error).code != 404)
                        live.clearFrame("새 사진을 기다리고 있어요.");
                    schedule();
                });
            }
        }, error -> {
            main.removeCallbacks(expire);
            main.removeCallbacks(statusExpired);
            live.disconnected(problem(error));
            schedule();
        });
    }

    private void schedule() { main.postDelayed(this::poll, 2200); }

    static String problem(Exception e) {
        if (e instanceof MonitorApi.Status) {
            switch (((MonitorApi.Status) e).code) {
                case 403: return "Tailscale의 서버 소유자 계정을 확인하세요.";
                case 404: return "요청한 장비나 자료를 찾을 수 없어요.";
                case 409: return "이미 변경된 자료예요. 최신 상태를 확인하세요.";
                case 405: return "이 서버에서는 해당 기능을 사용할 수 없어요.";
                case 400: return "입력한 항목을 확인하세요.";
            }
        }
        return "서버 주소와 Tailscale 연결을 확인하세요.";
    }

    private String printerName() {
        if (api == null) return "데모 P1S";
        JSONArray printers = directory == null ? null : directory.optJSONArray("printers");
        if (printers != null) for (int i = 0; i < printers.length(); i++) {
            JSONObject d = printers.optJSONObject(i);
            if (api.printer.equals(d.optString("id"))) return value(d, "name", "P1S");
        }
        return api.printer.equals("main") ? "기본 프린터" : "프린터 선택";
    }

    private void refreshChooser() {
        chooser.setText(api == null ? "서버 연결  ›" : printerName() + "  ▾");
    }

    private void loadPrinters(boolean choose) {
        MonitorApi client = api;
        chooser.setEnabled(false);
        runRead(client::connect, data -> {
            chooser.setEnabled(true);
            directory = data;
            refreshChooser();
            if (!choose) return;
            JSONArray devices = data.optJSONArray("printers");
            String[] names = new String[devices.length()];
            for (int i = 0; i < devices.length(); i++) {
                JSONObject d = devices.optJSONObject(i);
                names[i] = (d.optBoolean("alert") ? "경고 · " : "") + value(d, "name", "P1S")
                        + "  ·  " + PrintScreen.stateLabel(d.optString("state"));
            }
            show(new AlertDialog.Builder(this).setTitle("프린터 선택").setItems(names, (dlg, i) -> {
                api = new MonitorApi(client.origin, devices.optJSONObject(i).optString("id"));
                endWatch();
                prefs.edit().putString("printer", api.printer).apply();
                open(LIVE);
            }).setNeutralButton("서버 설정", (d, i) -> open(SETTINGS)));
        }, e -> {
            chooser.setEnabled(true);
            if (choose) message(problem(e));
        });
    }

    private void more() {
        line(body, "더보기", 24, WHITE, true, 10);
        String[][] items = {{"materials", "필라멘트", "스풀과 잔량"}, {"maintenance", "정비", "사용 시간과 정비 이력"},
                {SETTINGS, "설정", "서버 연결과 잠금 화면 알림"}};
        for (String[] item : items) {
            LinearLayout card = card();
            LinearLayout r = row(card, 0);
            lead(r, item[1], 18, WHITE);
            r.addView(label("›", 22, MINT, false));
            line(card, item[2], 14, SOFT, false, 4);
            clickable(card, PANEL, 20, () -> open(item[0]));
        }
        if (api != null) button(body, "실패 사례 보기 · 등록", false, () -> open("failures"));
        line(body, "printowl  ·  Android 0.5.8  ·  GPLv3", 13, SOFT, false, 22);
    }

    private void settings() {
        line(body, "설정", 24, WHITE, true, 10);
        LinearLayout box = card();
        line(box, "서버 연결", 18, WHITE, true, 0);
        line(box, "휴대폰에서 Tailscale을 켜고 맥북이나 iPhone에서 쓰는 printowl HTTPS 주소를 입력하세요.",
                14, SOFT, false, 7);
        address = input(box, "https://기기명.네트워크.ts.net", InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_VARIATION_URI | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        address.setText(draft != null ? draft : api == null ? "" : api.origin);
        TextView result = line(box, api == null ? "현재 데모 모드" : "저장된 서버  ·  " + printerName(),
                13, SOFT, false, 8);
        TextView connect = button(box, "연결 확인 후 저장", true, () -> {});
        connect.setOnClickListener(v -> {
            final MonitorApi candidate;
            try { candidate = new MonitorApi(address.getText().toString(), "main"); }
            catch (IllegalArgumentException e) {
                result.setTextColor(AMBER);
                result.setText(R.string.address_error);
                return;
            }
            address.setEnabled(false);
            connect.setEnabled(false);
            result.setTextColor(SOFT);
            result.setText("서버와 출력 상태를 확인하고 있어요…");
            runRead(() -> {
                JSONObject info = candidate.connect();
                candidate.status();
                return info;
            }, info -> {
                endWatch();
                api = candidate;
                directory = info;
                prefs.edit().putString("origin", api.origin).putString("printer", "main").apply();
                message("printowl " + info.optString("version") + " 연결 완료");
                open(LIVE);
            }, e -> {
                address.setEnabled(true);
                connect.setEnabled(true);
                result.setTextColor(AMBER);
                result.setText(getString(R.string.address_not_saved, problem(e)));
            });
        });
        if (api == null) button(box, "데모로 돌아가기", false, () -> open(LIVE));
        else button(box, "저장한 주소 지우기", false, () -> show(new AlertDialog.Builder(this)
                .setTitle("이 휴대폰에서 주소를 지울까요?").setMessage("프린터와 서버 기록은 그대로 유지돼요.")
                .setNegativeButton("취소", null).setPositiveButton("지우기", (d,i) -> {
                    endWatch();
                    prefs.edit().clear().apply();
                    api = null;
                    directory = null;
                    open(LIVE);
                })));
        LinearLayout notifications = card();
        line(notifications, "잠금 화면 알림", 17, WHITE, true, 0);
        line(notifications, "장시간은 ntfy 구독을 권장해요. 직접 알림과 함께 쓰면 두 번 울릴 수 있어요.", 14, SOFT, false, 7);
        if (api != null) {
            MonitorApi client = api;
            TextView status = line(notifications, "ntfy 서버 설정 확인 중…", 14, SOFT, false, 12);
            runRead(client::ntfyConfigured, set -> status.setText(set ?
                    "ntfy 설정됨 · 이 휴대폰의 구독은 ntfy 앱에서 확인하세요." : "서버의 ntfy 설정이 꺼져 있어요."),
                    e -> status.setText(R.string.no_ntfy));
            button(notifications, "ntfy 구독 안내", false, () -> show(new AlertDialog.Builder(this)
                    .setTitle("ntfy에서 구독하기")
                    .setMessage("개인 브라우저로 열리는 한 줄을 복사해 ntfy 앱의 + → 주제 이름에 붙여 넣으세요. 서버는 ntfy.sh입니다. 알림을 허용하고 주제 이름은 공유하지 마세요.")
                    .setNegativeButton("취소", null).setPositiveButton("주제 열기", (d,i) -> {
                        try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(client.origin + "/setup/ntfy"))); }
                        catch (ActivityNotFoundException e) { message("웹 브라우저를 찾을 수 없어요."); }
                    })));
            button(notifications, "ntfy 시험 알림", false, () -> show(new AlertDialog.Builder(this)
                    .setTitle("시험 알림을 보낼까요?").setMessage("이 주제를 구독한 모든 기기로 한 번 발송합니다.")
                    .setNegativeButton("취소", null).setPositiveButton("발송", (d,i) -> runRead(client::testNtfy,
                        ok -> status.setText(ok ? "서비스 수락 · ntfy에서 실제 수신을 확인하세요." : "서비스 수락 미확인"),
                        e -> status.setText("시험 결과를 확인할 수 없어요.")))));
            line(notifications, "직접 알림은 2시간 동안 약 12초마다 상태만 조회해요. 연결과 배터리 절전 설정에 따라 늦어질 수 있어요.",
                    13, SOFT, false, 14);
            button(notifications, AlertService.running ? "직접 알림 종료" : "직접 알림 시작 · 2시간", true, () -> {
                if (AlertService.running) {
                    endWatch();
                    main.postDelayed(() -> { if (active && screen.equals(SETTINGS)) open(SETTINGS); }, 500);
                } else startWatch();
            });
        }
        if (api != null) button(notifications, "브라우저에서 서버 웹앱 열기", false, () -> {
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(api.origin + "/app/"))); }
            catch (ActivityNotFoundException e) { message("웹 브라우저를 찾을 수 없어요."); }
        });
        line(body, "프린터 제어 기능은 없어요. 서버 주소와 선택한 프린터만 휴대폰에 저장합니다.", 13, SOFT, false, 16);
    }

    private void endWatch() {
        if (AlertService.running) stopService(new Intent(this, AlertService.class));
    }

    private void startWatch() {
        if (!active || api == null || !screen.equals(SETTINGS)) return;
        android.app.NotificationManager m = getSystemService(android.app.NotificationManager.class);
        AlertService.channels(m);
        if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 58);
            return;
        }
        if (!AlertService.enabled(m)) { message("휴대폰 설정에서 printowl 출력 경고를 허용하세요."); return; }
        try {
            startForegroundService(new Intent(this, AlertService.class).setAction("start"));
            main.postDelayed(() -> {
                if (!active || !screen.equals(SETTINGS)) return;
                open(SETTINGS);
                if (!AlertService.running) message("직접 알림을 시작할 수 없어요. ntfy 구독을 확인하세요.");
            }, 650);
        } catch (RuntimeException error) { message("직접 알림을 시작할 수 없어요."); }
    }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        super.onRequestPermissionsResult(request, names, results);
        if (request == 58 && results.length == 1 && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED)
            startWatch();
        else if (request == 58) message("알림 권한을 허용하면 직접 알림을 켤 수 있어요.");
    }

    private void records(String section) {
        String title;
        switch (section) {
            case "preflight": title = "출력 전 점검"; break;
            case "jobs": title = "작업 기록"; break;
            case "materials": title = "필라멘트"; break;
            case "maintenance": title = "정비"; break;
            default: title = "대시보드";
        }
        LinearLayout top = row(body, 8);
        lead(top, title, 24, WHITE);
        if (api == null) {
            renderCards(section, demo.optJSONObject(section));
            return;
        }
        TextView refresh = label("새로고침", 14, MINT, true);
        clickable(refresh, SUBTLE, 12, () -> open(section));
        refresh.setMinHeight(dp(48));
        refresh.setGravity(Gravity.CENTER);
        pad(refresh, 12, 6);
        top.addView(refresh);
        TextView status = line(body, "기록을 불러오는 중…", 14, SOFT, false, 9);
        MonitorApi client = api;
        String filter = month;
        int requested = page;
        runRead(() -> client.view(section, filter, requested), data -> {
            status.setText(getString(R.string.read_time, java.time.LocalTime.now()
                    .format(java.time.format.DateTimeFormatter.ofPattern("HH:mm:ss"))));
            renderCards(section, data);
        }, error -> {
            status.setTextColor(AMBER);
            status.setText(problem(error));
        });
    }

    private void renderCards(String section, JSONObject data) {
        boolean spool = section.equals("materials");
        if (api != null && (spool || section.equals("maintenance"))) {
            button(body, spool ? "＋ 스풀 등록" : "＋ 정비 기록", true, () -> entry(spool));
        }
        if (section.equals("jobs")) jobsFilter(data);
        JSONArray cards = data.optJSONArray("cards");
        if (cards == null || cards.length() == 0) {
            line(body, "표시할 기록이 없어요.", 15, SOFT, false, 18);
            return;
        }
        for (int i = 0; i < Math.min(cards.length(), 30); i++) {
            JSONObject c = cards.optJSONObject(i);
            if (c == null) continue;
            LinearLayout box = card();
            LinearLayout title = row(box, 0);
            lead(title, value(c, "title", "기록"), 17, WHITE);
            if (!c.isNull("status")) {
                String tone = c.optString("tone");
                int color = "bad".equals(tone) ? RED : "warn".equals(tone) ? AMBER : MINT;
                TextView tag = chip(title, c.optString("status"));
                tag.setTextColor(color);
                if (color != MINT) tag.setBackground(round(0xff3c3025, 12));
            }
            JSONArray rows = c.optJSONArray("rows");
            if (rows != null) for (int j = 0; j < Math.min(30, rows.length()); j++) {
                JSONObject item = rows.optJSONObject(j);
                if (item == null) continue;
                LinearLayout pair = row(box, 10);
                add(pair, label(item.optString("label"), 14, SOFT, false), 0, WRAP, 0.4f, 0);
                TextView val = label(item.optString("value"), 14, WHITE, false);
                val.setGravity(Gravity.END);
                add(pair, val, 0, WRAP, 0.6f, 0);
            }
            JSONArray notes = c.optJSONArray("notes");
            if (notes != null) for (int j = 0; j < Math.min(8, notes.length()); j++)
                line(box, notes.optString(j), 14, SOFT, false, 9);
        }
    }

    private void jobsFilter(JSONObject data) {
        JSONArray months = data.optJSONArray("months");
        if (months == null || months.length() == 0) return;
        month = value(data, "selected_month", "");
        if (!month.matches(MonitorApi.MONTH)) return;
        page = Math.max(1, data.optInt("page", 1));
        int pages = Math.max(1, data.optInt("page_count", 1));
        ArrayList<String> choices = new ArrayList<>();
        for (int i = 0; i < months.length(); i++)
            if (months.optString(i).matches(MonitorApi.MONTH)) choices.add(months.optString(i));
        String[] names = choices.toArray(new String[0]);
        for (int i = 0; i < names.length; i++) if ("undated".equals(names[i])) names[i] = "날짜 미확인";
        String title = (month.equals("undated") ? "날짜 미확인" : month) + "   ·   " + page + " / " + pages + "   ▾";
        button(body, title, false, () -> show(new AlertDialog.Builder(this).setTitle("조회할 월")
                .setItems(names, (dlg, i) -> {
                    month = choices.get(i);
                    page = 1;
                    open("jobs");
                })));
        if (page > 1) button(body, "이전 페이지", false, () -> { page--; open("jobs"); });
        if (page < pages) button(body, "다음 페이지", false, () -> { page++; open("jobs"); });
    }

    private void entry(boolean spool) {
        MonitorApi client = api;
        LinearLayout fields = column();
        pad(fields, 20, 6);
        EditText first = input(fields, spool ? "재질  ·  PLA" : "부품  ·  노즐", InputType.TYPE_CLASS_TEXT);
        EditText second = input(fields, spool ? "제품명" : "작업일  ·  YYYY-MM-DD", InputType.TYPE_CLASS_TEXT);
        EditText third = input(fields, spool ? "잔량 (g)" : "메모", spool
                ? InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL : InputType.TYPE_CLASS_TEXT);
        String[] kinds = {"점검", "청소", "교체", "조정", "고장 대응"};
        android.widget.Spinner spinner = new android.widget.Spinner(this);
        if (!spool) {
            second.setText(java.time.LocalDate.now().toString());
            spinner.setAdapter(new android.widget.ArrayAdapter<>(this,
                    android.R.layout.simple_spinner_dropdown_item, kinds));
            add(fields, spinner, FILL, dp(48), 0, 8);
        }
        android.widget.ScrollView form = new android.widget.ScrollView(this);
        form.addView(fields);
        show(new AlertDialog.Builder(this).setTitle(printerName() + (spool ? " · 스풀 등록" : " · 정비 기록"))
                .setView(form).setNegativeButton("취소", null).setPositiveButton("서버에 저장", null));
        AlertDialog editor = dialog;
        editor.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String a = first.getText().toString().trim();
            String b = second.getText().toString().trim();
            String c = third.getText().toString().trim();
            if (a.isEmpty()) { first.setError("필수 항목이에요."); return; }
            if (a.length() > 120 || b.length() > 120) { message("120자 이내로 입력하세요."); return; }
            try {
                JSONObject values = new JSONObject();
                if (spool) {
                    values.put("material", a).put("product", b);
                    if (!c.isEmpty()) {
                        double grams = Double.parseDouble(c);
                        if (!Double.isFinite(grams) || grams < 0) throw new IllegalArgumentException();
                        values.put("remaining_g", grams);
                    }
                } else {
                    values.put("part", a).put("performed_on", java.time.LocalDate.parse(b).toString())
                            .put("note", c).put("kind", kinds[spinner.getSelectedItemPosition()]);
                }
                editor.dismiss();
                write(() -> {
                    client.register(spool, values);
                    return "등록했어요.";
                });
            } catch (Exception invalid) {
                if (spool) third.setError("잔량을 확인하세요.");
                else second.setError("날짜를 확인하세요.");
            }
        });
    }

    private void gallery() {
        MonitorApi client = api;
        int requested = galleryPage;
        line(body, "실패 사례", 24, WHITE, true, 10);
        line(body, printerName() + "에 저장된 비교용 사진입니다.", 14, SOFT, false, 6);
        button(body, "휴대폰에서 사진 선택", false, () -> {
            Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("image/*").putExtra(Intent.EXTRA_LOCAL_ONLY, true);
            selectingPhoto = client;
            try { startActivityForResult(pick, PICK_PHOTO); }
            catch (ActivityNotFoundException e) { selectingPhoto = null; message("사진을 선택할 수 없어요."); }
        });
        TextView status = line(body, "사진 조회 중…", 14, SOFT, false, 12);
        runRead(() -> client.gallery(requested), data -> {
            status.setText(data.count == 0 ? "저장된 사진이 없어요." : "총 " + data.count + "장   ·   "
                    + (requested + 1) + " / " + ((data.count + 3) / 4));
            for (int i = 0; i < data.pictures.length; i++) {
                LinearLayout box = card();
                String stamp;
                try {
                    stamp = java.time.OffsetDateTime.parse(data.dates[i]).atZoneSameInstant(java.time.ZoneId.systemDefault())
                            .format(java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
                } catch (java.time.format.DateTimeParseException e) { stamp = "시각 미확인"; }
                add(box, preview(data.pictures[i]), FILL, WRAP, 0, 0);
                line(box, "등록  " + stamp, 13, SOFT, false, 9);
            }
            if (requested > 0) button(body, "이전 사진", false, () -> { galleryPage--; open("failures"); });
            if ((requested + 1) * 4 < data.count)
                button(body, "다음 사진", false, () -> { galleryPage++; open("failures"); });
        }, error -> status.setText(problem(error)));
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != PICK_PHOTO) return;
        MonitorApi client = selectingPhoto;
        selectingPhoto = null;
        if (result != RESULT_OK || client == null || client != api || !screen.equals("failures")
                || data == null || data.getData() == null || !"content".equals(data.getData().getScheme())) return;
        Uri local = data.getData();
        runRead(() -> {
            try (InputStream in = getContentResolver().openInputStream(local)) {
                return MonitorApi.photo(in);
            }
        }, picture -> confirmFailure(client, picture), e -> message("사진을 읽을 수 없어요. 12 MB 이하의 사진을 선택하세요."));
    }

    private ImageView preview(Bitmap photo) {
        ImageView image = new ImageView(this);
        image.setAdjustViewBounds(true);
        image.setMaxHeight(dp(320));
        image.setImageBitmap(photo);
        return image;
    }

    void inspectFrame(Bitmap frame, CharSequence when) {
        MonitorApi client = api;
        show(new AlertDialog.Builder(this).setTitle("카메라 사진  ·  " + when)
                .setMessage("선택한 시점의 사진입니다.").setView(preview(frame))
                .setNegativeButton("닫기", null).setPositiveButton("실패 사례 등록", (d, i) ->
                        confirmFailure(client, frame)));
    }

    private void confirmFailure(MonitorApi client, Bitmap photo) {
        show(new AlertDialog.Builder(this).setTitle("실패 사례로 저장할까요?")
                .setMessage(printerName() + "의 비교 자료로 이 사진 한 장을 연결된 서버에 저장합니다.")
                .setView(preview(photo)).setNegativeButton("취소", null)
                .setPositiveButton("저장", (dlg, which) -> {
                    galleryPage = 0;
                    write(() -> client.failure(photo) ? "실패 사례를 저장했어요." : "이미 저장된 사진이에요.");
                }));
    }

    private boolean hasArchive() {
        JSONArray capabilities = directory == null ? null : directory.optJSONArray("capabilities");
        if (capabilities != null) for (int n = 0; n < capabilities.length(); n++)
            if ("vision_archive".equals(capabilities.optString(n))) return true;
        return false;
    }

    void inspectAlert(String id, String stamp, boolean reviewed, boolean pending, boolean summaryAvailable) {
        MonitorApi client = api;
        show(new AlertDialog.Builder(this).setTitle("경고 당시 사진  ·  " + stamp)
                .setMessage("사진을 확인하고 있어요…").setNegativeButton("닫기", null));
        AlertDialog loading = dialog;
        runRead(() -> client.evidence(id), photo -> {
            if (!loading.isShowing()) return;
            AlertDialog.Builder details = new AlertDialog.Builder(this).setTitle("경고 당시 사진  ·  " + stamp)
                    .setView(preview(photo)).setNegativeButton("닫기", null);
            if (!reviewed && pending && (summaryAvailable || hasArchive())) {
                details.setNeutralButton("실제 엉킴", (d, i) ->
                    show(new AlertDialog.Builder(this).setTitle("실제 엉킴으로 표시할까요?")
                            .setMessage("경고 당시 사진을 엉킴 학습용으로 저장합니다. 감시와 알림은 계속됩니다.")
                            .setView(preview(photo)).setNegativeButton("취소", null)
                            .setPositiveButton("엉킴 확인", (dlg, which) -> {
                                if (client != api || live == null || !live.canConfirmTangle(id)) {
                                    message("경고가 변경됐어요. 최신 사진을 확인하세요.");
                                    return;
                                }
                                write(() -> {
                                    client.confirmTangle(id);
                                    return "실제 엉킴으로 저장했어요.";
                                });
                            })));
            }
            if (!reviewed) details.setPositiveButton("정상으로 기록", (d,i) ->
                    show(new AlertDialog.Builder(this).setTitle("정상 출력으로 확인했나요?")
                            .setMessage("이 경고의 반복 알림과 대기 중인 자동 일시정지가 중단될 수 있어요. 서버에 정상 사례로 기록합니다.")
                            .setView(preview(photo)).setNegativeButton("취소", null)
                            .setPositiveButton("정상 확인", (dlg, which) -> write(() -> {
                                client.markNormal(id);
                                return "정상으로 기록했어요.";
                            }))));
            show(details);
        }, error -> {
            if (loading.isShowing()) loading.setMessage("경고 사진을 불러올 수 없어요. " + problem(error));
        });
    }

    /** One user-confirmed submission. Never queue a retry after a lost response. */
    private void write(Callable<String> submit) {
        if (saving) { message("저장 중이에요."); return; }
        saving = true;
        int ticket = generation;
        network.execute(() -> {
            String receipt;
            boolean success;
            try { receipt = submit.call(); success = true; }
            catch (Exception e) { receipt = problem(e) + " 저장 여부를 서버에서 확인하세요."; success = false; }
            final String text = receipt;
            final boolean saved = success;
            main.post(() -> {
                saving = false;
                if (active && generation == ticket) {
                    message(text);
                    if (saved) open(screen);
                }
            });
        });
    }
}
