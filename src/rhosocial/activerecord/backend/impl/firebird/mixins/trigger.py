# src/rhosocial/activerecord/backend/impl/firebird/mixins/trigger.py
"""Firebird trigger DDL mixin."""


class FirebirdTriggerMixin:
    """Firebird keeps the core trigger statement shape.

    CREATE TRIGGER on Firebird is the SQL:1999 form the core ``TriggerMixin``
    already formats, so this mixin declares no formatter of its own. It stays
    in the mixin list, ahead of the core one, because that is where a
    Firebird-only trigger node would be declared if this backend grew one.
    """
