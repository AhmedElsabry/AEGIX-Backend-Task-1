"""Agreed vocabularies. Every request/response uses exactly these values."""
import enum


class Role(str, enum.Enum):
    admin = "admin"
    supervisor = "supervisor"
    field_worker = "field_worker"  # exists in the ERD; has no endpoints in v0.1


class CameraStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"


class ViolationType(str, enum.Enum):
    # Matches the ERD / class-diagram EventType enum, in snake_case.
    missing_ppe = "missing_ppe"
    zone_entry = "zone_entry"
    fall_indicator = "fall_indicator"  # reserved for the planned fall capability


class ViolationStatus(str, enum.Enum):
    new = "new"
    confirmed = "confirmed"
    false_alarm = "false_alarm"


class ReviewDecision(str, enum.Enum):
    """The only values a reviewer may set with PATCH /violations/{id}/status."""
    confirmed = "confirmed"
    false_alarm = "false_alarm"
