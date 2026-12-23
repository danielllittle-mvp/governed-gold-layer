# 1. Gold models are views by default

## Status

Accepted.

## Context

Gold is read by several departments.  A stored copy must be refreshed, reconciled and owned, and it can fall out of step with silver.  A view avoids these costs, but it displays whatever silver contains and is calculated each time it is read.

## Decision

Every gold model begins as a view.  It becomes a table only when it is measurably too slow to query, and incremental only when it is measurably too slow to build.  A model that is not a view requires a record in this folder, named after the model, with the timings before and after the change.  The pull request check enforces this.

## Consequences

Because a view exposes silver immediately, bad data must be stopped earlier.  Each batch is checked before it reaches silver, and the dbt tests run after each load.

A later refund or stat correction changes a figure that was already reported.  This is accepted until a consumer requires a figure that does not change.
