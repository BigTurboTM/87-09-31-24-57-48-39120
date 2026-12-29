package io.github.bigturbotm.installer;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.View;
import android.widget.LinearLayout;

/** A pane of glass with other things on it: a card with rows, or a rail with buttons of the same rank. */
final class GlassPane extends LinearLayout {
    private final Steel.Painter painter;
    private final Paint line = new Paint();
    private final Tone tone;
    private final RectF pane = new RectF();
    private final float dp;

    GlassPane(Context context, boolean rail) {
        super(context);
        setOrientation(rail ? HORIZONTAL : VERTICAL);
        setWillNotDraw(false);
        painter = new Steel.Painter(this);
        dp = getResources().getDisplayMetrics().density;
        tone = Tone.of(context);
        line.setColor(rail ? 0x2effffff : tone.line);
    }

    @Override
    protected void onDraw(Canvas canvas) {
        boolean rail = getOrientation() == HORIZONTAL;
        pane.set(0, 0, getWidth(), getHeight());
        painter.glass(canvas, pane, rail ? Steel.GLASS : tone.card, 0, 0, 0);
        for (int i = 1; i < getChildCount(); i++) {
            View next = getChildAt(i);
            float middle = getHeight() / 2f;
            if (rail) canvas.drawRect(next.getLeft(), middle - 8 * dp, next.getLeft() + dp, middle + 8 * dp, line);
            else canvas.drawRect(38 * dp, next.getTop(), getWidth() - 18 * dp, next.getTop() + dp, line);
        }
        Steel.next(this);
    }
}
