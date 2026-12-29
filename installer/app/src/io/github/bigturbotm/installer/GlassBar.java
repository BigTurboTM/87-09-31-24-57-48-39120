package io.github.bigturbotm.installer;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.RectF;
import android.os.SystemClock;
import android.widget.ProgressBar;

/** A thin tube of glass that shows how far something is. */
final class GlassBar extends ProgressBar {
    private final Steel.Painter painter;
    private final Tone tone;
    private final RectF pane = new RectF();
    /** Nobody knows how long it takes. */
    private boolean unknown;

    GlassBar(Context context) {
        super(context, null, android.R.attr.progressBarStyleHorizontal);
        painter = new Steel.Painter(this);
        tone = Tone.of(context);
        setMax(1000);
    }

    /** Shows how far it is, from 0 to 1, or that this isn't known if it is below 0. */
    void show(float part) {
        unknown = part < 0;
        setProgress(Math.max(0, Math.round(part * 1000)));
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        float width = getWidth(), from = 0, to = width * getProgress() / getMax();
        pane.set(0, 0, width, getHeight());
        if (unknown) {
            // A part of it goes back and forth.
            float part = .5f - .5f * (float) Math.cos(SystemClock.uptimeMillis() % 3600 / 3600f * 2 * Math.PI);
            from = width * .7f * part;
            to = from + width * .3f;
        }
        painter.glass(canvas, pane, tone.bar, tone.ink, from, to);
        Steel.next(this);
    }
}
