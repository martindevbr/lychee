// The same work as numbers.lych. javac Numbers.java; java Numbers
public class Numbers {
    static long fib(long n) {
        if (n < 2) return n;
        return fib(n - 1) + fib(n - 2);
    }

    public static void main(String[] args) {
        System.out.println(fib(38));
        long[] xs = new long[5000000];
        for (int i = 0; i < xs.length; i++) xs[i] = (long) i * 7 % 1000;
        long total = 0;
        for (int r = 0; r < 20; r++) {
            for (long x : xs) total += x;
        }
        System.out.println(total);
    }
}
