package io.github.bigturbotm.installer;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Runs the installer without Android: RunInstall REGISTRY HELPER FOLDER BOOT-MENU SHA256 WANT [KILL-AT]
 *  Prints every root step. With KILL-AT, it dies instead of the root step with that number. Where the real helper restarts
 *  Android, it ends with 8 and prints whether the install would go on by itself. */
final class RunInstall {
    public static void main(String[] args) throws Exception {
        int killAt = args.length > 6 ? Integer.parseInt(args[6]) : -1;
        int[] count = {0}, lose = {Integer.parseInt(System.getenv().getOrDefault("LOSE", "0"))};
        Installer.Helper helper = step -> {
            if (count[0]++ == killAt) Runtime.getRuntime().halt(9);
            // Someone clears the app's folder in the middle of an install.
            if (step[0].equals("write") && lose[0]-- > 0)
                for (File file : new File(args[2]).listFiles()) file.delete();
            List<String> command = new ArrayList<>(List.of(args[1]));
            command.addAll(Arrays.asList(step));
            String answer;
            try {
                Process process = new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT).start();
                answer = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
            } catch (IOException e) {
                throw new Problem("root", e.toString());
            }
            System.out.println("step " + String.join(" ", step) + " -> " + answer.trim());
            if (step[0].equals("shrink") && answer.contains("changed=1")) {
                System.out.println("restarted " + Installer.restarted(new File(args[2])));
                System.out.flush();
                Runtime.getRuntime().halt(8);
            }
            return answer;
        };
        Installer.Backup backup = files -> {
            StringBuilder names = new StringBuilder();
            for (File file : files) names.append(' ').append(file.getName()).append('=').append(file.length());
            System.out.println("backup" + names);
        };
        Installer.Listener listener = new Installer.Listener() {
            @Override
            public void progress(String what, long done, long total) {
                if (done > total) throw new IllegalStateException(done + " of " + total);
            }

            @Override
            public boolean stopped() {
                return Files.exists(new File(args[2], "stop").toPath());
            }
        };
        Registry registry = new Registry(args[0], "someone/armada");
        registry.patience = 10;
        Installer installer = new Installer(registry, helper, backup, listener, new File(args[2]));
        try {
            installer.run(Long.parseLong(args[5]), new File(args[3]), args[4], "AYN Thor", "a");
            System.out.println("installed");
        } catch (Problem problem) {
            System.out.println("problem " + problem.code + ": " + problem.getMessage());
        }
    }
}
