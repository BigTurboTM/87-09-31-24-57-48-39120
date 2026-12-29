package io.github.bigturbotm.installer;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.TextView;

/** A button that has to be held for a moment, by finger or with the controller, and fills up meanwhile. */
final class HoldButton extends TextView {
    private static final int HOLD = 1500;

    private final Runnable action;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path shape = new Path();
    private final int color, filled;
    private final float radius;
    private long since;

    HoldButton(Context context, int color, int filled, float radius, Runnable action) {
        super(context);
        this.color = color;
        this.filled = filled;
        this.radius = radius;
        this.action = action;
        setFocusable(true);
        setClickable(true);
    }

    private void hold(boolean down) {
        if (down && since == 0 && isEnabled()) since = SystemClock.uptimeMillis();
        if (!down) since = 0;
        invalidate();
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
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

    private static boolean confirms(int key) {
        return key == KeyEvent.KEYCODE_BUTTON_A || key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER;
    }

    @Override
    public boolean onKeyDown(int key, KeyEvent event) {
        if (!confirms(key)) return super.onKeyDown(key, event);
        hold(true);
        return true;
    }

    @Override
    public boolean onKeyUp(int key, KeyEvent event) {
        if (!confirms(key)) return super.onKeyUp(key, event);
        hold(false);
        return true;
    }

    // For screen readers, which can't hold a button.
    @Override
    public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo info) {
        super.onInitializeAccessibilityNodeInfo(info);
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_LONG_CLICK);
        info.setClassName("android.widget.Button");
    }

    @Override
    public boolean performLongClick() {
        if (!isEnabled()) return false;
        action.run();
        return true;
    }

    @Override
    protected void onDraw(Canvas canvas) {
        shape.rewind();
        shape.addRoundRect(new RectF(0, 0, getWidth(), getHeight()), radius, radius, Path.Direction.CW);
        canvas.save();
        canvas.clipPath(shape);
        canvas.drawColor(color);
        if (since != 0) {
            float part = Math.min(1, (SystemClock.uptimeMillis() - since) / (float) HOLD);
            paint.setColor(filled);
            canvas.drawRect(0, 0, getWidth() * part, getHeight(), paint);
            if (part < 1) {
                postInvalidateOnAnimation();
            } else {
                since = 0;
                post(action);
            }
        }
        canvas.restore();
        super.onDraw(canvas);
    }
}
