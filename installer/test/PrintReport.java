package io.github.bigturbotm.installer;

/** Prints the rows for a helper's answer: PrintReport MODEL CHIP ANSWER HANDHELD.json... */
public final class PrintReport {
    public static void main(String[] args) throws java.io.IOException {
        java.util.Map<String, String> found = Report.parse(args[2]);
        if (found == null) {
            System.out.println("NO ANSWER");
            return;
        }
        java.util.List<Handheld> known = new java.util.ArrayList<>();
        for (int i = 3; i < args.length; i++) known.add(new Handheld(java.nio.file.Files.readString(java.nio.file.Path.of(args[i]))));
        Report report = new Report(known, args[0], args[1], found);
        for (Report.Row row : report.rows) System.out.println(row.state + "|" + row.title + "|" + row.text);
        System.out.println(report.advice());
        System.out.println(report.ready() ? "READY" : "NOT READY");
    }
}
