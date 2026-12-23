-- 20261223_896_blackboard_subject_prefix_index.sql
--
-- Lets `subject LIKE 'prefix%'` on core.blackboard_entries use an index (#896).
--
-- BACKGROUND
--
-- idx_blackboard_subject_status is a plain btree. Under a non-C collation
-- (en_US.utf8) a plain btree cannot serve a LIKE prefix, so every prefix
-- query without a selective status filter read the whole table.
-- text_pattern_ops compares character by character and can; status is the
-- second column so a query on both stays inside the index.
--
-- The build locks the table against writes while it runs.

BEGIN;

CREATE INDEX idx_blackboard_subject_prefix
    ON core.blackboard_entries USING btree (subject text_pattern_ops, status);

COMMIT;
