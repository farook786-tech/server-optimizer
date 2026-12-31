from enum import Enum
from typing import Any, Dict, Optional
from backend.app.models.recommendation import ActionRiskLevel


class PolicyDecision(str, Enum):
    ALLOWED_AUTOMATIC = "ALLOWED_AUTOMATIC"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    BLOCKED = "BLOCKED"


class PolicyEngine:
    """
    Safety & Guardrail Policy Engine.
    Evaluates actions against environment constraints, target resource criticalities,
    and risk profiles before allowing automation execution.
    """
    # Strict whitelist of allowed execution handlers
    WHITELISTED_ACTIONS = {
        "THROTTLE_OR_RESTART_PROCESS",
        "FLUSH_IN_MEMORY_BUFFERS",
        "RESTART_SERVICE",
        "RIGHTSIZE_INSTANCE",
        "SCALE_SERVICE_REPLICAS",
        "ROTATE_LOGS_AND_CLEAN_TEMP",
    }

    # Prohibited destructive keywords
    FORBIDDEN_OPERATIONS = {
        "DROP_DATABASE",
        "DELETE_DISK",
        "FORMAT_FILESYSTEM",
        "KILL_INIT_PROCESS",
        "EXECUTE_RAW_SHELL",
    }

    @classmethod
    def evaluate_action(
        cls,
        action_type: str,
        target_resource: str,
        environment: str = "production",
        risk_level: str = ActionRiskLevel.LOW.value,
        has_human_approval: bool = False,
    ) -> Dict[str, Any]:
        """
        Evaluate policy guardrails for a requested infrastructure action.
        """
        action_upper = action_type.upper()

        # 1. Block prohibited destructive operations immediately
        if any(bad in action_upper for bad in cls.FORBIDDEN_OPERATIONS):
            return {
                "decision": PolicyDecision.BLOCKED.value,
                "reason": f"Action '{action_type}' is classified as potentially destructive and prohibited by guardrails.",
                "is_executable": False,
            }

        # 2. Block non-whitelisted actions
        if action_upper not in cls.WHITELISTED_ACTIONS:
            return {
                "decision": PolicyDecision.BLOCKED.value,
                "reason": f"Action '{action_type}' is not in the strictly approved automation whitelist.",
                "is_executable": False,
            }

        # 3. Guard critical targets (e.g. database, PID 1)
        target_lower = target_resource.lower()
        if "database" in target_lower or "db" in target_lower or "pid 1" in target_lower:
            if environment.lower() == "production" and not has_human_approval:
                return {
                    "decision": PolicyDecision.APPROVAL_REQUIRED.value,
                    "reason": f"Modifying critical infrastructure target '{target_resource}' in production requires Level 2 Lead SRE authorization.",
                    "is_executable": False,
                }

        # 4. Production actions require human approval unless explicitly low risk in dev
        if environment.lower() == "production":
            if not has_human_approval:
                return {
                    "decision": PolicyDecision.APPROVAL_REQUIRED.value,
                    "reason": "Production policy constraint: Level 2 human authorization required before execution.",
                    "is_executable": False,
                }
            return {
                "decision": PolicyDecision.ALLOWED_AUTOMATIC.value,
                "reason": "Action approved by authorized human engineer. Guardrails passed.",
                "is_executable": True,
            }

        # 5. Non-production (dev/staging) low-risk actions
        if risk_level in [ActionRiskLevel.LOW.value, "LOW"]:
            return {
                "decision": PolicyDecision.ALLOWED_AUTOMATIC.value,
                "reason": "Development environment low-risk action permitted automatically.",
                "is_executable": True,
            }

        if has_human_approval:
            return {
                "decision": PolicyDecision.ALLOWED_AUTOMATIC.value,
                "reason": "Human approval verified for development action.",
                "is_executable": True,
            }

        return {
            "decision": PolicyDecision.APPROVAL_REQUIRED.value,
            "reason": "Moderate/High risk action requires operator confirmation.",
            "is_executable": False,
        }
