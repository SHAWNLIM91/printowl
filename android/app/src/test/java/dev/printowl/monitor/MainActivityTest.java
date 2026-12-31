package dev.printowl.monitor;

import static org.junit.Assert.*;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.annotation.LooperMode;

import java.io.File;
import java.io.FileOutputStream;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "ko-rKR-w390dp-h844dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
public class MainActivityTest {
    ActivityController<MainActivity> session;
    MainActivity ui;

    @Before public void start() {
        session = Robolectric.buildActivity(MainActivity.class).setup();
        ui = session.get();
    }

    @After public void stop() { session.pause().stop().destroy(); }

    private View find(View v, String text) {
        if (v instanceof TextView && text.contentEquals(((TextView) v).getText())) return v;
        if (v instanceof EditText && "address".equals(text)) return v;
        if (v instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) v;
            for (int i = 0; i < group.getChildCount(); i++) {
                View hit = find(group.getChildAt(i), text);
                if (hit != null) return hit;
            }
        }
        return null;
    }

    private View shown(String label) {
        View result = find(ui.root, label);
        assertNotNull(label, result);
        return result;
    }

    private void tap(String label) {
        View item = shown(label);
        while (!item.isClickable()) item = (View) item.getParent();
        assertTrue(item.performClick());
    }

    private void draw(String label, int width, int height) throws Exception {
        View v = ui.root;
        int w = ui.dp(width), h = ui.dp(height);
        v.measure(View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY));
        v.layout(0, 0, w, h);
        Bitmap screen = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        v.draw(new Canvas(screen));
        assertTrue(ui.navigation.getBottom() <= h);
        assertTrue(ui.navigation.getTop() > h / 2);
        assertEquals(5, ui.navigation.getChildCount());
        String dir = System.getProperty("printowl.preview", "");
        if (!dir.isEmpty()) try (FileOutputStream stream = new FileOutputStream(new File(dir, label + ".png"))) {
            assertTrue(screen.compress(Bitmap.CompressFormat.PNG, 100, stream));
        }
    }

    @Test public void sevenDestinationsAndOfflineDemo() throws Exception {
        shown("데모  ·  모의 데이터로 둘러보고 있어요");
        shown("68%");
        shown("47분 남음");
        draw("print", 390, 844);
        tap("대시보드");
        shown("Bambu Lab P1S");
        draw("dashboard", 390, 844);
        tap("점검");
        shown("microSD");
        draw("preflight", 390, 844);
        tap("작업 기록");
        shown("Cable Clip × 4");
        draw("jobs", 390, 844);
        tap("더보기");
        tap("필라멘트");
        shown("620 g");
        assertNull(find(ui.body, "＋ 스풀 등록"));
        tap("더보기");
        tap("정비");
        shown("노즐 청소");
        tap("더보기");
        tap("설정");
        shown("현재 데모 모드");
        draw("settings", 390, 844);
        tap("데모로 돌아가기");
        shown("Hexagon Planter");
        draw("compact", 320, 640);
    }

    @Test public void learningCardAndPendingEvidenceFollowSelectedIncident() throws Exception {
        ui.body.removeAllViews();
        PrintScreen screen = new PrintScreen(ui, false);
        String id = "vision-loose-1234567890abcdef12345678";
        JSONObject learning = new JSONObject().put("normal", 14).put("loose_filament", 2).put("general", 1)
                .put("normal_jobs", 3).put("loose_filament_jobs", 1).put("midnight", true);
        JSONObject vision = new JSONObject().put("learning", learning)
                .put("alert", new JSONObject().put("id", id).put("example", "pending"));
        JSONObject data = new JSONObject().put("print", new JSONObject().put("status_fresh", true))
                .put("vision", vision);
        screen.update(data);
        assertTrue(screen.canConfirmTangle(id));
        shown("14장"); shown("2장"); shown("1장");
        assertTrue(screen.lastTraining.getText().toString().contains("아직 없음"));
        assertTrue(screen.trainingPlan.getText().toString().contains("00:00"));
        learning.put("tangle_saved", true).put("last_trained_at", "2026-12-29T15:14:13+00:00");
        screen.update(data);
        assertFalse(screen.canConfirmTangle(id));
        shown("실제 엉킴으로 저장됨 · 감시는 계속됩니다");
        assertTrue(screen.lastTraining.getText().toString().contains("2026."));
        draw("learning", 320, 640);
        vision.remove("learning");
        screen.update(data);
        assertEquals(View.GONE, screen.learningBox.getVisibility());
        screen.disconnected("offline");
        assertFalse(screen.canConfirmTangle(id));
    }

    @Test public void rejectsUnsafeAddressBeforeSave() {
        tap("서버 연결  ›");
        ((EditText) shown("address")).setText("http://example.org");
        tap("연결 확인 후 저장");
        shown("https://기기명.네트워크.ts.net 형식으로 입력하세요. 포트는 443 또는 8443만 지원해요.");
        assertTrue(ui.getSharedPreferences("printowl", 0).getAll().isEmpty());
    }

    @Test public void staleDataDoesNotShowCurrentCameraOrEta() throws Exception {
        ui.body.removeAllViews();
        PrintScreen live = new PrintScreen(ui, false);
        JSONObject reading = new JSONObject().put("job_state", "PRINTING").put("status_fresh", false)
                .put("remaining_min", 25).put("progress_pct", 0).put("source", "replay");
        JSONObject doc = new JSONObject().put("vision", new JSONObject()).put("print", reading);
        live.update(doc);
        shown("최근 관측값");
        shown("0%");
        shown("남은 시간  —");
        live.setFrame("frame", Bitmap.createBitmap(200,100,Bitmap.Config.ARGB_8888), "2026-12-12T01:30:00Z");
        assertTrue(live.hasFrame("frame"));
        reading.put("status_fresh", true);
        live.update(doc);
        shown("25분 남음");
        live.disconnected("모의 중단");
        assertNull(live.camera.getDrawable());
        shown("남은 시간  —");
        shown("연결 확인");
        assertFalse(live.hasFrame("frame"));
        assertTrue(live.alreadyReceived("frame", "2026-12-12T01:30:00Z"));
        assertFalse(live.alreadyReceived("frame", "2026-12-12T01:30:04Z"));
    }

    @Test @Config(sdk = 26) @GraphicsMode(GraphicsMode.Mode.LEGACY)
    public void minimumAndroidVersionCanNavigate() {
        tap("더보기");
        tap("정비");
        shown("정비 이력");
        ui.onBackPressed();
        shown("68%");
    }

    @Test public void backgroundClearsPhotosAndRebuildsOnReturn() {
        session.pause().stop();
        assertEquals(0, ui.body.getChildCount());
        session.restart().start().resume().visible();
        shown("데모  ·  모의 데이터로 둘러보고 있어요");
    }
}
