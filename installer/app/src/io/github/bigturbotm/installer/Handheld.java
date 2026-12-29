package io.github.bigturbotm.installer;

import java.util.List;
import java.util.Locale;
import java.util.Map;

/** What the app has to know about a kind of handheld. There is a file for each in installer/handhelds. */
final class Handheld {
    final String name, deviceTree, bootMenu, bootMenuSha256;
    private final String model, chip;

    Handheld(String json) {
        Map<?, ?> map = (Map<?, ?>) Json.parse(json);
        name = (String) map.get("name");
        model = (String) map.get("model_contains");
        chip = (String) map.get("chip_contains");
        deviceTree = (String) map.get("device_tree");
        bootMenu = (String) map.get("boot_menu");
        bootMenuSha256 = (String) map.get("boot_menu_sha256");
    }

    /** The one that this is, or null. */
    static Handheld find(List<Handheld> all, String model, String chip) {
        for (Handheld one : all)
            if (model.toLowerCase(Locale.ROOT).contains(one.model) && chip.contains(one.chip)) return one;
        return null;
    }

    static String names(List<Handheld> all) {
        StringBuilder names = new StringBuilder();
        for (Handheld one : all) names.append(names.length() == 0 ? "" : ", ").append(one.name);
        return names.toString();
    }
}
