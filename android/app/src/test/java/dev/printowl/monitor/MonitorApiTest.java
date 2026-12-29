package dev.printowl.monitor;

import static org.junit.Assert.*;

import android.graphics.Bitmap;
import android.util.Base64;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.util.Locale;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MonitorApiTest {
    @Test public void privateOriginOnly() {
        assertEquals("https://my-pc.lab.ts.net", new MonitorApi(" HTTPS://My-PC.lab.ts.net:443/ ", "main").origin);
        assertEquals("https://pc.lab.ts.net:8443", new MonitorApi("https://pc.lab.ts.net:8443/", "p1s-0123456789abcdef").origin);
        for (String unsafe : new String[]{"http://pc.lab.ts.net","https://pc.lab.ts.net@web.lab.ts.net",
                "https://pc.lab.ts.net.example.org","https://pc.lab.ts.net:8770","https://pc.lab.ts.net/?q=1",
                "https://pc.lab.ts.net/app/", "https://pc.lab.ts.net/#url", "https://-pc.lab.ts.net",
                "https://pc.lab.ts.net%2F", "https://127.0.0.1", "https://pc.lab.ts.net\n.bad"}) {
            assertThrows(IllegalArgumentException.class, () -> new MonitorApi(unsafe, "main"));
        }
        assertThrows(IllegalArgumentException.class, () -> new MonitorApi("https://pc.lab.ts.net", "../main"));
    }

    @Test public void strictRoutesAndLimits() throws Exception {
        assertEquals("views/jobs?month=2026-12&page=2", MonitorApi.viewPath("jobs", "2026-12", 2));
        assertThrows(IllegalArgumentException.class, () -> MonitorApi.viewPath("jobs", "2026-13", 1));
        assertThrows(IllegalArgumentException.class, () -> MonitorApi.viewPath("jobs", "undated", 0));
        assertThrows(IllegalArgumentException.class, () -> MonitorApi.viewPath("../other", "", 1));
        assertThrows(IOException.class, () -> MonitorApi.read(new ByteArrayInputStream(new byte[10]), 9));
        assertThrows(IllegalArgumentException.class, () -> new MonitorApi("https://pc.lab.ts.net", "main").markNormal("../"));
    }

    @Test public void cameraNeedsFreshReceiptAndReference() throws Exception {
        String hash = new String(new char[64]).replace('\0', 'a');
        JSONObject cam = new JSONObject().put("fresh",true).put("state","receiving").put("frame_id",hash);
        assertEquals("", MonitorApi.frameId(cam));
        cam.put("received_at","2026-01-02T20:30:00Z");
        assertEquals(hash, MonitorApi.frameId(cam));
        assertEquals("", MonitorApi.frameId(cam.put("fresh",false)));
        assertEquals("", MonitorApi.frameId(cam.put("fresh",true).put("frame_id","...")));
    }

    @Test @GraphicsMode(GraphicsMode.Mode.NATIVE)
    public void photosBoundedAndDigestChecked() throws Exception {
        Bitmap photo = Bitmap.createBitmap(1920,1080,Bitmap.Config.ARGB_8888);
        byte[] data = Base64.decode(MonitorApi.encodePhoto(photo), Base64.DEFAULT);
        assertTrue(data.length < 512 * 1024);
        StringBuilder hash = new StringBuilder();
        for (byte b : MessageDigest.getInstance("SHA-256").digest(data))
            hash.append(String.format(Locale.ROOT,"%02x", b & 255));
        assertEquals(1280, MonitorApi.decode(data, hash.toString()).getWidth());
        assertThrows(IOException.class, () -> MonitorApi.decode(data, "wrong"));
        assertThrows(IOException.class, () -> MonitorApi.decode(new byte[4096], null));
    }
}
