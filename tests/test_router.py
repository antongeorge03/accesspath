import random

from accesspath.router import Graph


def random_graph(rng, n=60):
    nodes = [(i, 12.3 + rng.random() / 50, 51.3 + rng.random() / 50) for i in range(n)]
    edges = []
    for e in range(n * 3):
        a, b = rng.sample(range(n), 2)
        wheel = None if rng.random() < 0.2 else rng.choice([1.0, 1.1, 1.6, 2.5])
        edges.append((e, a, b, rng.random() * 300, wheel, 1.0))  # lengths below the straight line get corrected
    return Graph(nodes, edges)


def test_a_star_always_matches_dijkstra():
    rng, found = random.Random(7), 0
    for _ in range(40):
        g = random_graph(rng)
        for _ in range(10):
            a, b = rng.sample(range(60), 2)
            shut_n = set(rng.sample(range(60), 3)) - {a, b}
            shut_e = set(rng.sample(range(180), 5))
            fast = g.route(a, b, "wheelchair", shut_n, shut_e)
            sure = g.route(a, b, "wheelchair", shut_n, shut_e, estimate=False)
            assert (fast is None) == (sure is None)
            if fast:
                found += 1
                assert abs(fast.cost - sure.cost) < 1e-6
                assert not shut_e & {e for e, _ in fast.edges}
    assert found > 200


def test_same_start_and_end():
    assert random_graph(random.Random(1)).route(3, 3).edges == []
