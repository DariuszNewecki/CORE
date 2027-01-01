-- 20270101_deepseek_flash_rate.sql
--
-- Adds the price of deepseek-flash to core.llm_resource_rates, and corrects the
-- price of deepseek-chat from this day on.
--
-- BACKGROUND
--
-- DeepSeek answers a call to deepseek-chat as deepseek-flash, but CORE still
-- counted it at the old USD 0.14 input / USD 0.28 output. A call without a
-- price blocks further orders and test generation for the rest of the UTC day,
-- so the price of deepseek-flash must be here before a model is switched to it.
--
-- Source, read 2027-01-01: per million tokens USD 0.15 input (not cached) and
-- USD 0.60 output off-peak, double that at peak hours. The table holds one
-- price per model, so the peak price is used: CORE never counts too little.
-- https://api-docs.deepseek.com/quick_start/pricing
--
-- Calls logged before this migration keep the cost they were logged with.
-- Re-running is a no-op.
--
-- To undo, in a later migration:
--   DELETE FROM core.llm_resource_rates
--    WHERE model_snapshot IN ('deepseek-flash', 'deepseek-chat')
--      AND effective_from = '2027-01-01 00:00:00+00';

BEGIN;

INSERT INTO core.llm_resource_rates
    (model_snapshot, input_per_mtok, output_per_mtok, effective_from)
VALUES
    ('deepseek-flash', 0.300000, 1.200000, '2027-01-01 00:00:00+00'),
    ('deepseek-chat',  0.300000, 1.200000, '2027-01-01 00:00:00+00')
ON CONFLICT (model_snapshot, effective_from) DO NOTHING;

COMMIT;
