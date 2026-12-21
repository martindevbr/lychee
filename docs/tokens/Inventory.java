import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

public class Inventory {
    static final int LIMIT = 3;

    record Item(String name, int qty) {}

    static int total(List<Item> items) {
        return items.stream().mapToInt(Item::qty).sum();
    }

    static Optional<Item> findItem(List<Item> items, String name) {
        return items.stream().filter(it -> it.name().equals(name)).findFirst();
    }

    static Item parseItem(String line) {
        String[] parts = line.split("=");
        if (parts.length != 2) {
            throw new IllegalArgumentException("bad line: " + line);
        }
        return new Item(parts[0].trim(), Integer.parseInt(parts[1].trim()));
    }

    public static void main(String[] args) {
        String data;
        try {
            data = Files.readString(Path.of("stock.txt"));
        } catch (IOException e) {
            data = "nuts=4\nbolts=9";
        }
        List<Item> items = new ArrayList<>();
        for (String line : data.split("\n")) {
            try {
                items.add(parseItem(line));
            } catch (IllegalArgumentException e) {
                System.out.println("skipped: " + e.getMessage());
            }
        }
        findItem(items, "bolts").ifPresent(b -> System.out.println("bolts: " + b.qty()));
        System.out.println("total=" + total(items) + " over_limit=" + (total(items) > LIMIT));
    }

    // No test framework in the standard library: run with java -ea and call it.
    static void testTotal() {
        assert total(List.of(new Item("a", 2), new Item("b", 3))) == 5;
        assert parseItem("x = 7").qty() == 7;
    }
}
