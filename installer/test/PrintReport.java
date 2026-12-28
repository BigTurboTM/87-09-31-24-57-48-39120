package io.github.bigturbotm.installer;

/** Prints the rows for a helper's answer: PrintReport MODEL CHIP ANSWER */
public final class PrintReport {
    public static void main(String[] args) {
        java.util.Map<String, String> found = Report.parse(args[2]);
        if (found == null) {
            System.out.println("NO ANSWER");
            return;
        }
        Report report = new Report(args[0], args[1], found);
        for (Report.Row row : report.rows) System.out.println(row.state + "|" + row.title + "|" + row.text);
        System.out.println(report.ready() ? "READY" : "NOT READY");
    }
}
