"""Safe, audited, permission-enforcing tool registry (WP3.14, WP3.17)."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from researchforge.core.models import utc_now
from researchforge.tools.contracts import (
    RegisteredTool,
    ToolDefinition,
    ToolError,
    ToolExecutionContext,
    ToolInvocationRecord,
    ToolPermission,
    ToolRiskLevel,
)

PROHIBITED_PHASE3_PERMISSIONS: frozenset[ToolPermission] = frozenset(
    {ToolPermission.CODE_EXECUTION, ToolPermission.MODEL_TRAINING}
)


def hash_tool_args(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class ToolRegistry:
    """Explicit registry preventing dynamic imports or unauthorized tool execution."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self._enabled: dict[str, bool] = {}
        self.invocations: list[ToolInvocationRecord] = []

    def register(self, tool: RegisteredTool, *, enabled: bool = True) -> None:
        name = tool.definition.name
        if name in self._tools:
            raise ToolError(f"Duplicate tool registration blocked: '{name}'.")
        if (
            tool.definition.risk_level == ToolRiskLevel.PROHIBITED
            or set(tool.definition.permissions) & PROHIBITED_PHASE3_PERMISSIONS
        ):
            raise ToolError(f"Tool '{name}' requests prohibited Phase 3 permission/risk level.")
        self._tools[name] = tool
        self._enabled[name] = enabled

    def set_enabled(self, name: str, enabled: bool) -> None:
        if name not in self._tools:
            raise ToolError(f"Unknown tool: '{name}'.")
        self._enabled[name] = enabled

    def list_definitions(self, *, only_enabled: bool = False) -> list[ToolDefinition]:
        return [
            t.definition
            for name, t in sorted(self._tools.items())
            if not only_enabled or self._enabled.get(name, False)
        ]

    def get_definition(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise ToolError(f"Unknown tool: '{name}'.")
        return self._tools[name].definition

    def invoke(
        self,
        name: str,
        raw_args: dict[str, Any],
        ctx: ToolExecutionContext,
    ) -> BaseModel:
        """Validate schema, permissions, and approval grant before invoking handler."""
        start = time.monotonic()
        args_hash = hash_tool_args(raw_args)

        if name not in self._tools:
            self._log(name, ctx, args_hash, False, f"Unknown tool: {name}", start)
            raise ToolError(f"Unknown tool: '{name}'.")
        if not self._enabled.get(name, False):
            self._log(name, ctx, args_hash, False, f"Tool disabled: {name}", start)
            raise ToolError(f"Tool '{name}' is disabled.")

        tool = self._tools[name]
        missing_perms = set(tool.definition.permissions) - set(ctx.granted_permissions)
        if missing_perms:
            msg = (
                f"Permission denied for '{name}'; missing: {sorted(str(p) for p in missing_perms)}"
            )
            self._log(name, ctx, args_hash, False, msg, start)
            raise ToolError(msg)

        if tool.definition.requires_approval:
            now = utc_now()
            matched_grant = next(
                (
                    g
                    for g in ctx.approval_grants
                    if g.tool_name == name
                    and g.args_sha256 == args_hash
                    and (g.expires_at is None or g.expires_at > now)
                ),
                None,
            )
            if matched_grant is None:
                msg = f"Approval required (valid, unexpired, arg-bound) for tool '{name}'."
                self._log(name, ctx, args_hash, False, msg, start)
                raise ToolError(msg)

        try:
            validated_in = tool.input_schema.model_validate(raw_args)
        except PydanticValidationError as exc:
            msg = f"Invalid input arguments for '{name}': {exc}"
            self._log(name, ctx, args_hash, False, msg, start)
            raise ToolError(msg) from exc

        try:
            raw_out = tool.handler(validated_in)
            validated_out = tool.output_schema.model_validate(raw_out.model_dump())
        except Exception as exc:
            msg = f"Tool '{name}' execution failed: {exc}"
            self._log(name, ctx, args_hash, False, msg, start)
            raise ToolError(msg) from exc

        self._log(name, ctx, args_hash, True, None, start)
        return validated_out

    def _log(
        self,
        name: str,
        ctx: ToolExecutionContext,
        args_hash: str,
        succeeded: bool,
        error: str | None,
        start: float,
    ) -> None:
        self.invocations.append(
            ToolInvocationRecord(
                tool_name=name,
                actor=ctx.actor,
                workflow_id=ctx.workflow_id,
                correlation_id=ctx.correlation_id,
                args_sha256=args_hash,
                succeeded=succeeded,
                error=error,
                duration_ms=(time.monotonic() - start) * 1000.0,
            )
        )
