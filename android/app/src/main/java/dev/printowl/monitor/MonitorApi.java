package dev.printowl.monitor;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

import javax.net.ssl.HttpsURLConnection;

/** Only owner-facing printowl endpoints. No printer credentials or commands. */
final class MonitorApi {
    private static final String LABEL = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?";
    private static final Pattern ADDRESS = Pattern.compile(
            "https://" + LABEL + "\\." + LABEL + "\\.ts\\.net(?::443|:8443)?/?", Pattern.CASE_INSENSITIVE);
    static final String MONTH = "undated|[0-9]{4}-(?:0[1-9]|1[0-2])";
    static final String INCIDENT = "vision-loose-[0-9a-f]{24}";
    private static final int MB = 1024 * 1024;
    final String origin;
    final String printer;
    private final String prefix;
    interface HttpsFactory { HttpsURLConnection open(URL url) throws IOException; }
    private final HttpsFactory connections;

    MonitorApi(String address, String id) {
        this(address, id, url -> (HttpsURLConnection) url.openConnection());
    }

    MonitorApi(String address, String id, HttpsFactory connections) {
        this.connections = connections;
        String input = address.trim();
        if (!ADDRESS.matcher(input).matches() || !validId(id)) throw new IllegalArgumentException();
        origin = input.toLowerCase(Locale.ROOT).replaceFirst("(:443)?/$", "").replaceFirst(":443$", "");
        printer = id;
        prefix = (id.equals("main") ? "" : "/p/" + id) + "/api/v1/";
    }

    static boolean validId(String id) {
        return id != null && id.matches("main|p1s-[0-9a-f]{16}");
    }

    static class Status extends IOException {
        final int code;
        Status(int code) { this.code = code; }
    }

    private byte[] request(String path, JSONObject body, boolean image) throws IOException {
        HttpsURLConnection con = connections.open(new URL(origin + path));
        try {
            con.setInstanceFollowRedirects(false);
            con.setConnectTimeout(4500);
            con.setReadTimeout(5000);
            con.setUseCaches(false);
            con.setRequestProperty("Cache-Control", "no-store");
            String type = image ? "image/jpeg" : "application/json";
            con.setRequestProperty("Accept", type);
            if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                con.setRequestMethod("POST");
                con.setRequestProperty("Origin", origin);
                con.setRequestProperty("Content-Type", "application/json");
                con.setDoOutput(true);
                con.setFixedLengthStreamingMode(bytes.length);
                try (OutputStream out = con.getOutputStream()) {
                    out.write(bytes);
                }
            }
            int status = con.getResponseCode();
            if (status != 200) throw new Status(status);
            String mime = con.getContentType();
            if (mime == null || !type.equalsIgnoreCase(mime.split(";", 2)[0].trim())) throw new IOException();
            try (InputStream in = con.getInputStream()) {
                boolean gallery = body != null && body.has("page") && path.equals(prefix + "vision/failure");
                return read(in, image ? 2 * MB : gallery ? 3 * MB : MB);
            }
        } finally {
            con.disconnect();
        }
    }

    static byte[] read(InputStream in, int limit) throws IOException {
        ByteArrayOutputStream data = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int n;
        while ((n = in.read(buffer)) != -1) {
            if (Thread.currentThread().isInterrupted() || data.size() + n > limit) throw new IOException();
            data.write(buffer, 0, n);
        }
        return data.toByteArray();
    }

    private JSONObject json(String path, JSONObject body) throws IOException, JSONException {
        return new JSONObject(new String(request(path, body, false), StandardCharsets.UTF_8));
    }

    boolean ntfyConfigured() throws Exception {
        return json("/api/v1/ntfy/status", null).getBoolean("configured");
    }

    boolean testNtfy() throws Exception {
        return json("/api/v1/ntfy/test", new JSONObject()).getBoolean("accepted");
    }

    JSONObject connect() throws Exception {
        JSONObject version = json("/api/v1/version", null);
        if (version.getString("version").isEmpty()) throw new IOException();
        JSONArray caps = version.getJSONArray("capabilities");
        JSONArray printers;
        boolean fleet = false;
        for (int i = 0; i < caps.length(); i++) fleet |= "multi_printer".equals(caps.optString(i));
        if (fleet) {
            printers = json("/api/v1/printers", null).getJSONArray("printers");
        } else {
            printers = new JSONArray().put(new JSONObject().put("id", "main").put("name", "P1S"));
        }
        boolean main = false;
        for (int i = 0; i < printers.length(); i++) {
            String id = printers.getJSONObject(i).getString("id");
            if (!validId(id)) throw new IOException();
            if (id.equals("main")) main = true;
        }
        if (!main) throw new IOException();
        return version.put("printers", printers);
    }

    JSONObject status() throws Exception {
        JSONObject data = json(prefix + "print", null);
        if (data.getInt("version") != 1) throw new IOException();
        data.getJSONObject("print").getJSONObject("camera");
        data.getJSONObject("vision");
        return data;
    }

    static String viewPath(String section, String month, int page) {
        if (!section.matches("dashboard|preflight|jobs|materials|maintenance")) throw new IllegalArgumentException();
        String path = "views/" + section;
        if (section.equals("jobs") && !month.isEmpty()) {
            if (!month.matches(MONTH) || page < 1 || page > 99999) throw new IllegalArgumentException();
            path += "?month=" + month + "&page=" + page;
        }
        return path;
    }

    JSONObject view(String section, String month, int page) throws Exception {
        JSONObject data = json(prefix + viewPath(section, month, page), null);
        if (data.getInt("version") != 1 || !section.equals(data.getString("section"))) throw new IOException();
        data.getJSONArray("cards");
        return data;
    }

    static String frameId(JSONObject camera) {
        String id = camera.optString("frame_id");
        return Boolean.TRUE.equals(camera.opt("fresh")) && "receiving".equals(camera.optString("state"))
                && !camera.optString("received_at", "").isEmpty() && id.matches("[0-9a-f]{64}") ? id : "";
    }

    Bitmap frame(String id) throws Exception {
        if (!id.matches("[0-9a-f]{64}")) throw new IllegalArgumentException();
        return decode(request(prefix + "frame.jpg?frame=" + id, null, true), id);
    }

    Bitmap evidence(String incident) throws Exception {
        if (!incident.matches(INCIDENT)) throw new IllegalArgumentException();
        return decode(request(prefix + "vision/evidence/" + incident + ".jpg", null, true), null);
    }

    static Bitmap decode(byte[] bytes, String expected) throws Exception {
        int n = bytes.length;
        if (n < 4 || bytes[0] != -1 || bytes[1] != -40 || bytes[n - 2] != -1 || bytes[n - 1] != -39)
            throw new IOException();
        if (expected != null) {
            StringBuilder hash = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(bytes))
                hash.append(String.format(Locale.ROOT, "%02x", b & 255));
            if (!expected.contentEquals(hash)) throw new IOException();
        }
        return bitmap(bytes, 4096);
    }

    private static Bitmap bitmap(byte[] bytes, int maxEdge) throws IOException {
        int n = bytes.length;
        BitmapFactory.Options opts = new BitmapFactory.Options();
        opts.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(bytes, 0, n, opts);
        if (Math.min(opts.outWidth, opts.outHeight) < 1 || Math.max(opts.outWidth, opts.outHeight) > maxEdge)
            throw new IOException();
        opts.inJustDecodeBounds = false;
        opts.inSampleSize = 1;
        while (Math.max(opts.outWidth, opts.outHeight) / opts.inSampleSize > 1920) opts.inSampleSize *= 2;
        Bitmap result = BitmapFactory.decodeByteArray(bytes, 0, n, opts);
        if (result == null) throw new IOException();
        return result;
    }

    static Bitmap photo(InputStream stream) throws IOException {
        if (stream == null) throw new IOException();
        return bitmap(read(stream, 12 * MB), 8192);
    }

    static final class Gallery {
        final int count;
        final Bitmap[] pictures;
        final String[] dates;

        Gallery(JSONObject response) throws Exception {
            count = response.getInt("count");
            JSONArray items = response.getJSONArray("items");
            if (count < 0 || count > 300 || items.length() > Math.min(4, count)) throw new IOException();
            pictures = new Bitmap[items.length()];
            dates = new String[items.length()];
            for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.getJSONObject(i);
                byte[] data = Base64.decode(item.getString("photo"), Base64.DEFAULT);
                if (data.length > MB / 2) throw new IOException();
                pictures[i] = decode(data, null);
                dates[i] = item.getString("saved");
            }
        }
    }

    Gallery gallery(int page) throws Exception {
        if (page < 0 || page >= 75) throw new IllegalArgumentException();
        return new Gallery(json(prefix + "vision/failure", new JSONObject().put("page", page)));
    }

    void confirmTangle(String id) throws Exception {
        if (id == null || !id.matches(INCIDENT)) throw new IllegalArgumentException();
        JSONObject receipt = json(prefix + "vision/failure", new JSONObject().put("tangle", id));
        if (!Boolean.TRUE.equals(receipt.opt("saved"))) throw new IOException();
    }

    void markNormal(String id) throws Exception {
        if (!id.matches(INCIDENT)) throw new IllegalArgumentException();
        JSONObject receipt = json(prefix + "vision/normal", new JSONObject().put("incident_id", id));
        if (!Boolean.TRUE.equals(receipt.opt("accepted"))) throw new IOException();
    }

    static String encodePhoto(Bitmap photo) throws IOException {
        float scale = Math.min(1f, 1280f / Math.max(photo.getWidth(), photo.getHeight()));
        int width = Math.round(photo.getWidth() * scale), height = Math.round(photo.getHeight() * scale);
        if (Math.min(width, height) < 64) throw new IOException();
        Bitmap sized = Bitmap.createScaledBitmap(photo, width, height, true);
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        for (int quality : new int[]{90, 75, 55}) {
            buf.reset();
            if (sized.compress(Bitmap.CompressFormat.JPEG, quality, buf) && buf.size() <= MB / 2)
                return Base64.encodeToString(buf.toByteArray(), Base64.NO_WRAP);
        }
        throw new IOException();
    }

    boolean failure(Bitmap photo) throws Exception {
        JSONObject result = json(prefix + "vision/failure", new JSONObject().put("photo", encodePhoto(photo)));
        return result.getBoolean("added");
    }

    void register(boolean spool, JSONObject fields) throws Exception {
        JSONObject body = new JSONObject().put("request_id", UUID.randomUUID().toString()).put("fields", fields);
        JSONObject result = json(prefix + (spool ? "spools" : "maintenance/records"), body);
        if (result.getLong(spool ? "spool_id" : "maintenance_id") <= 0) throw new IOException();
    }
}
