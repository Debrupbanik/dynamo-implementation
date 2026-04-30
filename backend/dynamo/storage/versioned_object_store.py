"""Re-export VersionedObject for storage module convenience."""
from dynamo.versioning.versioned_object import VersionedObject, Context

__all__ = ["VersionedObject", "Context"]
