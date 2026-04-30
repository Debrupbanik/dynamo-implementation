"""
Reconciliation — Paper §4.4

Syntactic reconciliation: automatic, based on vector clocks.
Semantic reconciliation: application-specific (e.g., merge shopping carts).
"""

from __future__ import annotations

from dynamo.versioning import VersionedObject


def syntactic_reconcile(versions: list[VersionedObject]) -> list[VersionedObject]:
    """
    Remove versions that are ancestors of others. Return only
    causally unrelated "leaf" versions.

    Paper §4.4: "Most of the time, new versions subsume the previous
    version(s), and the system itself can determine the authoritative
    version (syntactic reconciliation). However, version branching may
    happen, in the presence of failures combined with concurrent updates,
    resulting in conflicting versions of an object."

    Returns:
      - 1 version → no conflict, return it
      - multiple versions → conflict, return all for app-level reconciliation
    """
    if len(versions) <= 1:
        return versions

    # Keep only versions that are NOT dominated by any other version
    result = []
    for i, v in enumerate(versions):
        is_dominated = False
        for j, other in enumerate(versions):
            if i != j and other.clock.descends(v.clock) and not v.clock.descends(other.clock):
                # 'other' descends from v, meaning v is an ancestor → drop v
                is_dominated = True
                break
        if not is_dominated:
            result.append(v)

    return result


def last_write_wins(versions: list[VersionedObject]) -> VersionedObject:
    """
    Paper §6: "Timestamp based reconciliation... the object with the
    largest physical timestamp value is chosen as the correct version."
    Used by services like session management.
    """
    return max(versions, key=lambda v: v.timestamp)


def merge_values(versions: list[VersionedObject]) -> VersionedObject:
    """
    Shopping cart style merge — union of all values.

    Paper §4.4: "the application that maintains customer shopping carts
    can choose to 'merge' the conflicting versions and return a single
    unified shopping cart."
    """
    if len(versions) == 1:
        return versions[0]

    # Merge by concatenating values (application-specific)
    merged_value = b"|".join(v.value for v in versions)

    # Merge all vector clocks
    merged_clock = versions[0].clock
    for v in versions[1:]:
        merged_clock = merged_clock.merge(v.clock)

    return VersionedObject(
        key=versions[0].key,
        value=merged_value,
        clock=merged_clock,
    )
