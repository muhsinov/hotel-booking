# ADR-001: Start the hotel booking app as a modular monolith

Status: Accepted, 14 November 2026

## Context
One small team builds and releases the whole app. The hotel has four business areas (docs/contexts.md):
Rooms, Reservations, Payments and Notifications. The most important scenarios are S2 (no double booking)
and S3 (a failed message keeps the booking). Nothing needs to be released or scaled on its own yet.

## Decision
One app with four modules (hotel_booking/rooms, reservations, payments, notifications). Each module has a
public contract (its `__init__.py`) and internal code (`internal.py`). Reservations owns the booking rule.
Only `main.py` and the tests name internal classes. Three import-linter contracts in `pyproject.toml` stop
modules from using each other's internal code and keep the arrows pointing out of Reservations.

## Alternatives considered
Separate services for Payments and Notifications: independent releases and scaling, but network failures,
retries, more deployments and more monitoring, for a team that does not need any of that yet.

## Consequences
+ One build, one run, local method calls; S2 is checked in one place.
+ A forbidden import fails `lint-imports` (seen on purpose in P06 Step 7: "Contracts: 2 kept, 1 broken.").
- All modules are released together.
- The borders hold only while someone runs `lint-imports` (by hand today, in CI from P25).

## Revisit when
A module needs its own release schedule or its own scaling, measured, not guessed (L07/P13).
