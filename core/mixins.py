"""Shared model bases/mixins for all apps."""

import uuid

from django.db import models


class UuidPrimaryKeyModel(models.Model):
    """UUID primary key for externally-addressable tables.

    Any row a client can ever see, link, bookmark, or delete gets an
    opaque, non-sequential id — kills IDOR-enumeration by construction
    and lets ids be generated outside a single database (future sharding
    / offline-mobile create). Internal, high-volume, FK-heavy tables
    (attempt logs, points ledger, options) keep BigAutoField: a UUID
    there would 4x every index for zero gain.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True
