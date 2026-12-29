from __future__ import annotations

from unittest.mock import MagicMock, patch

from shared.infrastructure.intent.operational_config import load_operational_config


# ID: c4b5afe9-c8a7-4432-ac39-b2d12a9406fd
def test_load_operational_config():
    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = "enforcement/config/operational_config.yaml"
    mock_repo.load_document.return_value = {}

    expected_config = MagicMock()

    with (
        patch(
            "shared.infrastructure.intent.operational_config.get_intent_repository",
            return_value=mock_repo,
        ),
        patch(
            "shared.infrastructure.intent.operational_config._load_from_sec",
            return_value=expected_config,
        ) as mock_load_from_sec,
    ):
        result = load_operational_config()

    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/operational_config.yaml"
    )
    mock_repo.load_document.assert_called_once_with(
        "enforcement/config/operational_config.yaml"
    )
    assert mock_load_from_sec.call_args[0][0] == {}
    assert result is expected_config


from shared.infrastructure.intent.operational_config import OperationalConfig


# ID: cc642252-9362-49df-b8f6-df221e8bc95b
def test_OperationalConfig():
    cfg = OperationalConfig()

    assert isinstance(cfg, OperationalConfig)

    # Core sections are populated with their default config objects
    assert cfg.llm is not None
    assert cfg.embedding is not None
    assert cfg.chunking is not None
    assert cfg.workers is not None
    assert cfg.blackboard is not None

    # Default factories produce distinct instances per config
    other = OperationalConfig()
    assert cfg.llm is not other.llm
    assert cfg.workers is not other.workers


# ID: b21477f1-1216-4b39-a7f7-516a112025c3
def test_WorkersConfig():
    from shared.infrastructure.intent.operational_config import WorkersConfig

    config = WorkersConfig()

    assert config.call_site_rewriter is not None
    assert config.doc_writer is not None
    assert config.doc_worker is not None
    assert config.prompt_artifact_writer is not None
    assert config.prompt_extractor is not None
    assert config.capability_tagger is not None
    assert config.proposal_consumer is not None
    assert config.violation_executor is not None
    assert config.violation_remediator is not None
    assert config.worker_shop is not None
    assert config.proposal_pipeline_shop is not None
    assert config.test_remediator is not None
    assert config.test_runner_sensor is not None
    assert config.intent_inspector is not None
    assert config.observer is not None
    assert config.coherence_sensor is not None
    assert config.var_tmp_janitor is not None
    assert config.canary_janitor is not None


from shared.infrastructure.intent.operational_config import WorkerCanaryJanitorConfig


# ID: 0cf6be2d-0825-42ff-9026-b35527fb72bf
def test_WorkerCanaryJanitorConfig():
    config = WorkerCanaryJanitorConfig()

    assert config.retention_seconds == 3600
    assert config.max_reap_per_run == 50


import dataclasses

import pytest

from shared.infrastructure.intent.operational_config import WorkerVarTmpJanitorConfig


# ID: 5e523449-9727-4776-b273-ca9698989a6b
def test_WorkerVarTmpJanitorConfig():
    config = WorkerVarTmpJanitorConfig()
    assert config.retention_days == 7
    assert config.max_reap_per_run == 200

    # Class-level defaults remain intact
    assert WorkerVarTmpJanitorConfig.retention_days == 7
    assert WorkerVarTmpJanitorConfig.max_reap_per_run == 200

    # The config is immutable (frozen dataclass): direct assignment must fail
    with pytest.raises(dataclasses.FrozenInstanceError):
        config.retention_days = 14

    # A new instance can be constructed with overridden values
    overridden = WorkerVarTmpJanitorConfig(retention_days=14, max_reap_per_run=50)
    assert overridden.retention_days == 14
    assert overridden.max_reap_per_run == 50


from shared.infrastructure.intent.operational_config import WorkerCoherenceSensorConfig


# ID: 52467a48-d00e-4012-a10d-13a642f7e0a3
def test_WorkerCoherenceSensorConfig():
    config = WorkerCoherenceSensorConfig()
    assert config.lookback_seconds == 7200
    assert isinstance(config.lookback_seconds, int)


from shared.infrastructure.intent.operational_config import WorkerObserverConfig


# ID: 4f2a3eb4-2bf7-4627-96da-59434855943a
def test_WorkerObserverConfig():
    config = WorkerObserverConfig()
    assert config.stale_threshold_seconds == 3600
    custom = WorkerObserverConfig(stale_threshold_seconds=120)
    assert custom.stale_threshold_seconds == 120


from shared.infrastructure.intent.operational_config import WorkerIntentInspectorConfig


# ID: 015920dc-46df-4154-921d-3781114eacf7
def test_WorkerIntentInspectorConfig():
    config = WorkerIntentInspectorConfig()

    assert config.alignment_batch == 20
    assert WorkerIntentInspectorConfig.alignment_batch == 20


from shared.infrastructure.intent.operational_config import LLMConfig


# ID: 4961b060-8dc9-4a19-be8f-89b7e11003e7
def test_LLMConfig():
    config = LLMConfig()

    assert config.default_max_tokens == 4096
    assert config.default_max_length == 4096
    assert config.http_timeout_sec == 60
    assert config.request_timeout_sec == 300
    assert config.provider_timeout_sec == 180


# ID: 059beffa-f87f-4243-8062-6dd4fe2ce522
def test_EmbeddingConfig():
    from shared.infrastructure.intent.operational_config import EmbeddingConfig

    cfg = EmbeddingConfig()

    assert cfg.chunk_size == 512
    assert cfg.chunk_overlap == 50
    assert cfg.max_chars == 20000
    assert cfg.provider_request_timeout_sec == 120.0
    assert cfg.provider_connect_timeout_sec == 10.0
    assert cfg.utils_request_timeout_sec == 30.0


# ID: 112193bd-26c7-4156-9480-10d0c5054458
def test_ChunkingConfig():
    from shared.infrastructure.intent.operational_config import ChunkingConfig

    config = ChunkingConfig()
    assert config.max_chunk_chars == 1500


from shared.infrastructure.intent.operational_config import BlackboardConfig


# ID: a3d78f8f-97c2-421f-83b9-78ea5e1ca1f9
def test_BlackboardConfig():
    config = BlackboardConfig()
    assert config.sla_default_seconds == 3600
    assert config.telemetry_ttl_days == 7
    assert config.telemetry_subject_prefixes == ("loop_hold.sample::",)
    assert config.delegate_finding_ttl_days == 7
    assert config.delegate_finding_subjects == (
        "coherence.violation_executor.blast_bound",
        "coherence.repo_artifacts.drift",
    )
    assert config.sweep_batch_max == 500
    assert config.reclaim_cap_n == 3
    assert config.remediation_cap_n == 3
    assert config.telemetry_keep_last_per_worker == 100
    assert config.history_ttl_days == 30
    assert config.history_entry_types == ("heartbeat", "report")
    assert config.history_keep_prefixes == ("thesis.measures::",)
    assert config.history_batch_max == 20000


from shared.infrastructure.intent.operational_config import HealthLogConfig


# ID: a038b4de-45f3-4d4a-9998-f95f206dbbe8
def test_HealthLogConfig():
    config = HealthLogConfig()

    assert config.stale_threshold_seconds == 3600
    assert config.convergence_rolling_window == 30
    assert HealthLogConfig.stale_threshold_seconds == 3600
    assert HealthLogConfig.convergence_rolling_window == 30


from shared.infrastructure.intent.operational_config import DaemonConfig


# ID: c0f2ee0c-c1b1-4de2-b62a-9d657ac62edc
def test_DaemonConfig():
    cfg1 = DaemonConfig()

    assert cfg1.one_shot_interval_sec == 300
    assert cfg1.slow_callback_duration_sec == 0.1
    assert cfg1.set_debug is False
    assert cfg1.startup_jitter_cap_sec == 30
    assert cfg1.systemctl_timeout_sec == 30.0
    assert cfg1.stale_code_escalation_minutes == 30


from shared.infrastructure.intent.operational_config import ProposalsConfig


# ID: 416adef8-aa7d-4090-8b75-089d2f2dda50
def test_ProposalsConfig():
    config = ProposalsConfig()
    assert config.list_limit == 100
    assert config.pending_limit == 50


from shared.infrastructure.intent.operational_config import ConsequenceLogConfig


# ID: ab9b2abe-a60e-40e3-a169-e87bf9ec37c4
def test_ConsequenceLogConfig():
    config = ConsequenceLogConfig()
    assert config.default_lookback_seconds == 3600


from shared.infrastructure.intent.operational_config import LogMaintenanceConfig


# ID: 7eed61c1-7f2a-4b45-89dd-ed6d9344ecf2
def test_LogMaintenanceConfig():
    config = LogMaintenanceConfig()
    assert config.advance_months == 3

    custom = LogMaintenanceConfig(advance_months=6)
    assert custom.advance_months == 6


from shared.infrastructure.intent.operational_config import AuditConfig


# ID: 94830a4e-8132-418d-954d-1d5a432ff54a
def test_AuditConfig():
    config = AuditConfig()

    assert config.llm_gate_verdict_cache_ttl_days == 30
    assert config.llm_gate_cache_staleness_threshold_seconds == 3600


from shared.infrastructure.intent.operational_config import CoverageConfig


# ID: 514510db-ff0c-4ca7-bce9-5740fcb5096a
def test_CoverageConfig():
    cfg = CoverageConfig()

    assert cfg.gap_threshold_pct == 75.0
    assert cfg.warn_pct == 75
    assert cfg.low_bucket_pct == 50
    assert cfg.gap_list_limit == 10
    assert cfg.collect_timeout_sec == 120
    assert cfg.full_run_timeout_sec == 300
    assert cfg.quality_min_pct == 75
    assert cfg.watcher_required_pct == 75.0
    assert cfg.watcher_rescan_hours == 24
    assert cfg.batch_remediation_threshold_pct == 75.0
    assert cfg.batch_remediation_partial_success_pct == 50
    assert cfg.single_file_target_pct == 75.0


from shared.infrastructure.intent.operational_config import WorkflowGateConfig


# ID: bbb62106-429f-4876-9519-dbb57ed2c8ce
def test_WorkflowGateConfig():
    config = WorkflowGateConfig()

    assert config.linter_timeout_sec == 30.0
    assert config.quality_timeout_sec == 60.0
    assert config.ruff_format_timeout_sec == 60.0
    assert config.import_timeout_sec == 60.0

    custom = WorkflowGateConfig(
        linter_timeout_sec=5.0,
        quality_timeout_sec=10.0,
        ruff_format_timeout_sec=15.0,
        import_timeout_sec=20.0,
    )
    assert custom.linter_timeout_sec == 5.0
    assert custom.quality_timeout_sec == 10.0
    assert custom.ruff_format_timeout_sec == 15.0
    assert custom.import_timeout_sec == 20.0


from shared.infrastructure.intent.operational_config import ContextConfig


# ID: eaa64e32-36fc-4332-8c72-15fd8ab5ff7f
def test_ContextConfig():
    cfg = ContextConfig()
    assert cfg.score_target_file == 100
    assert cfg.score_target_path == 80
    assert cfg.score_target_symbol == 120
    assert cfg.score_has_content == 30
    assert cfg.vector_top_k == 10
    assert cfg.db_provider_max_items == 100
    assert cfg.token_estimate_overhead == 300
    assert cfg.cache_ttl_hours == 24
    assert cfg.db_recent_packets_limit == 10


from shared.infrastructure.intent.operational_config import HealthConfig


# ID: 12208faf-45c7-4f0a-b13d-e1328fca1fd8
def test_HealthConfig():
    config = HealthConfig()

    assert config.worker_alive_threshold_sec == 600
    assert config.worker_warn_threshold_sec == 3600
    assert config.long_lookback_hours == 24
    assert config.medium_lookback_minutes == 60
    assert config.short_lookback_minutes == 30
    assert config.recent_lookback_minutes == 10
    assert config.worker_lease_renew_interval_sec == 240
    assert config.worker_lease_renew_interval_sec < config.worker_alive_threshold_sec


from shared.infrastructure.intent.operational_config import TestingConfig


# ID: fb86d3a2-eca3-44a7-8311-ec20aa9b5e68
def test_TestingConfig():
    config = TestingConfig()

    assert config.pytest_collection_timeout_sec == 30
    assert config.pytest_execution_timeout_sec == 300
    assert config.sandbox_timeout_sec == 30
    assert config.executor_timeout_sec == 60
    assert config.metrics_timeout_sec == 30
    assert config.simple_gen_timeout_sec == 20.0
    assert config.context_aware_gen_timeout_sec == 15.0
    assert config.max_failures == 10
    assert config.snippet_max_lines == 20

    # Instances can be constructed with independent overrides (frozen dataclass)
    custom = TestingConfig(max_failures=3, simple_gen_timeout_sec=42.5)
    assert custom.max_failures == 3
    assert custom.simple_gen_timeout_sec == 42.5
    assert TestingConfig.max_failures == 10


from shared.infrastructure.intent.operational_config import StrategySelectorConfig


# ID: e23e6a8e-5769-4a87-8d5d-be67564e8dd9
def test_StrategySelectorConfig():
    config = StrategySelectorConfig()

    assert config.min_recommended_score == 15
    assert config.score_role_preferred == 25
    assert config.score_role_discouraged == 25
    assert config.score_generalized_match == 16
    assert config.score_rule_preferred == 12
    assert config.score_rule_discouraged == 12
    assert config.score_size_bonus == 10
    assert config.score_size_penalty == 10
    assert config.score_strong_split == 14
    assert config.score_cluster_count_bonus == 8
    assert config.score_cluster_count_penalty == 8
    assert config.score_constraint_role_bonus == 9
    assert config.score_constraint_role_penalty == 8
    assert config.score_conservatism_bias_bonus == 8
    assert config.score_conservatism_structural_bonus == 5
    assert config.large_file_lines == 400
    assert config.small_file_lines == 200
    assert config.strong_split_lines == 450


from shared.infrastructure.intent.operational_config import AnalyzersConfig


# ID: e7807403-25e1-4d80-8994-f942713de44e
def test_AnalyzersConfig():
    cfg = AnalyzersConfig()

    assert cfg.file_complexity_high_threshold == 15
    assert cfg.class_methods_high_threshold == 10
    assert cfg.function_body_high_threshold == 25
    assert cfg.function_body_low_threshold == 10
    assert cfg.max_file_lines == 400
    assert cfg.max_function_lines == 50
    assert cfg.max_module_lines == 400


from shared.infrastructure.intent.operational_config import ModularityConfig


# ID: 17a88834-cac0-4aec-a7e2-cf3be89bac83
def test_ModularityConfig():
    config = ModularityConfig()
    assert config.split_confidence_threshold == 0.75


from shared.infrastructure.intent.operational_config import RefactorConfig


# ID: b2ee4dcf-2e77-4088-b71e-60d841b729a7
def test_RefactorConfig():
    config = RefactorConfig()

    assert config.responsibilities_threshold == 20
    assert config.cohesion_threshold == 12
    assert config.coupling_threshold == 10
    assert config.loc_threshold == 400


from shared.infrastructure.intent.operational_config import ClarityConfig


# ID: fca926b5-668a-4424-aed6-30b521f742a4
def test_ClarityConfig():
    config = ClarityConfig()
    assert config.structural_complexity == 20
    assert config.structural_lines == 300
    assert config.logic_simplification_threshold == 10

    custom = ClarityConfig(
        structural_complexity=5,
        structural_lines=100,
        logic_simplification_threshold=3,
    )
    assert custom.structural_complexity == 5
    assert custom.structural_lines == 100
    assert custom.logic_simplification_threshold == 3


from shared.infrastructure.intent.operational_config import ComplexityConfig


# ID: 01789d3f-b6f3-4d86-bf56-fbcc2595c9b4
def test_ComplexityConfig():
    config = ComplexityConfig()

    assert config.god_method_threshold == 30
    assert config.extraction_threshold == 15

    custom = ComplexityConfig(god_method_threshold=50, extraction_threshold=20)

    assert custom.god_method_threshold == 50
    assert custom.extraction_threshold == 20
    assert ComplexityConfig.god_method_threshold == 30
    assert ComplexityConfig.extraction_threshold == 15

    with pytest.raises(dataclasses.FrozenInstanceError):
        custom.god_method_threshold = 60


from shared.infrastructure.intent.operational_config import ParsingConfig


# ID: ee22f8d3-9413-45ab-bb69-c4d43ed0b52a
def test_ParsingConfig():
    cfg = ParsingConfig()
    assert cfg.min_block_len == 10
    assert cfg.score_test_fn == 1000
    assert cfg.score_test_class == 1000
    assert cfg.score_import == 100
    assert cfg.score_pytest == 500


from shared.infrastructure.intent.operational_config import ExecutionConfig


# ID: de224069-2390-4005-b278-13a04311b743
def test_ExecutionConfig():
    cfg = ExecutionConfig()

    assert cfg.task_timeout_sec == 300
    assert cfg.workflow_timeout_minutes == 30
    assert cfg.orchestrator_max_steps == 10
    assert cfg.orchestrator_adaptive_confidence == 0.3

    custom = ExecutionConfig(
        task_timeout_sec=600,
        workflow_timeout_minutes=60,
        orchestrator_max_steps=20,
        orchestrator_adaptive_confidence=0.5,
    )
    assert custom.task_timeout_sec == 600
    assert custom.workflow_timeout_minutes == 60
    assert custom.orchestrator_max_steps == 20
    assert custom.orchestrator_adaptive_confidence == 0.5


from shared.infrastructure.intent.operational_config import ValidationStrategyConfig


# ID: 1246709d-e1ee-4e68-8d58-45ba1bfdf8c2
def test_ValidationStrategyConfig():
    config = ValidationStrategyConfig()

    assert config.minimal_threshold == 0.7
    assert config.standard_threshold == 0.8
    assert config.comprehensive_threshold == 0.9
    assert config.critical_path_threshold == 0.95
    assert config.default_threshold == 0.8

    custom = ValidationStrategyConfig(
        minimal_threshold=0.6,
        standard_threshold=0.75,
        comprehensive_threshold=0.85,
        critical_path_threshold=0.98,
        default_threshold=0.75,
    )

    assert custom.minimal_threshold == 0.6
    assert custom.standard_threshold == 0.75
    assert custom.comprehensive_threshold == 0.85
    assert custom.critical_path_threshold == 0.98
    assert custom.default_threshold == 0.75


from shared.infrastructure.intent.operational_config import ActionConfig


# ID: 38758bd7-2acd-42a1-82d0-2530e5c93082
def test_ActionConfig():
    config = ActionConfig()
    assert config.max_data_size_bytes == 5_242_880

    custom = ActionConfig(max_data_size_bytes=1024)
    assert custom.max_data_size_bytes == 1024


from shared.infrastructure.intent.operational_config import PromptPipelineConfig


# ID: 2b0a3e30-efe4-47ca-8270-33befcd14f75
def test_PromptPipelineConfig():
    config = PromptPipelineConfig()
    assert config.max_file_size_bytes == 1_048_576


from shared.infrastructure.intent.operational_config import ValidatorConfig


# ID: 399a1f04-fb5f-47e9-b5af-f7b90fbb1f61
def test_ValidatorConfig():
    config = ValidatorConfig()

    assert config.lru_cache_size == 1024
    assert config.lru_cache_size_small == 512


from shared.infrastructure.intent.operational_config import MemoryConfig


# ID: a88883cc-856c-4b64-b13b-4dfeb690564c
def test_MemoryConfig():
    config = MemoryConfig()

    assert config.recency_days == 30
    assert config.episode_retention_days == 30
    assert config.reflection_retention_days == 90

    custom = MemoryConfig(
        recency_days=7,
        episode_retention_days=14,
        reflection_retention_days=60,
    )
    assert custom.recency_days == 7
    assert custom.episode_retention_days == 14
    assert custom.reflection_retention_days == 60


from shared.infrastructure.intent.operational_config import RepositoriesConfig


# ID: c7a9c286-bc68-466e-946b-6c6092e8b3ec
def test_RepositoriesConfig():
    config = RepositoriesConfig()

    assert config.decision_trace_default_limit == 10
    assert config.decision_trace_max_limit == 100
    assert config.decision_trace_retention_days == 30
    assert config.refusal_default_limit == 20
    assert config.refusal_by_type_limit == 50
    assert config.symbol_definition_default_limit == 500
    assert config.project_def_max_limit == 500
    assert config.project_def_default_limit == 100


from shared.infrastructure.intent.operational_config import GitConfig


# ID: f4763b0d-f2b0-41d2-abb8-3751923466a1
def test_GitConfig():
    config = GitConfig()

    assert config.recent_commits_n == 10
    assert config.changed_files_log_n == 20
    assert config.autonomous_author_name == "CORE daemon"
    assert config.autonomous_author_email == "core-daemon@core.invalid"


from shared.infrastructure.intent.operational_config import VectorsConfig


# ID: 089089e3-fcf4-444f-8f16-69d4e35af656
def test_VectorsConfig():
    config = VectorsConfig()
    assert config.index_batch_size == 10
    assert config.scan_limit == 10000
    assert config.report_preview_count == 10
    assert config.policy_vectorizer_batch_size == 10


from shared.infrastructure.intent.operational_config import SyncConfig


# ID: cbfb81e8-4dec-4515-a35d-fe1752b46a10
def test_SyncConfig():
    config = SyncConfig()

    assert config.artifact_embed_batch_size == 10
    assert config.policy_index_batch_size == 10
    assert config.pattern_index_batch_size == 10
    assert config.specs_index_batch_size == 10


from shared.infrastructure.intent.operational_config import AuthorityPackageConfig


# ID: e0c45496-8d63-4500-9a21-2649ecd3ec3e
def test_AuthorityPackageConfig():
    config = AuthorityPackageConfig()
    assert config.search_limit == 10
    assert AuthorityPackageConfig.search_limit == 10

    custom = AuthorityPackageConfig(search_limit=25)
    assert custom.search_limit == 25


from shared.infrastructure.intent.operational_config import StrategicAuditorConfig


# ID: b98b83d4-ba96-43e8-affe-b52ab1b450b0
def test_StrategicAuditorConfig():
    config = StrategicAuditorConfig()

    assert config.sample_limit == 100
    assert config.commit_lookback == 15
    assert config.compact_max_chars == 1500


from shared.infrastructure.intent.operational_config import MiscConfig


# ID: 2b66d73b-15cb-4cb5-852e-b4add1682a41
def test_MiscConfig():
    config = MiscConfig()

    assert config.linelength_max_line_chars == 100
    assert config.enrichment_description_max_chars == 500
    assert config.enrichment_symbols_batch_limit == 200
    assert config.conversation_max_content_chars == 2000
    assert config.code_snippet_context_lines == 20
    assert config.embedding_search_default_limit == 10
    assert config.retriever_search_limit == 10
    assert config.retriever_context_lines == 20
    assert config.file_navigator_read_max_lines == 200
    assert config.file_navigator_max_read_bytes == 1_048_576
    assert config.knowledge_consolidation_max_lines == 10
    assert config.context_export_http_timeout_sec == 10
    assert config.metadata_max_comment_length == 120
    assert config.census_hotspot_limit == 10
    assert config.clustering_default_n_clusters == 15
    assert config.legacy_scan_display_limit == 10
    assert config.limb_status_recent_limit == 15
    assert config.refusal_inspect_default_limit == 20
    assert config.refusal_inspect_by_type_limit == 20
    assert config.capability_tagging_default_llm_confidence == 0.70
    assert config.knowledge_min_occurrences == 3
    assert config.knowledge_max_lines == 10
    assert config.context_aware_test_context_lines == 40
    assert config.perf_overhead_warning_pct == 50
    assert config.perf_overhead_error_pct == 100
    assert config.context_search_display_limit == 20
    assert config.proposals_display_limit == 20


from shared.infrastructure.intent.operational_config import WorkerCallSiteRewriterConfig


# ID: 985f0002-5f71-4b4c-8bcd-bdcd93a64c30
def test_WorkerCallSiteRewriterConfig():
    config = WorkerCallSiteRewriterConfig()
    assert config.claim_limit == 50

    custom = WorkerCallSiteRewriterConfig(claim_limit=100)
    assert custom.claim_limit == 100


from shared.infrastructure.intent.operational_config import WorkerDocWriterConfig


# ID: 9e8ee96b-8e01-4b16-a9b7-a9c1859f3f9b
def test_WorkerDocWriterConfig():
    config = WorkerDocWriterConfig()
    assert config.batch_size == 25


from shared.infrastructure.intent.operational_config import WorkerDocWorkerConfig


# ID: 487a2220-9f99-4677-bb4c-ebfb3e238ba2
def test_WorkerDocWorkerConfig():
    config = WorkerDocWorkerConfig()
    assert config.batch_size == 50


from shared.infrastructure.intent.operational_config import (
    WorkerPromptArtifactWriterConfig,
)


# ID: 5b784a46-131a-43af-a808-e0dc18494609
def test_WorkerPromptArtifactWriterConfig():
    config = WorkerPromptArtifactWriterConfig()
    assert config.claim_limit == 25


from shared.infrastructure.intent.operational_config import WorkerPromptExtractorConfig


# ID: 88554ad5-0dc0-49c6-a036-91a9e2062d1d
def test_WorkerPromptExtractorConfig():
    config = WorkerPromptExtractorConfig()
    assert config.claim_limit == 25
    assert config.context_lines == 40


from shared.infrastructure.intent.operational_config import WorkerCapabilityTaggerConfig


# ID: c49c9737-e2ba-4e6f-8c8a-34a88460c16c
def test_WorkerCapabilityTaggerConfig():
    config = WorkerCapabilityTaggerConfig()
    assert config.batch_size == 20

    custom = WorkerCapabilityTaggerConfig(batch_size=50)
    assert custom.batch_size == 50


from shared.infrastructure.intent.operational_config import WorkerProposalConsumerConfig


# ID: 7179259d-16ae-4ada-8c09-13c46b5ffd5c
def test_WorkerProposalConsumerConfig():
    config = WorkerProposalConsumerConfig()
    assert config.claim_limit == 5
    assert isinstance(config.claim_limit, int)

    custom_config = WorkerProposalConsumerConfig(claim_limit=10)
    assert custom_config.claim_limit == 10


# ID: 07ad4b99-3e63-4960-9f5c-10dccb14a3b7
def test_WorkerViolationExecutorConfig():
    from shared.infrastructure.intent.operational_config import (
        WorkerViolationExecutorConfig,
    )

    config = WorkerViolationExecutorConfig()

    assert config.claim_limit == 50

    custom = WorkerViolationExecutorConfig(claim_limit=10)
    assert custom.claim_limit == 10


from shared.infrastructure.intent.operational_config import (
    WorkerViolationRemediatorConfig,
)


# ID: 6b330028-ff80-43e4-8771-726778ca58aa
def test_WorkerViolationRemediatorConfig():
    config = WorkerViolationRemediatorConfig()

    assert config.claim_limit == 50
    assert config.scan_limit == 200
    assert config.ceremony_timeout_sec == 30
    assert config.semantic_examples_limit == 3
    assert config.min_role_confidence == 0.55


# ID: 57d7945c-e597-4567-8dcf-ef2b45336858
def test_WorkerShopConfig():
    from shared.infrastructure.intent.operational_config import WorkerShopConfig

    config = WorkerShopConfig()

    assert config.glide_off_multiplier == 0.10
    assert config.fallback_threshold_sec == 600
    assert config.findings_scan_limit == 200

    custom = WorkerShopConfig(
        glide_off_multiplier=0.25,
        fallback_threshold_sec=120,
        findings_scan_limit=50,
    )
    assert custom.glide_off_multiplier == 0.25
    assert custom.fallback_threshold_sec == 120
    assert custom.findings_scan_limit == 50


from shared.infrastructure.intent.operational_config import (
    WorkerProposalPipelineShopConfig,
)


# ID: 73344b33-6a90-412c-b889-9d59ac0799bb
def test_WorkerProposalPipelineShopConfig():
    config = WorkerProposalPipelineShopConfig()

    assert config.stuck_approved_sla_sec == 1800
    assert config.stuck_executing_sla_sec == 900
    assert config.stuck_finalizing_sla_sec == 300
    assert config.stuck_undeferred_sla_sec == 120
    assert config.stuck_deferred_terminal_sla_sec == 120
    assert config.repeated_failure_threshold == 3
    assert config.repeated_failure_lookback_sec == 86400
    assert config.findings_scan_limit == 200
    assert config.finalizing_redrive_cap_n == 3

    custom = WorkerProposalPipelineShopConfig(finalizing_redrive_cap_n=5)
    assert custom.finalizing_redrive_cap_n == 5
    assert custom.stuck_approved_sla_sec == 1800


from shared.infrastructure.intent.operational_config import WorkerTestRemediatorConfig


# ID: 0aa7dcb4-fc15-48f0-9e90-c122d6b83ccf
def test_WorkerTestRemediatorConfig():
    config = WorkerTestRemediatorConfig()

    assert config.scan_limit == 200
    assert WorkerTestRemediatorConfig.scan_limit == 200


from shared.infrastructure.intent.operational_config import WorkerTestRunnerSensorConfig


# ID: af3fd8ec-3a8a-4911-a71b-5939d66561ce
def test_WorkerTestRunnerSensorConfig():
    config = WorkerTestRunnerSensorConfig()
    assert config.scan_limit == 50

    custom = WorkerTestRunnerSensorConfig(scan_limit=10)
    assert custom.scan_limit == 10
