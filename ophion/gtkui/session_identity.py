"""Session lookup keys without confusing temporary connections with inventory."""
from __future__ import annotations


def same_host(a, b) -> bool:
    if a is None or b is None:
        return False
    left, right = getattr(a, "temporary_identity", ""), getattr(b, "temporary_identity", "")
    if left or right:
        return bool(left and right and left == right)
    return (a.parent_group, a.child_group, a.alias) == (b.parent_group, b.child_group, b.alias)
