from graph.schema import CONSTRAINTS, NODE_KEYS, RELATIONSHIPS


def test_every_node_has_a_uniqueness_constraint():
    for label, key in NODE_KEYS.items():
        assert any(f"(n:{label})" in c and f"n.{key} IS UNIQUE" in c for c in CONSTRAINTS)


def test_relationships_only_use_known_labels():
    for start, _, end in RELATIONSHIPS:
        assert start in NODE_KEYS and end in NODE_KEYS
