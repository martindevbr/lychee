// The same work as words.lych. javac Words.java; java Words
import java.util.HashMap;

public class Words {
    public static void main(String[] args) {
        String[] words = {"alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"};
        HashMap<String, Integer> counts = new HashMap<>();
        long total = 0;
        for (int i = 0; i < 300000; i++) {
            String line = words[i % 8] + " " + words[(i * 7) % 8] + " " + (i % 100) + " " + words[(i / 3) % 8];
            for (String w : line.split(" ")) {
                counts.merge(w, 1, Integer::sum);
                total += w.toUpperCase().length();
            }
        }
        System.out.println(total + " " + counts.size() + " " + counts.get("alpha"));
    }
}
