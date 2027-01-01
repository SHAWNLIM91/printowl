package dev.printowl.monitor;

import static org.junit.Assert.*;

import android.graphics.Bitmap;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.IOException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.cert.Certificate;
import java.util.UUID;

import javax.net.ssl.HttpsURLConnection;

/** Replay the Python server's synthetic test_ubuntu_mac_and_iphone_read_the_same_relay responses. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class RelayTest {
    private static final String ORIGIN = "https://lab.example.ts.net:8443";
    private static final String DEVICE = "p1s-0123456789abcdef";
    private static final String INCIDENT = "vision-loose-0123456789abcdef01234567";
    private JSONObject fixtures;
    private JSONObject next;
    private int status = 200;
    private Fake last;
    private int calls;

    private class Fake extends HttpsURLConnection {
        final ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        boolean closed;
        Fake(URL url) { super(url); }
        @Override public void disconnect() { closed = true; }
        @Override public boolean usingProxy() { return false; }
        @Override public void connect() { throw new AssertionError("unexpected network"); }
        @Override public int getResponseCode() { return status; }
        @Override public String getContentType() { return "application/json; charset=utf-8"; }
        @Override public InputStream getInputStream() throws IOException {
            String name = url.getPath().substring(url.getPath().lastIndexOf("/") + 1);
            JSONObject payload = next == null ? fixtures.optJSONObject(name) : next;
            assertNotNull(name, payload);
            return new ByteArrayInputStream(payload.toString().getBytes(StandardCharsets.UTF_8));
        }
        @Override public OutputStream getOutputStream() { return bytes; }
        @Override public String getCipherSuite() { throw new AssertionError(); }
        @Override public Certificate[] getLocalCertificates() { throw new AssertionError(); }
        @Override public Certificate[] getServerCertificates() { throw new AssertionError(); }
    }

    private MonitorApi client(String printer) {
        return new MonitorApi(ORIGIN, printer, url -> {
            calls++;
            last = new Fake(url);
            return last;
        });
    }

    @Before public void setup() throws Exception {
        try (InputStream in = getClass().getResourceAsStream("/relay.json")) {
            fixtures = new JSONObject(new String(MonitorApi.read(in, 65536), StandardCharsets.UTF_8));
        }
    }

    private JSONObject submission(String endpoint) throws Exception {
        assertTrue(last.closed);
        assertFalse(last.getInstanceFollowRedirects());
        assertFalse(last.getUseCaches());
        assertEquals("POST", last.getRequestMethod());
        assertEquals(ORIGIN + "/p/" + DEVICE + "/api/v1/" + endpoint, last.getURL().toString());
        assertEquals(ORIGIN, last.getRequestProperty("Origin"));
        assertEquals("application/json", last.getRequestProperty("Content-Type"));
        assertNull(last.getRequestProperty("Tailscale-User-Login"));
        return new JSONObject(last.bytes.toString("UTF-8"));
    }

    @Test public void ubuntuRelayMatchesBothDesktopAndPhone() throws Exception {
        MonitorApi api = client("main");
        assertEquals("main", api.connect().getJSONArray("printers").getJSONObject(0).getString("id"));
        assertEquals(ORIGIN + "/api/v1/printers", last.getURL().toString());
        JSONObject print = api.status().getJSONObject("print");
        assertEquals(42, print.getInt("progress_pct"));
        assertEquals(64, MonitorApi.frameId(print.getJSONObject("camera")).length());
        for (String section : new String[]{"dashboard","jobs","preflight","materials","maintenance"}) {
            assertTrue(api.view(section, "", 1).getJSONArray("cards").length() > 0);
            assertEquals("GET", last.getRequestMethod());
            assertEquals(ORIGIN + "/api/v1/views/" + section, last.getURL().toString());
        }
        assertEquals(8, calls);
    }

    @Test public void tangleUsesReviewedIncidentOnly() throws Exception {
        MonitorApi api = client(DEVICE);
        next = new JSONObject().put("saved", true);
        api.confirmTangle(INCIDENT);
        JSONObject form = submission("vision/failure");
        assertEquals(1, form.length());
        assertEquals(INCIDENT, form.getString("tangle"));
        assertThrows(IllegalArgumentException.class, () -> api.confirmTangle("outdated"));
        next = new JSONObject().put("saved", false);
        assertThrows(IOException.class, () -> api.confirmTangle(INCIDENT));
    }

    @Test public void printerSpecificFeedbackAndRecords() throws Exception {
        MonitorApi api = client(DEVICE);
        api.view("jobs", "2026-12", 2);
        assertEquals("/p/" + DEVICE + "/api/v1/views/jobs?month=2026-12&page=2", last.getURL().getFile());
        next = new JSONObject().put("accepted", true);
        api.markNormal(INCIDENT);
        assertEquals(INCIDENT, submission("vision/normal").getString("incident_id"));
        next = new JSONObject().put("spool_id", 1);
        api.register(true, new JSONObject().put("material", "PLA").put("remaining_g", 0));
        JSONObject form = submission("spools");
        UUID.fromString(form.getString("request_id"));
        assertEquals(0, form.getJSONObject("fields").getInt("remaining_g"));
        next = new JSONObject().put("maintenance_id", 5);
        api.register(false, new JSONObject().put("part", "노즐").put("kind","청소").put("performed_on","2026-12-01"));
        assertEquals("청소", submission("maintenance/records").getJSONObject("fields").getString("kind"));
        assertEquals(4, calls);
    }

    @Test public void rejectsRedirectDeniedReceiptAndWrongSection() throws Exception {
        MonitorApi api = client(DEVICE);
        for (int code : new int[]{302, 403, 409, 503}) {
            status = code;
            assertEquals(code, assertThrows(MonitorApi.Status.class, () -> api.markNormal(INCIDENT)).code);
            assertFalse(last.getInstanceFollowRedirects());
            assertTrue(last.closed);
        }
        status = 200;
        next = new JSONObject().put("accepted", false);
        assertThrows(IOException.class, () -> api.markNormal(INCIDENT));
        next = fixtures.getJSONObject("jobs");
        assertThrows(IOException.class, () -> api.view("preflight", "", 1));
        assertEquals(6, calls);
    }

    @Test @GraphicsMode(GraphicsMode.Mode.NATIVE)
    public void galleryWorksWithReencodedOwnerSelection() throws Exception {
        MonitorApi api = client(DEVICE);
        Bitmap src = Bitmap.createBitmap(800, 600, Bitmap.Config.ARGB_8888);
        String jpeg = MonitorApi.encodePhoto(src);
        Bitmap selected = MonitorApi.photo(new ByteArrayInputStream(Base64.decode(jpeg, Base64.DEFAULT)));
        next = new JSONObject().put("added",true).put("count",1);
        assertTrue(api.failure(selected));
        JSONObject upload = submission("vision/failure");
        assertEquals(1, upload.length());
        JSONArray items = new JSONArray().put(new JSONObject().put("photo", upload.getString("photo"))
                .put("saved","2026-12-12T01:30:00+00:00"));
        next = new JSONObject().put("count",1).put("items",items);
        MonitorApi.Gallery gallery = api.gallery(0);
        assertEquals(0, submission("vision/failure").getInt("page"));
        assertEquals(1, gallery.count);
        assertEquals(800, gallery.pictures[0].getWidth());
        assertThrows(IllegalArgumentException.class, () -> api.gallery(75));
        assertEquals(2, calls);
    }

    @Test public void ntfyControlsUseFixedOwnerEndpoints() throws Exception {
        MonitorApi api = client(DEVICE);
        next = new JSONObject().put("configured",true);
        assertTrue(api.ntfyConfigured());
        assertEquals("/api/v1/ntfy/status", last.getURL().getPath());
        next = new JSONObject().put("accepted",false);
        assertFalse(api.testNtfy());
        assertEquals("/api/v1/ntfy/test",last.getURL().getPath());
        assertEquals("{}",last.bytes.toString("UTF-8"));
        assertEquals(2,calls);
    }

    @Test public void lockScreenNeedsFreshUnreviewedLiveIncident() throws Exception {
        long now = 1800000000L;
        String stamp = java.time.Instant.ofEpochSecond(now).toString();
        JSONObject camera = new JSONObject().put("fresh",true).put("received_at",stamp);
        JSONObject alert = new JSONObject().put("id",INCIDENT).put("reminder_number",1).put("reviewed_normal",false);
        JSONObject print = new JSONObject().put("source","live-lan").put("job_state","PRINTING")
                .put("status_fresh",true).put("status_received_at",stamp).put("camera",camera);
        JSONObject data = new JSONObject().put("print",print).put("vision",new JSONObject().put("alert",alert));
        assertEquals(INCIDENT+"/1",AlertService.due(data,now));
        assertEquals(AlertService.due(data,now),AlertService.due(data,now+12));
        assertNull(AlertService.due(data,now+61));
        alert.put("reminder_number",2);
        assertEquals(INCIDENT+"/2",AlertService.due(data,now));
        alert.put("reviewed_normal",true);
        assertNull(AlertService.due(data,now));
        alert.put("reviewed_normal",false);
        camera.put("fresh",false);
        assertNull(AlertService.due(data,now));
        camera.put("fresh",true);
        print.put("source","mock");
        assertNull(AlertService.due(data,now));
        assertNull(AlertService.due(new JSONObject(),now));
    }
}
