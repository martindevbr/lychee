import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class Report {
    record Order(String name, String city, int amount) {}

    static Order parse(String line) {
        String[] p = line.split(",");
        if (p.length != 3) {
            throw new IllegalArgumentException("bad line: " + line);
        }
        return new Order(p[0], p[1], Integer.parseInt(p[2]));
    }

    public static void main(String[] args) {
        String text = "ann,paris,120\nbob,rome,80\ncid,paris,30\ndan,oslo,200\nbad line";
        List<Order> orders = new ArrayList<>();
        for (String line : text.split("\n")) {
            try {
                orders.add(parse(line));
            } catch (IllegalArgumentException e) {
                continue;
            }
        }
        Map<String, Integer> byCity = new LinkedHashMap<>();
        for (Order o : orders) {
            byCity.merge(o.city(), o.amount(), Integer::sum);
        }
        List<String> cities = new ArrayList<>(byCity.keySet());
        cities.sort(Comparator.comparingInt(c -> -byCity.get(c)));
        orders.sort(Comparator.comparingInt(o -> -o.amount()));
        List<String> top = orders.stream().limit(3).map(Order::name).toList();
        long big = orders.stream().filter(o -> o.amount() > 100).count();
        int avg = orders.stream().mapToInt(Order::amount).sum() / orders.size();
        System.out.println(cities + " " + top + " " + big + " " + avg);
    }
}
