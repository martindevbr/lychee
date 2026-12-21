// The same as parallel.lych: primes below 10 million by trial division, split over threads.
// javac Parallel.java; java Parallel [threads]
import java.util.concurrent.LinkedBlockingQueue;

public class Parallel {
    static final long LIMIT = 10_000_000;
    static final long SLICES = 64;

    static boolean isPrime(long n) {
        if (n < 2) return false;
        if (n % 2 == 0) return n == 2;
        for (long d = 3; d * d <= n; d += 2) {
            if (n % d == 0) return false;
        }
        return true;
    }

    static long work(long first, long step) {
        long count = 0;
        for (long s = first; s < SLICES; s += step) {
            for (long n = s * LIMIT / SLICES; n < (s + 1) * LIMIT / SLICES; n++) {
                if (isPrime(n)) count++;
            }
        }
        return count;
    }

    public static void main(String[] args) throws InterruptedException {
        int threads = args.length > 0 ? Integer.parseInt(args[0]) : Runtime.getRuntime().availableProcessors();
        LinkedBlockingQueue<Long> out = new LinkedBlockingQueue<>();
        for (int t = 0; t < threads; t++) {
            long first = t;
            Thread.ofPlatform().start(() -> out.add(work(first, threads)));
        }
        long total = 0;
        for (int t = 0; t < threads; t++) total += out.take();
        System.out.println(total);
    }
}
