// The same work as pipeline.lych, with records, streams, lambdas, a generic method and the
// stable List.sort. javac Pipeline.java; java Pipeline
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.function.BiPredicate;

public class Pipeline {
    record Order(long id, long price, long qty) {}

    record Pair<A, B>(A a, B b) {}

    static <T> T best(List<T> xs, BiPredicate<T, T> better) {
        T b = xs.get(0);
        for (T x : xs) {
            if (better.test(x, b)) b = x;
        }
        return b;
    }

    public static void main(String[] args) {
        int n = 2_000_000;
        List<Order> orders = new ArrayList<>();
        long seed = 7;
        for (int i = 0; i < n; i++) {
            seed = (seed * 1103515245L + 12345) % 2147483648L;
            orders.add(new Order(i, seed % 1000, seed / 1000 % 10));
        }
        long limit = 500;
        List<Order> big = new ArrayList<>(orders.stream().filter(o -> o.price() > limit).toList());
        List<Long> totals = big.stream().map(o -> o.price() * o.qty()).toList();
        long total = totals.stream().reduce(0L, (acc, t) -> acc + t);
        big.sort(Comparator.comparingLong(Order::price));
        Order top = best(big, (x, y) -> x.qty() * x.price() > y.qty() * y.price());
        Pair<Integer, Long> p = new Pair<>(big.size(), total);
        System.out.println(p.a() + " " + p.b() + " " + big.get(0).price() + " " + big.get(big.size() - 1).price() + " " + top.id());
    }
}
