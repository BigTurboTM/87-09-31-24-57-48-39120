package io.github.bigturbotm.installer;

import android.content.Context;
import android.content.res.Configuration;

/** The colors in Android's light mode and in its dark one. */
enum Tone {
    LIGHT(0xff1d1d1f, 0xeb1e2126, 0xffd2d6db, 0x24000000, 0x38ffffff, 0x291d1d1f, 0xff0a7a2f, 0xff8a5a00, 0xff9c2019),
    DARK(0xffffffff, 0xc7ebebf5, 0xff25282b, 0x24ffffff, 0x9e202022, 0x3dffffff, 0xff30d158, 0xffffd60a, 0xffff6961);

    /** The texts, the lesser ones, what stands in for the background, and the lines between rows. */
    final int ink, dim, plain, line;
    /** The glass of a card and of a progress bar. */
    final int card, bar;
    /** The marks of the check's rows. */
    final int good, note, bad;

    Tone(int ink, int dim, int plain, int line, int card, int bar, int good, int note, int bad) {
        this.ink = ink;
        this.dim = dim;
        this.plain = plain;
        this.line = line;
        this.card = card;
        this.bar = bar;
        this.good = good;
        this.note = note;
        this.bad = bad;
    }

    static Tone of(Context context) {
        return of(context.getResources().getConfiguration());
    }

    static Tone of(Configuration configuration) {
        return (configuration.uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES ? DARK : LIGHT;
    }
}
