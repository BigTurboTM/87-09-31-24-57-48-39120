package io.github.bigturbotm.installer;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.TextView;

/** A button of glass. One that has to be held for a moment, by finger or with the controller, fills up meanwhile. */
final class GlassButton extends TextView {
    /** The main one of a page, another one, a small one off to the side, and one on a rail, which is the glass itself. */
    enum Look { MAIN, OTHER, SIDE, RAIL }

    private static final int HOLD = 1500;

    private final Runnable action;
    private final boolean holds;
    private final Look look;
    private final Steel.Painter painter;
    private final Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG), pressed = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF pane = new RectF();
    private final float dp;
    /** How much of a small button around its glass can be pressed too. */
    private final int around;
    private long since;

    GlassButton(Context context, Look look, boolean holds, String words, Runnable action) {
        super(context);
        this.look = look;
        this.holds = holds;
        this.action = action;
        painter = new Steel.Painter(this);
        dp = getResources().getDisplayMetrics().density;
        boolean side = look == Look.SIDE, main = look == Look.MAIN;
        around = side ? Math.round(10 * dp) : 0;
        ring.setStyle(Paint.Style.STROKE);
        ring.setStrokeWidth(2 * dp);
        ring.setColor(look == Look.RAIL ? Color.WHITE : Tone.of(context).ink);
        pressed.setColor(0x33ffffff);
        setText(words);
        setTextSize(side ? 12 : 14);
        setTextColor(side ? 0xccffffff : Color.WHITE);
        setTypeface(Steel.font(context, main ? "InterDisplay-SemiBold" : "InterDisplay-Medium"));
        setGravity(Gravity.CENTER);
        setIncludeFontPadding(false);
        setMinHeight(Math.round((side ? 28 : 38) * dp) + 2 * around);
        int inside = Math.round((side ? 13 : main ? 22 : 20) * dp) + around;
        setPadding(inside, 0, inside, 0);
        setFocusable(true);
        setDefaultFocusHighlightEnabled(false);
        setClickable(true);
        if (!holds) setOnClickListener(view -> action.run());
    }

    private void hold(boolean down) {
        if (down && since == 0 && isEnabled()) since = SystemClock.uptimeMillis();
        if (!down) since = 0;
        invalidate();
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (!holds) return super.onTouchEvent(event);
        int what = event.getActionMasked();
        if (what == MotionEvent.ACTION_DOWN) {
            hold(true);
            // The page must not take a finger that moves a little for scrolling.
            getParent().requestDisallowInterceptTouchEvent(true);
        } else if (what == MotionEvent.ACTION_UP || what == MotionEvent.ACTION_CANCEL) {
            hold(false);
        }
        return true;
    }

    private boolean holdsWith(int key) {
        return holds && (key == KeyEvent.KEYCODE_BUTTON_A || key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER);
    }

    @Override
    public boolean onKeyDown(int key, KeyEvent event) {
        if (!holdsWith(key)) return super.onKeyDown(key, event);
        hold(true);
        return true;
    }

    @Override
    public boolean onKeyUp(int key, KeyEvent event) {
        if (!holdsWith(key)) return super.onKeyUp(key, event);
        hold(false);
        return true;
    }

    // For screen readers, which can't hold a button.
    @Override
    public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo info) {
        super.onInitializeAccessibilityNodeInfo(info);
        if (holds) info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_LONG_CLICK);
        info.setClassName("android.widget.Button");
    }

    @Override
    public boolean performLongClick() {
        if (!holds || !isEnabled()) return super.performLongClick();
        action.run();
        return true;
    }

    @Override
    protected void drawableStateChanged() {
        super.drawableStateChanged();
        setAlpha(isEnabled() ? 1 : .45f);
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        pane.set(around, around, getWidth() - around, getHeight() - around);
        float part = since == 0 ? 0 : Math.min(1, (SystemClock.uptimeMillis() - since) / (float) HOLD);
        if (look != Look.RAIL) {
            painter.glass(canvas, pane, Steel.GLASS, 0x42ffffff, 0, pane.width() * part);
        }
        if (isFocused() || !holds && isPressed()) {
            float space = (look == Look.RAIL ? -4 : 4) * dp;
            if (!holds && isPressed()) canvas.drawRoundRect(pane, pane.height() / 2, pane.height() / 2, pressed);
            pane.inset(-space, -space);
            if (isFocused()) canvas.drawRoundRect(pane, pane.height() / 2, pane.height() / 2, ring);
        }
        super.onDraw(canvas);
        if (since != 0 && part == 1) {
            since = 0;
            post(action);
        }
        if (since != 0) postInvalidateOnAnimation();
        else if (look != Look.RAIL) Steel.next(this);
    }
}
