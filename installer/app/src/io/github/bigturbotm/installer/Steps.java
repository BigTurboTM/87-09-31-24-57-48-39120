package io.github.bigturbotm.installer;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/** Has the root service run the helper's steps. */
final class Steps implements Installer.Helper {
    /** Runs a command as root and returns what it printed. */
    interface Service {
        String run(String command) throws Problem;
    }

    private final String program;
    private final File folder;
    private final Service service;

    /** The folder is where a step's details are kept while it runs. */
    Steps(String program, File folder, Service service) {
        this.program = program;
        this.folder = folder;
        this.service = service;
    }

    /** The service cuts off long commands, so the details go into a file, a line each. */
    @Override
    public String run(String... step) throws Problem {
        File details = null;
        try {
            details = File.createTempFile("step", "", folder);
            Files.write(details.toPath(), (String.join("\n", step) + "\nend\n").getBytes(StandardCharsets.UTF_8));
            return service.run(program + " @" + details);
        } catch (IOException e) {
            throw new Problem("app", e.toString());
        } finally {
            if (details != null) details.delete();
        }
    }
}
