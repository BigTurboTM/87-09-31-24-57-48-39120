package io.github.bigturbotm.installer;

/** Prints what the app says about problems: PrintWords CODE DETAIL [CODE DETAIL]... */
public final class PrintWords {
    public static void main(String[] args) {
        for (int i = 0; i < args.length; i += 2) System.out.println(new Problem(args[i], args[i + 1]).words());
    }
}
