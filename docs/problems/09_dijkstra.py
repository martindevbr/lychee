"""Shortest paths from one node with a priority queue, on a generated graph."""
from heapq import heappop, heappush
from math import inf


def next_seed(s):
    return (s * 1103515245 + 12345) % 2147483648


def dijkstra(graph, source):
    dist = [inf] * len(graph)
    prev = [-1] * len(graph)
    dist[source] = 0
    heap = [(0, source)]
    while heap:
        d, u = heappop(heap)
        if d > dist[u]:
            continue
        for v, cost in graph[u]:
            nd = d + cost
            if nd < dist[v]:
                dist[v] = nd
                prev[v] = u
                heappush(heap, (nd, v))
    return dist, prev


def path_to(prev, target):
    path = []
    v = target
    while v != -1:
        path.append(v)
        v = prev[v]
    return path[::-1]


def test_small_graph():
    g = [[(1, 7), (2, 2)], [(3, 1)], [(1, 3)], [], []]
    dist, prev = dijkstra(g, 0)
    assert dist == [0, 5, 2, 6, inf]
    assert path_to(prev, 3) == [0, 2, 1, 3]
    assert path_to(prev, 0) == [0]


if __name__ == "__main__":
    n = 20000
    graph = []
    s = 99
    # A ring keeps every node reachable; the other 80,000 edges are random.
    for i in range(n):
        s = next_seed(s)
        graph.append([((i + 1) % n, (s >> 8) % 1000000 + 1)])
    for _ in range(80000):
        a = next_seed(s)
        b = next_seed(a)
        s = next_seed(b)
        graph[(a >> 8) % n].append(((b >> 8) % n, (s >> 8) % 1000000 + 1))
    dist, prev = dijkstra(graph, 0)
    for v in (1, 100, 5000, 10000, 19999):
        print(f"distance to {v}: {dist[v]}")
    print(f"farthest: {max(dist)}")
    path = path_to(prev, 19999)
    print(f"path to 19999 ({len(path) - 1} edges):", *path)
