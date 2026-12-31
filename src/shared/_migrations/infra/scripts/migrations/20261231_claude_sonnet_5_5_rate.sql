-- 20261231_claude_sonnet_5_5_rate.sql
--
-- Adds the price of claude-sonnet-5-5 to core.llm_resource_rates.
--
-- BACKGROUND
--
-- Sonnet calls moved to claude-sonnet-5-5 without a rate row, so its calls are
-- logged with cost_estimate NULL (1,317 of them on 2026-12-22). A call without
-- a price blocks further orders and test generation for the rest of the UTC day.
--
-- Source, read 2026-12-31: USD 2 per million input tokens, USD 10 per million
-- output tokens (base price, no cache pricing).
-- https://platform.claude.com/docs/en/about-claude/pricing
--
-- effective_from is the day of this change: calls logged before it stay
-- without a price. Re-running is a no-op.
--
-- To undo, in a later migration:
--   DELETE FROM core.llm_resource_rates
--    WHERE model_snapshot = 'claude-sonnet-5-5'
--      AND effective_from = '2026-12-31 00:00:00+00';

BEGIN;

INSERT INTO core.llm_resource_rates
    (model_snapshot, input_per_mtok, output_per_mtok, effective_from)
VALUES ('claude-sonnet-5-5', 2.000000, 10.000000, '2026-12-31 00:00:00+00')
ON CONFLICT (model_snapshot, effective_from) DO NOTHING;

COMMIT;
