package io.github.bigturbotm.installer;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.RuntimeShader;
import android.graphics.Typeface;
import android.os.Build;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.view.View;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** The background: a ribbon of steel that waves under a sheet of acrylic. Panes of glass on it bend what is behind them. */
final class Steel extends View {
    /** The glass of buttons, the same as our desktop's, in both modes. */
    static final int GLASS = 0x9e202022;
    private static final long START = SystemClock.uptimeMillis();
    private static String source;

    private final Painter painter = new Painter(this);

    Steel(Context context) {
        super(context);
    }

    @Override
    protected void onDraw(Canvas canvas) {
        painter.acrylic(canvas);
        next(this);
    }

    /** Draws a view again soon, unless Android is set to show no animations. */
    static void next(View view) {
        if (ValueAnimator.areAnimatorsEnabled()) view.postInvalidateDelayed(33);
    }

    static Typeface font(Context context, String name) {
        return Typeface.createFromAsset(context.getAssets(), name + ".otf");
    }

    /** Draws the background or a pane of glass into one view. */
    static final class Painter {
        private final View view;
        private final float density;
        private final Tone tone;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int[] place = new int[2];
        /** Null before Android 13, where everything is drawn plainly. */
        private final RuntimeShader shader;

        Painter(View view) {
            this.view = view;
            tone = Tone.of(view.getContext());
            density = view.getResources().getDisplayMetrics().density;
            shader = Build.VERSION.SDK_INT >= 33 ? new RuntimeShader(source(view.getContext())) : null;
            paint.setShader(shader);
        }

        private static String source(Context context) {
            if (source == null) {
                try (InputStream in = context.getAssets().open("steel.agsl")) {
                    source = new String(in.readAllBytes(), StandardCharsets.UTF_8);
                } catch (IOException e) {
                    throw new IllegalStateException(e);
                }
            }
            return source;
        }

        private void set(String name, float... values) {
            shader.setFloatUniform(name, values);
        }

        private void color(String name, int color) {
            set(name, Color.red(color) / 255f, Color.green(color) / 255f, Color.blue(color) / 255f, Color.alpha(color) / 255f);
        }

        private void prepare() {
            view.getLocationOnScreen(place);
            DisplayMetrics screen = new DisplayMetrics();
            view.getDisplay().getRealMetrics(screen);
            set("origin", place[0], place[1]);
            set("size", screen.widthPixels / density, screen.heightPixels / density);
            set("density", density);
            set("dark", tone == Tone.DARK ? 1 : 0);
            // Beyond some hours the numbers would get too coarse for the graphics chip.
            set("t", 37 + (SystemClock.uptimeMillis() - START) % 14_400_000 / 1000f);
        }

        void acrylic(Canvas canvas) {
            if (shader == null) {
                canvas.drawColor(tone.plain);
                return;
            }
            prepare();
            set("glassy", 0);
            canvas.drawPaint(paint);
        }

        /** A pane of glass. `fill` colors the part between two places, which are counted in pixels from its left edge. */
        void glass(Canvas canvas, RectF pane, int tint, int fill, float from, float to) {
            if (shader == null) {
                float radius = Math.min(pane.height() / 2, 20 * density);
                paint.setColor(tint);
                canvas.drawRoundRect(pane, radius, radius, paint);
                canvas.save();
                Path shape = new Path();
                shape.addRoundRect(pane, radius, radius, Path.Direction.CW);
                canvas.clipPath(shape);
                paint.setColor(fill);
                canvas.drawRect(pane.left + from, pane.top, pane.left + to, pane.bottom, paint);
                canvas.restore();
                return;
            }
            prepare();
            set("glassy", 1);
            set("pane", (place[0] + pane.centerX()) / density, (place[1] + pane.centerY()) / density,
                pane.width() / 2 / density, pane.height() / 2 / density);
            // What starts at the very edge has no soft side there.
            set("filled", from <= 0 ? -9 : from / density, to <= 0 ? -9 : to / density);
            color("tint", tint);
            color("fill", fill);
            canvas.drawRect(pane.left - density, pane.top - density, pane.right + density, pane.bottom + density, paint);
        }
    }
}
