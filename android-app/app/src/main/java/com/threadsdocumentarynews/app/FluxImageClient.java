package com.threadsdocumentarynews.app;

import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

public final class FluxImageClient {
    private static final String ENDPOINT = "https://youtube-lab-control.sozanhnedy.workers.dev/api/ai/image";
    private static final int MAX_RESPONSE_BYTES = 5 * 1024 * 1024;

    private FluxImageClient() {}

    public static final class Result {
        public final File file;
        public final int imagesUsed;
        public final int dailyLimit;

        Result(File file, int imagesUsed, int dailyLimit) {
            this.file = file;
            this.imagesUsed = imagesUsed;
            this.dailyLimit = dailyLimit;
        }
    }

    public static Result generate(Context context, String prompt) throws Exception {
        String safePrompt = prompt == null ? "" : prompt.trim();
        if (safePrompt.length() < 8 || safePrompt.length() > 1200) {
            throw new IllegalArgumentException("وصف الصورة يجب أن يكون بين 8 و1200 حرف.");
        }

        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(ENDPOINT).openConnection();
            connection.setRequestMethod("POST");
            connection.setConnectTimeout(20000);
            connection.setReadTimeout(120000);
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            connection.setRequestProperty("Accept", "application/json");
            JSONObject request = new JSONObject().put("prompt", safePrompt);
            byte[] requestBytes = request.toString().getBytes(StandardCharsets.UTF_8);
            connection.setFixedLengthStreamingMode(requestBytes.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(requestBytes);
                output.flush();
            }

            int status = connection.getResponseCode();
            InputStream stream = status >= 200 && status < 300
                    ? connection.getInputStream() : connection.getErrorStream();
            byte[] responseBytes = readBounded(stream);
            JSONObject response = new JSONObject(new String(responseBytes, StandardCharsets.UTF_8));
            if (status < 200 || status >= 300) {
                String message = response.optString("error", "تعذر إنشاء الصورة.");
                if (status == 429 && message.isEmpty()) message = "انتهت الحصة المجانية اليومية للصور. حاول بعد إعادة ضبط الحصة.";
                throw new IllegalStateException(message);
            }

            String encoded = response.optString("image", "");
            if (encoded.isEmpty()) throw new IllegalStateException("لم يرجع خادم الصور ملفًا صالحًا.");
            byte[] image = Base64.decode(encoded, Base64.DEFAULT);
            if (image.length < 1000) throw new IllegalStateException("ملف الصورة الناتج غير مكتمل.");

            File directory = new File(context.getExternalFilesDir(Environment.DIRECTORY_PICTURES) != null
                    ? context.getExternalFilesDir(Environment.DIRECTORY_PICTURES)
                    : context.getFilesDir(), "WorldNews");
            if (!directory.exists() && !directory.mkdirs()) {
                throw new IllegalStateException("تعذر تجهيز مجلد حفظ الصورة.");
            }
            File file = new File(directory, "flux-" + System.currentTimeMillis() + ".jpg");
            try (FileOutputStream output = new FileOutputStream(file)) {
                output.write(image);
                output.flush();
                output.getFD().sync();
            }
            return new Result(file,
                    response.optJSONObject("quota") == null ? 0 : response.getJSONObject("quota").optInt("imagesUsed", 0),
                    response.optJSONObject("quota") == null ? 25 : response.getJSONObject("quota").optInt("dailyLimit", 25));
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    public static String saveToGallery(Context context, File imageFile) throws Exception {
        if (Build.VERSION.SDK_INT < 29) return null;
        ContentValues values = new ContentValues();
        values.put(MediaStore.Images.Media.DISPLAY_NAME, imageFile.getName());
        values.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
        values.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/World News");
        values.put(MediaStore.Images.Media.IS_PENDING, 1);
        Uri uri = context.getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
        if (uri == null) throw new IllegalStateException("تعذر إنشاء ملف في معرض الصور.");
        try {
            try (InputStream input = new java.io.FileInputStream(imageFile);
                 OutputStream output = context.getContentResolver().openOutputStream(uri)) {
                if (output == null) throw new IllegalStateException("تعذر فتح ملف الصورة في المعرض.");
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) >= 0) output.write(buffer, 0, count);
            }
            ContentValues ready = new ContentValues();
            ready.put(MediaStore.Images.Media.IS_PENDING, 0);
            context.getContentResolver().update(uri, ready, null, null);
            return uri.toString();
        } catch (Exception error) {
            context.getContentResolver().delete(uri, null, null);
            throw error;
        }
    }

    private static byte[] readBounded(InputStream input) throws Exception {
        if (input == null) throw new IllegalStateException("لم يصل رد من خدمة الصور.");
        try (InputStream stream = input; ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = stream.read(buffer)) >= 0) {
                if (output.size() + count > MAX_RESPONSE_BYTES) {
                    throw new IllegalStateException("حجم رد الصورة أكبر من الحد المسموح.");
                }
                output.write(buffer, 0, count);
            }
            return output.toByteArray();
        }
    }
}
