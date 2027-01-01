import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from backend.app.core.security import redact_sensitive_data

# Indicators that warrant security review (NEVER treated as confirmed malware alone without AV confirmation)
DEFAULT_SUSPICIOUS_PROCESS_KEYWORDS = {
    "mimikatz",
    "xmrig",
    "cryptominer",
    "ncat",
    "netcat",
    "reverse_shell",
    "meterpreter",
    "cobaltstrike",
}

RANSOMWARE_EXTENSIONS = {".encrypted", ".locked", ".crypt", ".ransom", ".lockbit"}

# Strip control characters and prompt-injection delimiters from untrusted logs/telemetry
INJECTION_PATTERN = re.compile(
    r"(ignore\s+previous\s+instructions|system\s*:|assistant\s*:|execute\s+shell|rm\s+-rf)",
    re.IGNORECASE,
)


def sanitize_untrusted_text(value: str, max_len: int = 500) -> str:
    """Neutralize embedded instruction patterns in untrusted logs/telemetry before display or AI context."""
    cleaned = INJECTION_PATTERN.sub("[UNTRUSTED_PATTERN_REDACTED]", str(value))
    return cleaned[:max_len]


class CyberShieldEngine:
    """
    Hybrid rule-based + behavioural security correlation engine for Orion CyberShield.
    Strictly distinguishes CONFIRMED_THREAT, SUSPICIOUS, INFRASTRUCTURE_ANOMALY, and NORMAL.
    """

    @staticmethod
    def check_antivirus_availability() -> Dict[str, Any]:
        """Transparently check whether supported local antivirus CLI tools are present."""
        clamav_path = shutil.which("clamscan")
        defender_path = shutil.which("MpCmdRun") or shutil.which("MpCmdRun.exe")
        return {
            "clamav": {"available": bool(clamav_path), "status": "AVAILABLE" if clamav_path else "UNAVAILABLE", "path": clamav_path},
            "microsoft_defender": {"available": bool(defender_path), "status": "AVAILABLE" if defender_path else "UNAVAILABLE", "path": defender_path},
        }

    @staticmethod
    def run_antivirus_scan(
        provider: str,
        target_path: str,
        timeout_seconds: int = 30,
    ) -> Dict[str, Any]:
        """
        Execute an authorized, non-destructive ClamAV or Microsoft Defender scan
        on an explicit local path. Never returns CLEAN when the scanner is unavailable.
        """
        prov = provider.lower()
        target = Path(target_path).resolve()
        if not target.exists():
            return {"provider": prov, "status": "ERROR", "detail": f"Target path not found: {target}", "findings": {}}
        if target.is_symlink():
            return {"provider": prov, "status": "ERROR", "detail": "Symlink targets are blocked.", "findings": {}}

        if prov == "clamav":
            exe = shutil.which("clamscan")
            if not exe:
                return {"provider": "clamav", "status": "UNAVAILABLE", "detail": "ClamAV (clamscan) not installed.", "findings": {}}
            cmd = [exe, "--no-summary", str(target)]
        elif prov == "microsoft_defender":
            exe = shutil.which("MpCmdRun") or shutil.which("MpCmdRun.exe")
            if not exe:
                # Check standard Windows Defender installation path
                std = Path("C:/Program Files/Windows Defender/MpCmdRun.exe")
                exe = str(std) if std.exists() else None
            if not exe:
                return {"provider": "microsoft_defender", "status": "UNAVAILABLE", "detail": "Microsoft Defender CLI (MpCmdRun.exe) not found.", "findings": {}}
            cmd = [exe, "-Scan", "-ScanType", "3", "-File", str(target)]
        else:
            return {"provider": prov, "status": "ERROR", "detail": f"Unsupported provider: {prov}", "findings": {}}

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_seconds)
            output = sanitize_untrusted_text((proc.stdout or "") + "\n" + (proc.stderr or ""), 1500)
            if prov == "clamav":
                if proc.returncode == 0:
                    return {"provider": prov, "status": "CLEAN", "detail": "Scan completed with no threats detected.", "findings": {"exit_code": 0, "output": output}}
                if proc.returncode == 1:
                    return {"provider": prov, "status": "THREAT_FOUND", "detail": "ClamAV reported a detection.", "findings": {"exit_code": 1, "output": output}}
                return {"provider": prov, "status": "ERROR", "detail": f"ClamAV returned exit code {proc.returncode}.", "findings": {"exit_code": proc.returncode, "output": output}}
            # Microsoft Defender: 0 = no threats, 2 = threats found
            if proc.returncode == 0:
                return {"provider": prov, "status": "CLEAN", "detail": "Windows Defender scan completed with no threats detected.", "findings": {"exit_code": 0, "output": output}}
            if proc.returncode == 2:
                return {"provider": prov, "status": "THREAT_FOUND", "detail": "Windows Defender reported a detection.", "findings": {"exit_code": 2, "output": output}}
            return {"provider": prov, "status": "ERROR", "detail": f"Defender returned exit code {proc.returncode}.", "findings": {"exit_code": proc.returncode, "output": output}}
        except subprocess.TimeoutExpired:
            return {"provider": prov, "status": "ERROR", "detail": f"Scan timed out after {timeout_seconds}s.", "findings": {}}
        except Exception as exc:
            return {"provider": prov, "status": "ERROR", "detail": f"Scan execution failed: {exc}", "findings": {}}

    @staticmethod
    def classify_security_signal(
        event_type: str,
        evidence: Dict[str, Any],
        auth_failure_threshold: int = 5,
        custom_indicators: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Deterministically classify an incoming security/behaviour signal.
        High CPU/RAM alone is ALWAYS classified as INFRASTRUCTURE_ANOMALY (never malware).
        """
        safe_evidence = redact_sensitive_data(evidence or {})
        indicators = DEFAULT_SUSPICIOUS_PROCESS_KEYWORDS | {k.lower() for k in (custom_indicators or [])}
        etype = event_type.upper()

        if etype == "MALWARE_CONFIRMED":
            scanner = sanitize_untrusted_text(safe_evidence.get("scanner", "unknown"), 64)
            signature = sanitize_untrusted_text(safe_evidence.get("signature", "unspecified"), 128)
            return {
                "classification": "CONFIRMED_THREAT",
                "severity": "CRITICAL",
                "risk_score": 95.0,
                "confidence": 0.95,
                "title": f"Confirmed malware detection by {scanner}",
                "summary": f"Scanner reported signature '{signature}'.",
                "business_impact": "High risk of compromise, data exposure, or service disruption.",
                "recommended_investigation": "Verify scanner quarantine status, inspect host connections, and isolate host after approval.",
                "safe_recovery": "Approve non-destructive isolation in Approval Center; restore from clean verified backup if needed.",
            }

        if etype == "SUSPICIOUS_PROCESS":
            proc_name = sanitize_untrusted_text(safe_evidence.get("name", ""), 128)
            proc_lower = proc_name.lower()
            cpu = float(safe_evidence.get("cpu_percent", 0.0) or 0.0)
            mem = float(safe_evidence.get("memory_percent", 0.0) or 0.0)
            matched = [kw for kw in indicators if kw in proc_lower]
            if matched:
                return {
                    "classification": "SUSPICIOUS",
                    "severity": "HIGH",
                    "risk_score": 72.0,
                    "confidence": 0.72,
                    "title": f"Suspicious process name indicator: {proc_name}",
                    "summary": f"Process '{proc_name}' matched indicator(s): {', '.join(matched)}. Not confirmed malware.",
                    "business_impact": "Potential unauthorized workload or security exposure requiring analyst verification.",
                    "recommended_investigation": "Verify binary path, digital signature, parent process, and run an authorized AV scan.",
                    "safe_recovery": "Keep read-only monitoring active and escalate for administrator-approved containment if confirmed malicious.",
                }
            # Crucial rule: legitimate high CPU/RAM workload is NEVER classified as malware
            return {
                "classification": "INFRASTRUCTURE_ANOMALY" if (cpu >= 80.0 or mem >= 85.0) else "NORMAL",
                "severity": "MEDIUM" if (cpu >= 80.0 or mem >= 85.0) else "LOW",
                "risk_score": 25.0 if (cpu >= 80.0 or mem >= 85.0) else 5.0,
                "confidence": 0.65,
                "title": f"High resource usage by {proc_name or 'process'}" if (cpu >= 80.0 or mem >= 85.0) else f"Normal process activity: {proc_name or 'process'}",
                "summary": f"CPU {cpu}%, Memory {mem}%. No malicious indicator matched; high resource usage alone is not malware.",
                "business_impact": "Possible performance degradation if sustained." if (cpu >= 80.0 or mem >= 85.0) else "No security impact detected.",
                "recommended_investigation": "Review workload schedule, recent deployments, and capacity baselines.",
                "safe_recovery": "Use standard capacity optimization or scaling after verification.",
            }

        if etype == "AUTH_FAILURE":
            failures = int(safe_evidence.get("failed_count", 1) or 1)
            if failures >= auth_failure_threshold:
                return {
                    "classification": "SUSPICIOUS",
                    "severity": "HIGH" if failures >= auth_failure_threshold * 2 else "MEDIUM",
                    "risk_score": min(55.0 + failures * 2.0, 90.0),
                    "confidence": 0.78,
                    "title": f"Repeated authentication failures ({failures} attempts)",
                    "summary": f"Detected {failures} failed logins (threshold: {auth_failure_threshold}). Possible brute-force activity.",
                    "business_impact": "Risk of unauthorized account access if credentials are weak.",
                    "recommended_investigation": "Inspect source IP, targeted account names, and verify MFA/fail2ban rules.",
                    "safe_recovery": "Review access policies and rotate affected credentials via administrator workflow.",
                }
            return {
                "classification": "NORMAL",
                "severity": "LOW",
                "risk_score": 10.0,
                "confidence": 0.6,
                "title": f"Authentication failure below threshold ({failures})",
                "summary": f"{failures} failed attempt(s) below policy threshold ({auth_failure_threshold}).",
                "business_impact": "Minimal impact.",
                "recommended_investigation": "Continue routine monitoring.",
                "safe_recovery": "No action required.",
            }

        if etype == "FILE_INTEGRITY":
            changed_path = sanitize_untrusted_text(safe_evidence.get("path", "configured-directory"), 255)
            return {
                "classification": "SUSPICIOUS",
                "severity": "HIGH",
                "risk_score": 68.0,
                "confidence": 0.75,
                "title": f"File integrity change detected: {changed_path}",
                "summary": "File checksum or metadata changed inside an explicitly monitored directory.",
                "business_impact": "Potential unauthorized configuration tampering or unapproved deployment.",
                "recommended_investigation": "Correlate change timestamp with recent deployments and authorized administrator activity.",
                "safe_recovery": "If unauthorized, restore the verified file version after administrator approval.",
            }

        if etype == "RANSOMWARE_INDICATOR":
            ext = sanitize_untrusted_text(safe_evidence.get("extension", ""), 32).lower()
            burst_count = int(safe_evidence.get("modified_files_count", 0) or 0)
            is_indicator = ext in RANSOMWARE_EXTENSIONS or burst_count >= 50
            return {
                "classification": "SUSPICIOUS" if is_indicator else "NORMAL",
                "severity": "CRITICAL" if is_indicator else "LOW",
                "risk_score": 88.0 if is_indicator else 10.0,
                "confidence": 0.7 if is_indicator else 0.5,
                "title": "Possible ransomware behaviour indicator" if is_indicator else "Normal file modification rate",
                "summary": f"Observed {burst_count} modified files (extension: '{ext or 'none'}'). Requires human & AV verification.",
                "business_impact": "Critical risk of data encryption and outage if confirmed." if is_indicator else "No immediate impact.",
                "recommended_investigation": "Check write-heavy processes, verify backups, and run an authorized AV scan.",
                "safe_recovery": "Isolate host after explicit administrator approval; never delete files automatically.",
            }

        if etype in ("OUTBOUND_NETWORK", "SERVICE_CHANGE"):
            return {
                "classification": "SUSPICIOUS",
                "severity": "MEDIUM",
                "risk_score": 50.0,
                "confidence": 0.6,
                "title": f"{etype.replace('_', ' ').title()} detected",
                "summary": sanitize_untrusted_text(safe_evidence.get("detail", "Unusual change observed."), 300),
                "business_impact": "Potential unauthorized egress or persistence change.",
                "recommended_investigation": "Verify against approved firewall rules, deployments, and startup configuration.",
                "safe_recovery": "Revert unauthorized change through standard change management.",
            }

        return {
            "classification": "INFRASTRUCTURE_ANOMALY",
            "severity": "LOW",
            "risk_score": 20.0,
            "confidence": 0.5,
            "title": sanitize_untrusted_text(etype.replace("_", " ").title(), 120),
            "summary": "Unclassified telemetry signal recorded for review.",
            "business_impact": "Insufficient evidence for confirmed security impact.",
            "recommended_investigation": "Correlate with host metrics and logs.",
            "safe_recovery": "Read-only monitoring.",
        }

    @staticmethod
    def build_security_doctor_report(
        hostname: Optional[str],
        telemetry: Optional[Dict[str, Any]],
        security_events: List[Dict[str, Any]],
        av_status: Dict[str, Any],
        is_agent_stale: bool,
    ) -> Dict[str, Any]:
        """Explainable combined Infrastructure Health Score + Security Risk Score without hiding missing data."""
        if not telemetry:
            return {
                "hostname": hostname,
                "status": "Insufficient Data",
                "infrastructure_health_score": None,
                "security_risk_score": None,
                "missing_data": ["No live host telemetry available for this server."],
                "antivirus_status": av_status,
                "recommendations": ["Install and connect the InfraMind monitoring agent to enable assessment."],
            }

        cpu = float(telemetry.get("cpu", {}).get("utilization_percent", 0.0) or 0.0)
        mem = float(telemetry.get("memory", {}).get("utilization_percent", 0.0) or 0.0)
        disk = float(telemetry.get("disk", {}).get("utilization_percent", 0.0) or 0.0)

        infra_penalty = (
            (max(cpu - 70.0, 0.0) * 0.8)
            + (max(mem - 75.0, 0.0) * 0.8)
            + (max(disk - 80.0, 0.0) * 1.2)
            + (20.0 if is_agent_stale else 0.0)
        )
        infra_health = round(max(0.0, min(100.0, 100.0 - infra_penalty)), 1)

        open_events = [e for e in security_events if e.get("status") not in ("RESOLVED", "FALSE_POSITIVE")]
        confirmed = [e for e in open_events if e.get("classification") == "CONFIRMED_THREAT"]
        suspicious = [e for e in open_events if e.get("classification") == "SUSPICIOUS"]

        sec_risk = round(min(100.0, max((float(e.get("risk_score", 0.0)) for e in open_events), default=0.0)), 1)

        if is_agent_stale:
            overall_status = "Agent Offline"
        elif confirmed:
            overall_status = "Confirmed Threat"
        elif suspicious:
            overall_status = "Suspicious"
        elif infra_health < 70.0:
            overall_status = "Investigation Required"
        else:
            overall_status = "Healthy"

        missing = []
        if not av_status["clamav"]["available"] and not av_status["microsoft_defender"]["available"]:
            missing.append("Customer-host antivirus availability is not verified.")
        missing.append("Backup status not reported (no backup evidence provided).")

        recs = []
        if confirmed:
            recs.append("URGENT: Review confirmed malware detections in Approval Center and approve non-destructive isolation.")
        if suspicious:
            recs.append("Investigate open suspicious security events before taking containment action.")
        if disk >= 85.0:
            recs.append(f"Disk utilization is {disk}%. Plan log rotation or storage expansion to prevent outage.")
        if not recs:
            recs.append("No urgent issues detected. Keep read-only monitoring active.")

        return {
            "hostname": hostname,
            "status": overall_status,
            "infrastructure_health_score": infra_health,
            "security_risk_score": sec_risk,
            "open_security_events": len(open_events),
            "confirmed_threats": len(confirmed),
            "suspicious_events": len(suspicious),
            "missing_data": missing,
            "antivirus_status": av_status,
            "recommendations": recs,
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
        }
