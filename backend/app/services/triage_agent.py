"""AI Ticket Triage provider protocol, Gemini structured-output implementation, and offline Mock."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from google import genai
from google.genai import types

from app.core.config import Settings, get_settings
from app.models.schemas import (
    RecommendedAction,
    TicketCategory,
    TicketPriority,
    TriageDecision,
)

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

TRIAGE_SYSTEM_PROMPT = """You are TriageFlow, an IT & SaaS support ticket triage specialist.

Analyze the incoming support ticket and the retrieved Knowledge Base (KB) snippets, then return a structured JSON decision matching the required schema.

Strict grounding rules:
1. Ground your `draft_reply` STRICTLY in the provided Knowledge Base snippets.
2. Cite the exact `doc_title` values of the KB snippets you relied on in `citations`.
3. NEVER invent company policies, pricing, SLAs, credentials, internal URLs, or troubleshooting steps that are not explicitly present in the provided KB context.
4. If the provided KB snippets are empty or do NOT directly answer the ticket, you MUST output `confidence` strictly less than 0.5 (e.g., 0.25–0.45), set `recommended_action` to `"escalate_human"`, include no fabricated citations, and explain the knowledge gap in `reasoning`.
5. Set `priority` to `"critical"` for production outages, security breaches, data loss, or company-wide lockouts.
6. Only choose `recommended_action` of `"auto_reply"` or `"trigger_webhook"` when the KB context clearly and completely resolves the user's issue.
"""


@runtime_checkable
class TriageProvider(Protocol):
    """Protocol implemented by all AI ticket triage providers."""

    async def analyze(
        self,
        subject: str,
        body: str,
        kb_chunks: list[dict[str, Any]],
    ) -> TriageDecision:
        """Analyze a ticket alongside retrieved KB chunks and return a structured TriageDecision."""
        ...


def _build_triage_prompt(subject: str, body: str, kb_chunks: list[dict[str, Any]]) -> str:
    if kb_chunks:
        formatted_chunks = "\n\n".join(
            f"[KB Document: {chunk.get('doc_title', 'Untitled')} | "
            f"Similarity: {float(chunk.get('similarity', 0.0)):.2f}]\n"
            f"{chunk.get('content', '')}"
            for chunk in kb_chunks
        )
    else:
        formatted_chunks = "(No relevant Knowledge Base snippets found.)"

    return (
        f"### Incoming Ticket\n"
        f"Subject: {subject}\n"
        f"Body:\n{body}\n\n"
        f"### Retrieved Knowledge Base Context\n"
        f"{formatted_chunks}\n"
    )


class GeminiTriageProvider:
    """Google GenAI structured-output triage provider powered by `gemini-2.5-flash`."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        temperature: float = 0.1,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required when using GeminiTriageProvider.")
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._temperature = temperature

    async def analyze(
        self,
        subject: str,
        body: str,
        kb_chunks: list[dict[str, Any]],
    ) -> TriageDecision:
        prompt = _build_triage_prompt(subject, body, kb_chunks)
        config = types.GenerateContentConfig(
            system_instruction=TRIAGE_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=TriageDecision,
            temperature=self._temperature,
        )

        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=prompt,
            config=config,
        )

        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, TriageDecision):
            return parsed
        if parsed is not None:
            return TriageDecision.model_validate(parsed)

        raw_text = getattr(response, "text", None)
        if not raw_text:
            raise RuntimeError("Gemini returned an empty triage response.")
        return TriageDecision.model_validate_json(raw_text)


class MockTriageProvider:
    """Deterministic offline triage provider for testing and local sandbox runs."""

    def __init__(
        self,
        *,
        fixed_decision: TriageDecision | None = None,
        raise_error: Exception | None = None,
    ) -> None:
        self._fixed_decision = fixed_decision
        self._raise_error = raise_error

    @staticmethod
    def _classify_category(text: str) -> TicketCategory:
        lower = text.lower()
        if any(k in lower for k in ("invoice", "billing", "refund", "charge", "payment", "subscription")):
            return "billing"
        if any(k in lower for k in ("password", "okta", "sso", "mfa", "login", "access", "locked", "permission")):
            return "access"
        if any(k in lower for k in ("vpn", "network", "wifi", "dns", "firewall", "wireguard", "latency")):
            return "network"
        if any(k in lower for k in ("bug", "crash", "exception", "500", "broken", "stack trace", "error")):
            return "bug"
        return "general"

    @staticmethod
    def _classify_priority(text: str) -> TicketPriority:
        lower = text.lower()
        if any(k in lower for k in ("critical", "outage", "production down", "security breach", "p0", "data loss")):
            return "critical"
        if any(k in lower for k in ("urgent", "blocked", "cannot login", "locked out", "broken")):
            return "high"
        if any(k in lower for k in ("help", "reset", "how to", "slow", "issue", "invoice")):
            return "medium"
        return "low"

    async def analyze(
        self,
        subject: str,
        body: str,
        kb_chunks: list[dict[str, Any]],
    ) -> TriageDecision:
        if self._raise_error is not None:
            raise self._raise_error
        if self._fixed_decision is not None:
            return self._fixed_decision

        combined = f"{subject}\n{body}"
        category = self._classify_category(combined)
        priority = self._classify_priority(combined)

        if kb_chunks:
            citations = list(
                dict.fromkeys(
                    str(chunk["doc_title"])
                    for chunk in kb_chunks
                    if chunk.get("doc_title")
                )
            )
            lead_excerpt = str(kb_chunks[0].get("content", "")).strip()
            citation_str = ", ".join(citations) if citations else "Knowledge Base"
            recommended_action: RecommendedAction = (
                "escalate_human" if priority == "critical" else "auto_reply"
            )
            confidence = 0.86 if priority == "critical" else 0.92
            draft_reply = (
                f"Hello,\n\nBased on our documentation ({citation_str}), here are the recommended "
                f"steps for your request:\n\n{lead_excerpt}\n\n"
                "Please reply if you need additional assistance."
            )
            reasoning = (
                f"Matched {len(kb_chunks)} KB snippet(s) ({citation_str}) directly addressing "
                f"this {category} request."
            )
            return TriageDecision(
                category=category,
                priority=priority,
                confidence=confidence,
                draft_reply=draft_reply,
                citations=citations,
                recommended_action=recommended_action,
                reasoning=reasoning,
            )

        return TriageDecision(
            category=category,
            priority=priority,
            confidence=0.35,
            draft_reply=(
                "Thank you for reaching out. We have escalated your request to a support "
                "engineer so they can investigate and follow up with accurate details."
            ),
            citations=[],
            recommended_action="escalate_human",
            reasoning="No relevant Knowledge Base documentation matched this ticket; escalating to human review.",
        )


def get_triage_provider(settings: Settings | None = None) -> TriageProvider:
    """Instantiate the configured TriageProvider from application settings."""
    cfg = settings or get_settings()
    if cfg.triage_provider == "mock":
        return MockTriageProvider()
    return GeminiTriageProvider(
        api_key=cfg.gemini_api_key,
        model=cfg.gemini_model,
    )
