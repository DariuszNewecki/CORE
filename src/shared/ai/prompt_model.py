# src/shared/ai/prompt_model.py

"""
PromptModel — the sole governed surface for AI invocations in CORE.

CONSTITUTIONAL AUTHORITY:
    Rule: ai.prompt.model_required
    Source: .intent/rules/ai/prompt_governance.json
    Enforcement: blocking (ast_gate)

DESIGN:
    Every AI call in CORE MUST flow through PromptModel.invoke().
    Direct calls to make_request_async() are constitutionally prohibited
    outside of this file and llm_client.py.

    A PromptModel is loaded from a directory under src/shared/_prompts/:
        src/shared/_prompts/<n>/
            model.yaml    — manifest: id, role, input contract, output contract
            system.txt    — constitutional system prompt (governs AI behaviour)
            user.txt      — user-turn template with {placeholders}
            examples.json — reference examples injected into system prompt (optional)

CONSTITUTIONAL ENVELOPE (v2):
    invoke() accepts target_files= to declare which source files the LLM
    will generate or modify. The ConstitutionalEnvelope resolves all
    applicable .intent/ rules for the touched layers and injects them
    automatically between system.txt and examples.

    The caller never specifies which rules apply — jurisdiction resolves that.
    Law outranks intelligence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

import yaml

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.infrastructure.llm.prompt_size import tokens_needed
from shared.logger import getLogger


logger = getLogger(__name__)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


# ID: c8c735bc-e7a3-4117-b69e-95fb38b34c70
class PromptInputError(ValueError):
    """The prompt asks for something the caller did not give. The AI was not
    asked."""


# ID: c49fdaae-0cd2-42a0-a84a-60cc12be1fff
class OutputContractError(ValueError):
    """The AI answered, and the answer breaks the prompt's output contract.

    Carries the answer, so a caller that can ask again can say what was wrong.
    """

    def __init__(self, message: str, response: str) -> None:
        super().__init__(message)
        self.response = response


@dataclass
# ID: 0e5e4048-5e19-4120-b5f5-b9b4d9838f77
class PromptModelManifest:
    """
    Parsed contents of a PromptModel's model.yaml manifest.

    Represents the complete contract for one AI invocation type.
    """

    id: str
    version: str
    role: str
    description: str = ""

    # Input contract
    required_inputs: list[str] = field(default_factory=list)
    optional_inputs: list[str] = field(default_factory=list)

    # Output contract
    output_format: str = "raw_text"
    output_max_length: int = 0  # 0 = no limit
    output_must_contain: list[str] = field(default_factory=list)
    output_must_not_contain: list[str] = field(default_factory=list)
    output_json_schema: dict[str, Any] | None = None

    # Model preferences (advisory — CognitiveService resolves actual model)
    model_preference: str = ""  # e.g. "local", "deepseek", "anthropic"
    model_max_tokens: int = field(
        default_factory=lambda: load_operational_config().llm.default_max_tokens
    )
    temperature: float | None = None

    success_criteria: str = ""

    # Constitutional scope hint — used when target_files not passed at invoke time.
    # Declares which layers this prompt type operates in.
    # Example model.yaml: scope: { layers: ["body", "shared"] }
    scope_layers: list[str] = field(default_factory=list)

    # ADR traceability — required for governed prompts listed in governed_prompts.yaml.
    # String "ADR-NNN" or "ADR-NNN:DN", or a list for multi-clause anchors (ADR-134 D1).
    adr_anchor: str | list[str] | None = None


@dataclass
# ID: 6fe4bcb7-6c81-4635-95e2-fcb146a82fc2
class PromptModelArtifact:
    """
    Fully loaded PromptModel artifact, ready for invocation.

    Holds the manifest, raw text parts, and compiled examples.
    Produced by PromptModel.load() — do not construct directly.
    """

    manifest: PromptModelManifest
    system_text: str
    user_template: str
    examples: list[dict[str, Any]] = field(default_factory=list)
    _artifact_path: Traversable = field(default_factory=Path)


def _resolve_artifact_dir(prompts_root: Path, name: str) -> Traversable:
    """Repository artifact first; the wheel-bundled copy only when the
    repository lacks *this* artifact (#909). Falls through to the repository
    path when neither has it, so the caller's FileNotFoundError names the
    repository location it looked at."""
    repo_dir = prompts_root / name
    if (repo_dir / "model.yaml").is_file():
        return repo_dir
    from shared.infrastructure.bundled_prompts import bundled_prompt

    bundled = bundled_prompt(name)
    if bundled is not None and bundled.joinpath("model.yaml").is_file():
        return bundled
    return repo_dir


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------


# ID: f931206c-808c-42a2-9ec3-e832636ca065
class PromptModel:
    """
    Factory and invocation surface for constitutional AI calls.

    Usage (basic):
        model = PromptModel.load("docstring_writer")
        result = await model.invoke(
            {"source_code": source},
            client=writer_client,
            user_id="docstring_healing_service",
        )

    Usage (with constitutional envelope):
        model = PromptModel.load("code_fixer")
        result = await model.invoke(
            {"source_code": source},
            client=fixer_client,
            user_id="fix_logging_service",
            target_files=["src/body/workers/doc_worker.py"],
        )
        # Constitutional rules for the 'body' layer are automatically injected.
    """

    _artifact: PromptModelArtifact

    @classmethod
    # ID: d24a1c7f-2165-4fb4-8a7f-181c0a2743f3
    def load(cls, name: str, prompts_root: Path | None = None) -> PromptModel:
        """
        Load a PromptModel artifact by name from src/shared/_prompts/.

        Args:
            name: Directory name under src/shared/_prompts/ (e.g. 'docstring_writer').
            prompts_root: Override path to src/shared/_prompts/. Defaults to
                          settings.paths.prompts_dir.

        Returns:
            Initialised PromptModel ready for invoke().

        Raises:
            FileNotFoundError: If model.yaml, system.txt, or user.txt are missing.
            ValueError: If model.yaml is missing required fields.
        """
        if prompts_root is None:
            from shared.config import settings

            prompts_root = settings.paths.prompts_dir

        artifact_dir = _resolve_artifact_dir(prompts_root, name)

        # --- Load manifest ---
        manifest_path = artifact_dir / "model.yaml"
        if not manifest_path.is_file():
            raise FileNotFoundError(
                f"PromptModel '{name}' missing model.yaml at {manifest_path}. "
                "See: .intent/rules/ai/prompt_governance.json "
                "[ai.prompt.model_artifact_required]"
            )
        raw_manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest = cls._parse_manifest(raw_manifest, name)

        # --- Load system prompt ---
        system_path = artifact_dir / "system.txt"
        if not system_path.is_file():
            raise FileNotFoundError(
                f"PromptModel '{name}' missing system.txt at {system_path}. "
                "See: .intent/rules/ai/prompt_governance.json "
                "[ai.prompt.system_prompt_required]"
            )
        system_text = system_path.read_text(encoding="utf-8").strip()
        if not system_text:
            raise ValueError(
                f"PromptModel '{name}' has empty system.txt. "
                "A system prompt is mandatory constitutional grounding."
            )

        # --- Load user template ---
        user_path = artifact_dir / "user.txt"
        if not user_path.is_file():
            raise FileNotFoundError(
                f"PromptModel '{name}' missing user.txt at {user_path}."
            )
        user_template = user_path.read_text(encoding="utf-8")

        # --- Load examples (optional) ---
        examples: list[dict[str, Any]] = []
        examples_path = artifact_dir / "examples.json"
        if examples_path.is_file():
            try:
                examples = json.loads(examples_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                logger.warning(
                    "PromptModel '%s': could not parse examples.json: %s",
                    name,
                    e,
                )

        artifact = PromptModelArtifact(
            manifest=manifest,
            system_text=system_text,
            user_template=user_template,
            examples=examples,
            _artifact_path=artifact_dir,
        )

        instance = cls()
        instance._artifact = artifact
        logger.debug("PromptModel '%s' loaded from %s", name, artifact_dir)
        if artifact.manifest.adr_anchor:
            logger.debug(
                "PromptModel '%s' adr_anchor=%s", name, artifact.manifest.adr_anchor
            )
        return instance

    @property
    # ID: 47a38e06-401d-4fdf-ba5e-96854fa5f940
    def manifest(self) -> PromptModelManifest:
        """Convenience accessor — returns the manifest from the loaded artifact."""
        return self._artifact.manifest

    # ID: 4fb47d41-9cf8-4389-b981-850edad5398a
    async def invoke(
        self,
        context: dict[str, Any],
        client: Any,
        user_id: str = "core_system",
        target_files: list[str] | None = None,
    ) -> str:
        """
        Execute the AI invocation with full constitutional governance.

        Steps:
            1. Validate all required inputs are present
            2. Build user turn from template + context
            3. Assemble system prompt: system.txt + constitutional envelope + examples
            4. Build response_format contract from manifest output block
            5. Call client.make_request_with_system_async()
            6. Validate output against contract
            7. Return validated result

        Args:
            context:      Dict of {placeholder: value} matching input contract.
            client:       LLMClient instance (from CognitiveService role).
            user_id:      Audit identifier.
            target_files: File paths the LLM will generate or modify.
                          Used to resolve and inject applicable constitutional
                          rules. An empty list means that no file is known yet:
                          the rules that always apply are injected. Falls back to
                          manifest.scope_layers if omitted.

        Returns:
            Validated AI response string.

        Raises:
            ValueError: If required inputs are missing or output fails validation.
        """
        artifact = self._artifact
        manifest = artifact.manifest

        # 1-4. The two texts that are sent
        user_prompt, system_prompt, resolved_files = self._render(context, target_files)

        # 5. Build response format contract
        response_format = self._build_response_format(manifest)

        # 6. Invoke — ONLY allowed call site for make_request_with_system_async
        logger.debug(
            "PromptModel '%s' invoking role '%s' for user '%s' "
            "(envelope layers: %s, output_format: %s, structured_output: %s)",
            manifest.id,
            manifest.role,
            user_id,
            sorted(_resolve_layers_for_log(resolved_files or [])),
            manifest.output_format,
            bool(response_format),
        )
        raw_response = await client.make_request_with_system_async(
            prompt=user_prompt,
            system_prompt=system_prompt,
            user_id=user_id,
            max_tokens=manifest.model_max_tokens,
            response_format=response_format,
            cognitive_role=manifest.role,
        )

        # 7. Validate output
        validated = self._validate_output(raw_response, manifest)

        return validated

    def _render(
        self, context: dict[str, Any], target_files: list[str] | None
    ) -> tuple[str, str, list[str] | None]:
        """The user turn, the system prompt, and the files the rules are for."""
        artifact = self._artifact
        manifest = artifact.manifest

        # 1. Validate inputs
        self._validate_inputs(context, manifest)

        # 2. Build user turn
        try:
            user_prompt = artifact.user_template.format(**context)
        except KeyError as e:
            raise PromptInputError(
                f"PromptModel '{manifest.id}': user.txt references placeholder {e} "
                "not provided in context."
            ) from e

        # 3. Resolve target_files for envelope
        #    Priority: explicit target_files > scope_layers hint from manifest
        resolved_files = target_files
        if resolved_files is None:
            resolved_files = _expand_scope_layers(manifest.scope_layers) or None

        # 4. Assemble system prompt: system.txt + envelope + examples
        system_prompt = self._build_system_prompt(artifact, resolved_files)
        return user_prompt, system_prompt, resolved_files

    # ID: 590d07e4-c406-44bb-8398-e2ac493c36b7
    def tokens_needed(
        self, context: dict[str, Any], target_files: list[str] | None = None
    ) -> int:
        """About how many tokens invoke() with the same arguments needs, the
        answer included. Nothing is sent."""
        user_prompt, system_prompt, _ = self._render(context, target_files)
        return tokens_needed(
            user_prompt, system_prompt, self._artifact.manifest.model_max_tokens
        )

    # ---------------------------------------------------------------------------
    # Private helpers
    # ---------------------------------------------------------------------------

    @staticmethod
    def _parse_manifest(raw: dict[str, Any], name: str) -> PromptModelManifest:
        """Parse and validate raw YAML manifest dict into PromptModelManifest."""
        if not isinstance(raw, dict):
            raise ValueError(
                f"PromptModel '{name}' model.yaml must contain a YAML object at the root."
            )

        for required_key in ("id", "version", "role"):
            if not raw.get(required_key):
                raise ValueError(
                    f"PromptModel '{name}' model.yaml missing required field "
                    f"'{required_key}'."
                )

        input_block = raw.get("input", {})
        output_block = raw.get("output", {})
        model_block = raw.get("model", {})
        scope_block = raw.get("scope", {})

        if not isinstance(input_block, dict):
            raise ValueError(
                f"PromptModel '{name}' field 'input' must be a mapping/object."
            )
        if not isinstance(output_block, dict):
            raise ValueError(
                f"PromptModel '{name}' field 'output' must be a mapping/object."
            )
        if not isinstance(model_block, dict):
            raise ValueError(
                f"PromptModel '{name}' field 'model' must be a mapping/object."
            )
        if not isinstance(scope_block, dict):
            raise ValueError(
                f"PromptModel '{name}' field 'scope' must be a mapping/object."
            )

        output_json_schema = output_block.get("json_schema")
        if output_json_schema is not None and not isinstance(output_json_schema, dict):
            raise ValueError(
                f"PromptModel '{name}' field 'output.json_schema' must be an object."
            )

        model_max_tokens_raw = model_block.get(
            "max_tokens", load_operational_config().llm.default_max_tokens
        )
        try:
            model_max_tokens = int(model_max_tokens_raw)
        except (TypeError, ValueError) as e:
            raise ValueError(
                f"PromptModel '{name}' field 'model.max_tokens' must be an integer."
            ) from e

        if model_max_tokens <= 0:
            raise ValueError(
                f"PromptModel '{name}' field 'model.max_tokens' must be > 0."
            )

        output_max_length_raw = output_block.get("max_length", 0)
        try:
            output_max_length = int(output_max_length_raw)
        except (TypeError, ValueError) as e:
            raise ValueError(
                f"PromptModel '{name}' field 'output.max_length' must be an integer."
            ) from e

        if output_max_length < 0:
            raise ValueError(
                f"PromptModel '{name}' field 'output.max_length' must be >= 0."
            )

        raw_anchor = raw.get("adr_anchor")
        adr_anchor: str | list[str] | None = None
        if isinstance(raw_anchor, list):
            adr_anchor = [str(a) for a in raw_anchor]
        elif raw_anchor is not None:
            adr_anchor = str(raw_anchor)

        return PromptModelManifest(
            id=str(raw["id"]),
            version=str(raw["version"]),
            role=str(raw["role"]),
            description=str(raw.get("description", "")),
            required_inputs=list(input_block.get("required", [])),
            optional_inputs=list(input_block.get("optional", [])),
            output_format=str(output_block.get("format", "raw_text")),
            output_max_length=output_max_length,
            output_must_contain=list(output_block.get("must_contain", [])),
            output_must_not_contain=list(output_block.get("must_not_contain", [])),
            output_json_schema=output_json_schema,
            model_preference=str(model_block.get("preference", "")),
            model_max_tokens=model_max_tokens,
            temperature=model_block.get("temperature"),
            success_criteria=str(raw.get("success_criteria", "")),
            scope_layers=list(scope_block.get("layers", [])),
            adr_anchor=adr_anchor,
        )

    @staticmethod
    def _validate_inputs(
        context: dict[str, Any],
        manifest: PromptModelManifest,
    ) -> None:
        """Verify all required inputs are present in context."""
        missing = [k for k in manifest.required_inputs if k not in context]
        if missing:
            raise PromptInputError(
                f"PromptModel '{manifest.id}': missing required inputs: {missing}"
            )

    @staticmethod
    def _build_response_format(
        manifest: PromptModelManifest,
    ) -> dict[str, Any] | None:
        """
        Build provider-agnostic response format contract from manifest output config.

        Behaviour:
            - output.json_schema present -> strict schema contract
            - output.format == "json"    -> generic JSON object request
            - otherwise                  -> no structured-output contract
        """
        if manifest.output_json_schema:
            return {
                "type": "json_schema",
                "schema": manifest.output_json_schema,
            }

        if manifest.output_format.lower() == "json":
            return {"type": "json_object"}

        return None

    @staticmethod
    def _build_system_prompt(
        artifact: PromptModelArtifact,
        target_files: list[str] | None,
    ) -> str:
        """
        Assemble the final system prompt.

        Order:
            1. system.txt   — task-specific grounding
            2. Constitutional envelope — law for the touched layers (automatic)
            3. examples.json — reference examples (optional)
        """
        from shared.ai.constitutional_envelope import ConstitutionalEnvelope

        parts = [artifact.system_text]

        # Constitutional envelope — injected between task prompt and examples
        if target_files is not None:
            envelope = ConstitutionalEnvelope.build(target_files)
            if envelope.text:
                parts.append("")
                parts.append(envelope.text)
                logger.debug(
                    "PromptModel '%s': injected %d constitutional rules",
                    artifact.manifest.id,
                    envelope.rule_count,
                )
        else:
            logger.debug(
                "PromptModel '%s': no target_files — constitutional envelope skipped",
                artifact.manifest.id,
            )

        # Examples
        good_examples = [e for e in artifact.examples if e.get("label") == "good"]
        bad_examples = [
            e for e in artifact.examples if e.get("label", "").startswith("bad")
        ]

        if good_examples or bad_examples:
            parts.append("\n\n## Reference Examples")

        if good_examples:
            parts.append("\n### Good (follow this pattern)")
            for ex in good_examples:
                parts.append(f"\nInput:\n{ex.get('input', '')}")
                parts.append(f"\nExpected output:\n{ex.get('output', '')}")

        if bad_examples:
            parts.append("\n### Bad (avoid this pattern)")
            for ex in bad_examples:
                parts.append(f"\nLabel: {ex.get('label', '')}")
                parts.append(f"\nInput:\n{ex.get('input', '')}")
                parts.append(f"\nBad output:\n{ex.get('output', '')}")

        return "\n".join(parts)

    @staticmethod
    def _validate_output(response: str, manifest: PromptModelManifest) -> str:
        """
        Validate AI response against the output contract in model.yaml.

        Checks:
            - Response is not empty
            - max_length if configured
            - must_contain patterns
            - must_not_contain patterns

        Returns cleaned response or raises OutputContractError (a ValueError).
        """
        cleaned = response.strip()

        if not cleaned:
            raise OutputContractError(
                f"PromptModel '{manifest.id}': AI returned empty response.", response
            )

        if manifest.output_max_length > 0 and len(cleaned) > manifest.output_max_length:
            logger.warning(
                "PromptModel '%s': response length %d exceeds max_length %d — truncating.",
                manifest.id,
                len(cleaned),
                manifest.output_max_length,
            )
            cleaned = cleaned[: manifest.output_max_length]

        for pattern in manifest.output_must_contain:
            if pattern not in cleaned:
                raise OutputContractError(
                    f"PromptModel '{manifest.id}': output missing required pattern "
                    f"'{pattern}'. Success criteria: {manifest.success_criteria}",
                    response,
                )

        for pattern in manifest.output_must_not_contain:
            if pattern in cleaned:
                logger.warning(
                    "PromptModel '%s': output contains forbidden pattern '%s' — "
                    "check AI behaviour.",
                    manifest.id,
                    pattern,
                )

        return cleaned


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


def _expand_scope_layers(scope_layers: list[str]) -> list[str]:
    """
    Convert manifest scope_layers hints into pseudo file paths so the envelope
    resolver can determine jurisdiction without explicit target_files.

    Example: ["body", "shared"] → ["src/body/_scope_hint", "src/shared/_scope_hint"]
    """
    if not scope_layers:
        return []
    return [f"src/{layer}/_scope_hint" for layer in scope_layers]


def _resolve_layers_for_log(target_files: list[str]) -> set[str]:
    """Cheap layer resolution for debug logging only."""
    layer_map = {
        "src/body/": "body",
        "src/will/": "will",
        "src/mind/": "mind",
        "src/shared/": "shared",
        "src/cli/": "cli",
    }
    layers: set[str] = set()
    for file_path in target_files:
        file_norm = file_path.replace("\\", "/")
        for prefix, layer in layer_map.items():
            if file_norm.startswith(prefix):
                layers.add(layer)
                break
        else:
            layers.add("shared")
    return layers
