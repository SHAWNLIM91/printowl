package dev.printowl.monitor;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.text.InputFilter;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

/** Shared native components. Sizes in dp, text in sp. */
abstract class Ui extends Activity {
    static final int BG = 0xff0c141a, PANEL = 0xff17242c, SUBTLE = 0xff21333e;
    static final int WHITE = 0xfff1f6f8, SOFT = 0xffadbec9, MINT = 0xff6ce4c1, GREEN = 0xff183c37;
    static final int AMBER = 0xffffcc73, RED = 0xffff988e;
    static final int FILL = MATCH_PARENT, WRAP = WRAP_CONTENT;
    LinearLayout root, body, header, navigation;
    ScrollView scroller;

    int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    GradientDrawable round(int color, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(radius));
        return shape;
    }

    void pad(View v, int x, int y) { v.setPadding(dp(x), dp(y), dp(x), dp(y)); }

    void add(LinearLayout parent, View view, int width, int height, float weight, int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(width, height, weight);
        params.topMargin = dp(top);
        parent.addView(view, params);
    }

    LinearLayout column() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        return box;
    }

    LinearLayout row(LinearLayout parent, int top) {
        LinearLayout box = new LinearLayout(this);
        box.setGravity(Gravity.CENTER_VERTICAL);
        add(parent, box, FILL, WRAP, 0, top);
        return box;
    }

    LinearLayout card() {
        LinearLayout panel = column();
        panel.setBackground(round(PANEL, 20));
        pad(panel, 17, 16);
        add(body, panel, FILL, WRAP, 0, 12);
        return panel;
    }

    TextView label(String value, int size, int color, boolean bold) {
        TextView v = new TextView(this);
        v.setText(value);
        v.setTextSize(size);
        v.setTextColor(color);
        if (bold) v.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        v.setLineSpacing(dp(2), 1f);
        return v;
    }

    TextView line(LinearLayout p, String value, int size, int color, boolean bold, int top) {
        TextView text = label(value, size, color, bold);
        add(p, text, FILL, WRAP, 0, top);
        return text;
    }

    TextView lead(LinearLayout p, String value, int size, int color) {
        TextView text = label(value, size, color, true);
        add(p, text, 0, WRAP, 1, 0);
        return text;
    }

    TextView chip(LinearLayout p, String value) {
        TextView text = label(value, 12, MINT, true);
        text.setMaxLines(1);
        text.setEllipsize(TextUtils.TruncateAt.END);
        text.setMaxWidth(dp(128));
        text.setBackground(round(GREEN, 14));
        pad(text, 10, 5);
        add(p, text, WRAP, WRAP, 0, 0);
        return text;
    }

    void clickable(View v, int color, int radius, Runnable action) {
        v.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33acdeff), round(color, radius), null));
        v.setFocusable(true);
        v.setOnClickListener(it -> action.run());
    }

    TextView button(LinearLayout p, String value, boolean primary, Runnable action) {
        TextView text = label(value, 15, primary ? BG : MINT, true);
        text.setGravity(Gravity.CENTER);
        pad(text, 10, 10);
        text.setMinHeight(dp(48));
        clickable(text, primary ? MINT : SUBTLE, 14, action);
        add(p, text, FILL, WRAP, 0, 12);
        return text;
    }

    EditText input(LinearLayout p, String hint, int type) {
        EditText field = new EditText(this);
        field.setHint(hint);
        field.setHintTextColor(SOFT);
        field.setTextColor(WHITE);
        field.setTextSize(15);
        field.setSingleLine();
        field.setInputType(type);
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(160)});
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        field.setSaveEnabled(false);
        field.setBackground(round(BG, 10));
        pad(field, 12, 10);
        field.setMinimumHeight(dp(48));
        add(p, field, FILL, WRAP, 0, 10);
        return field;
    }

    void message(String text) { Toast.makeText(this, text, Toast.LENGTH_SHORT).show(); }

    void buildShell() {
        root = column();
        root.setBackgroundColor(BG);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        root.setOnApplyWindowInsetsListener((v, win) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets insets = win.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(insets.left, insets.top, insets.right, insets.bottom);
            }
            return win;
        });
        header = row(root, 0);
        pad(header, 18, 8);
        ImageView mark = new ImageView(this);
        mark.setBackground(round(GREEN, 11));
        mark.setClipToOutline(true);
        mark.setImageResource(R.drawable.owl);
        add(header, mark, dp(38), dp(38), 0, 0);
        TextView title = lead(header, "printowl", 22, WHITE);
        title.setPadding(dp(9), 0, 0, 0);
        title.setSingleLine();
        title.setEllipsize(TextUtils.TruncateAt.END);
        scroller = new ScrollView(this) {
            @Override protected void onMeasure(int width, int height) {
                int size = Math.min(MeasureSpec.getSize(width), dp(680));
                super.onMeasure(MeasureSpec.makeMeasureSpec(size, MeasureSpec.EXACTLY), height);
            }
        };
        scroller.setVerticalScrollBarEnabled(false);
        body = column();
        body.setPadding(dp(16), 0, dp(16), dp(22));
        scroller.addView(body, FILL, WRAP);
        add(root, scroller, FILL, 0, 1, 0);
        navigation = row(root, 0);
        navigation.setBackgroundColor(PANEL);
        setContentView(root);
    }

    void navItem(String title, int icon, boolean active, Runnable action) {
        LinearLayout group = column();
        group.setGravity(Gravity.CENTER);
        pad(group, 0, 9);
        clickable(group, PANEL, 12, action);
        group.setSelected(active);
        group.setContentDescription(title);
        int color = active ? MINT : SOFT;
        ImageView image = new ImageView(this);
        image.setImageResource(icon);
        image.setColorFilter(color);
        add(group, image, dp(23), dp(23), 0, 0);
        add(group, label(title, 12, color, active), WRAP, WRAP, 0, 4);
        add(navigation, group, 0, WRAP, 1, 0);
    }
}
