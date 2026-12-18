package com.threadsdocumentarynews.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.GridView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The picker «فيديو جديد» opens: what is actually on the phone, a circle on each cell, and one
 * «إضافة» that carries the selection into the editor.
 *
 * Before this screen the only way to get media in was a tile inside the editor, which is why the
 * person holding the phone had to guess and why the harness kept tapping the wrong thing.
 */
public class PickerActivity extends Activity {

    private static final int BG = 0xFF0F1116;
    private static final int CELL = 0xFF1B1F27;
    private static final int INK = 0xFFF2F2F2;
    private static final int MUTED = 0xFF9AA0AA;
    private static final int ACCENT = 0xFF2F8BFF;
    private static final int REQUEST_MEDIA = 41;

    private final List<Uri> items = new ArrayList<>();
    private final List<String> labels = new ArrayList<>();
    private final List<Uri> chosen = new ArrayList<>();
    private boolean showingImages = false;
    private GridView grid;
    private MediaAdapter adapter;
    private TextView countLabel;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setBackgroundColor(BG);

        screen.addView(tabs());

        grid = new GridView(this);
        grid.setNumColumns(3);
        grid.setHorizontalSpacing(dp(4));
        grid.setVerticalSpacing(dp(4));
        grid.setPadding(dp(4), dp(4), dp(4), dp(4));
        grid.setBackgroundColor(BG);
        adapter = new MediaAdapter();
        grid.setAdapter(adapter);
        screen.addView(grid, new LinearLayout.LayoutParams(-1, 0, 1f));

        screen.addView(footer());
        setContentView(screen);

        askForMedia();
    }

    private View tabs() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(0xFF171B22);
        bar.setPadding(dp(4), dp(6), dp(4), dp(6));

        // Only the tabs that lead somewhere: videos, images, and the newest of both.
        String[][] tabs = {{"مقاطع الفيديو", "video"}, {"الصور", "image"}};
        for (String[] tab : tabs) {
            final boolean images = "image".equals(tab[1]);
            TextView item = new TextView(this);
            item.setText(tab[0]);
            item.setTextSize(14);
            item.setGravity(Gravity.CENTER);
            item.setPadding(dp(10), dp(8), dp(10), dp(8));
            item.setTextColor(INK);
            item.setOnClickListener(v -> {
                showingImages = images;
                load();
            });
            bar.addView(item, new LinearLayout.LayoutParams(0, -2, 1f));
        }
        return bar;
    }

    private View footer() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(0xFF171B22);
        bar.setPadding(dp(10), dp(8), dp(10), dp(8));

        countLabel = new TextView(this);
        countLabel.setText("مفيش اختيار");
        countLabel.setTextSize(13);
        countLabel.setTextColor(MUTED);
        bar.addView(countLabel, new LinearLayout.LayoutParams(0, -2, 1f));

        Button add = new Button(this);
        add.setText("إضافة");
        add.setAllCaps(false);
        add.setTextSize(15);
        add.setTextColor(0xFF06121F);
        add.setBackground(round(ACCENT, 10));
        add.setOnClickListener(v -> handBack());
        bar.addView(add, new LinearLayout.LayoutParams(dp(120), dp(44)));
        return bar;
    }

    private void handBack() {
        if (chosen.isEmpty()) {
            countLabel.setText("اختار مقطع الأول");
            return;
        }
        Intent intent = new Intent(this, EditorActivity.class);
        String[] uris = new String[chosen.size()];
        for (int i = 0; i < chosen.size(); i++) uris[i] = chosen.get(i).toString();
        intent.putExtra("clips", uris);
        startActivity(intent);
        finish();
    }

    private void askForMedia() {
        String permission = Build.VERSION.SDK_INT >= 33
                ? Manifest.permission.READ_MEDIA_VIDEO
                : Manifest.permission.READ_EXTERNAL_STORAGE;
        if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) {
            load();
        } else {
            requestPermissions(new String[]{permission}, REQUEST_MEDIA);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == REQUEST_MEDIA) {
            load();
        }
    }

    /** Reads what the phone actually has, newest first, with its own duration. */
    private void load() {
        items.clear();
        labels.clear();
        Uri collection = showingImages
                ? MediaStore.Images.Media.EXTERNAL_CONTENT_URI
                : MediaStore.Video.Media.EXTERNAL_CONTENT_URI;
        String[] columns = showingImages
                ? new String[]{MediaStore.Images.Media._ID, MediaStore.Images.Media.DISPLAY_NAME}
                : new String[]{MediaStore.Video.Media._ID, MediaStore.Video.Media.DURATION,
                MediaStore.Video.Media.DISPLAY_NAME};
        String order = showingImages
                ? MediaStore.Images.Media.DATE_ADDED + " DESC"
                : MediaStore.Video.Media.DATE_ADDED + " DESC";

        Cursor cursor = null;
        try {
            cursor = getContentResolver().query(collection, columns, null, null, order);
            if (cursor != null) {
                int idColumn = cursor.getColumnIndexOrThrow(columns[0]);
                int nameColumn = cursor.getColumnIndexOrThrow(columns[columns.length - 1]);
                int durationColumn = showingImages ? -1 : cursor.getColumnIndexOrThrow(columns[1]);
                while (cursor.moveToNext() && items.size() < 120) {
                    Uri uri = Uri.withAppendedPath(collection, String.valueOf(cursor.getLong(idColumn)));
                    items.add(uri);
                    String name = cursor.getString(nameColumn);
                    if (showingImages) {
                        labels.add(name == null ? "" : name);
                    } else {
                        long ms = durationColumn >= 0 ? cursor.getLong(durationColumn) : 0L;
                        labels.add(stamp(ms) + "  " + (name == null ? "" : name));
                    }
                }
            }
        } catch (Exception e) {
            labels.add("مش قادر أقرا الوسائط على الجهاز ده.");
        } finally {
            if (cursor != null) cursor.close();
        }
        adapter.notifyDataSetChanged();
        if (items.isEmpty()) countLabel.setText("مفيش حاجة على الجهاز في القسم ده");
    }

    private String stamp(long ms) {
        long total = ms / 1000L;
        return String.format(Locale.US, "%02d:%02d", total / 60L, total % 60L);
    }

    private class MediaAdapter extends BaseAdapter {
        @Override
        public int getCount() {
            return items.size();
        }

        @Override
        public Object getItem(int position) {
            return items.get(position);
        }

        @Override
        public long getItemId(int position) {
            return position;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            FrameLayout cell = new FrameLayout(PickerActivity.this);
            cell.setBackground(round(CELL, 8));

            ImageView thumb = new ImageView(PickerActivity.this);
            thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
            Uri uri = items.get(position);
            Bitmap frame = null;
            try {
                frame = showingImages
                        ? getContentResolver().loadThumbnail(uri, new android.util.Size(320, 320), null)
                        : MediaStore.Video.Thumbnails.getThumbnail(getContentResolver(),
                        Long.parseLong(uri.getLastPathSegment()),
                        MediaStore.Video.Thumbnails.MINI_KIND, null);
            } catch (Exception ignored) {
                // A thumbnail that fails is a blank cell, not a crash.
            }
            if (frame != null) thumb.setImageBitmap(frame);
            cell.addView(thumb, new FrameLayout.LayoutParams(-1, -1));

            // The name sits on its own strip along the bottom of the cell: white on a dark scrim,
            // one line, cut with an ellipsis. It was grey on a half-transparent bar over the
            // picture and read as part of the image.
            TextView label = new TextView(PickerActivity.this);
            label.setText(labels.get(position));
            label.setTextSize(11);
            label.setTextColor(0xFFFFFFFF);
            label.setMaxLines(1);
            label.setEllipsize(android.text.TextUtils.TruncateAt.END);
            label.setShadowLayer(dp(2), 0, dp(1), 0xCC000000);
            label.setPadding(dp(6), dp(3), dp(6), dp(3));
            label.setBackgroundColor(0xB3000000);
            FrameLayout.LayoutParams labelParams = new FrameLayout.LayoutParams(-1, -2,
                    Gravity.BOTTOM);
            cell.addView(label, labelParams);

            // The selection circle: it is the only thing that changes on a tap, so the person can
            // see exactly what will go into the editor.
            // A white ring, always visible on a dark thumbnail, filled with a tick once chosen:
            // an empty dark disc on a dark picture was invisible, so a tap looked like nothing.
            TextView circle = new TextView(PickerActivity.this);
            boolean picked = chosen.contains(uri);
            circle.setText(picked ? "\u2713" : "");
            circle.setTextSize(14);
            circle.setTextColor(0xFF10233A);
            android.graphics.drawable.GradientDrawable ring = new android.graphics.drawable.GradientDrawable();
            ring.setShape(android.graphics.drawable.GradientDrawable.OVAL);
            ring.setColor(picked ? 0xFFFFFFFF : 0x40000000);
            ring.setStroke(dp(2), 0xFFFFFFFF);
            circle.setBackground(ring);
            circle.setGravity(Gravity.CENTER);
            FrameLayout.LayoutParams circleParams = new FrameLayout.LayoutParams(dp(28), dp(28),
                    Gravity.TOP | Gravity.RIGHT);
            circleParams.setMargins(0, dp(4), dp(4), 0);
            cell.addView(circle, circleParams);

            cell.setOnClickListener(v -> {
                if (chosen.contains(uri)) {
                    chosen.remove(uri);
                } else {
                    chosen.add(uri);
                }
                countLabel.setText(chosen.isEmpty() ? "مفيش اختيار" : chosen.size() + " متحدد");
                notifyDataSetChanged();
            });
            return cell;
        }
    }

    private GradientDrawable round(int colour, int radiusDp) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(colour);
        shape.setCornerRadius(dp(radiusDp));
        return shape;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
