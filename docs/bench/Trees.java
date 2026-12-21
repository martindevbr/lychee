// The same work as trees.lych, with a sealed interface and records. The leaf is one shared
// instance, as in Lychee. javac Trees.java; java Trees
public class Trees {
    sealed interface Tree permits Leaf, Node {}
    record Leaf() implements Tree {}
    record Node(Tree left, Tree right) implements Tree {}

    static final Leaf LEAF = new Leaf();

    static Tree makeTree(int d) {
        if (d == 0) return LEAF;
        return new Node(makeTree(d - 1), makeTree(d - 1));
    }

    static long count(Tree t) {
        return switch (t) {
            case Leaf l -> 1;
            case Node(Tree a, Tree b) -> 1 + count(a) + count(b);
        };
    }

    public static void main(String[] args) {
        long total = 0;
        for (int i = 0; i < 40; i++) {
            Tree t = makeTree(16);
            total += count(t);
        }
        System.out.println(total);
    }
}
