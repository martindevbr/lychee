// The same work as trees.lych: build and walk 40 binary trees of depth 16.
// A leaf is NULL, as Lychee's leaf is a shared constant; every node is freed after the walk.
// gcc -O2 trees.c -o trees
#include <stdio.h>
#include <stdlib.h>

typedef struct Node {
    struct Node *left, *right;
} Node;

static Node *make_tree(int d) {
    if (d == 0) return NULL;
    Node *n = malloc(sizeof *n);
    n->left = make_tree(d - 1);
    n->right = make_tree(d - 1);
    return n;
}

static long long count(const Node *t) {
    if (t == NULL) return 1;
    return 1 + count(t->left) + count(t->right);
}

static void free_tree(Node *t) {
    if (t == NULL) return;
    free_tree(t->left);
    free_tree(t->right);
    free(t);
}

int main(void) {
    long long total = 0;
    for (int i = 0; i < 40; i++) {
        Node *t = make_tree(16);
        total += count(t);
        free_tree(t);
    }
    printf("%lld\n", total);
    return 0;
}
