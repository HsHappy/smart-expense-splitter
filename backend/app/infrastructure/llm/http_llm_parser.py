"""HTTP LLM expense parser adapter for OpenAI and Gemini APIs with automatic fallback."""

import json
import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.application.parser_service import (
    ExpenseDraft,
    GroupMemberRef,
    SplitParticipantDraft,
)
from app.domain.money import SplitType
from app.infrastructure.llm.fallback_parser import (
    RuleBasedFallbackParser,
    normalize_turkish,
)

logger = logging.getLogger(__name__)


class _RawLLMParticipant(BaseModel):
    user_id: int | None = None
    display_name: str
    share_amount_kurus: int | None = None
    percentage_bps: int | None = None


class _RawLLMExpenseResponse(BaseModel):
    title: str = "Harcama"
    total_amount_kurus: int
    paid_by_user_id: int | None = None
    split_type: SplitType = SplitType.EQUAL
    participants: list[_RawLLMParticipant] = Field(default_factory=list)


def _build_system_prompt(members: list[GroupMemberRef], current_user_id: int) -> str:
    """Build system instructions with group members and output JSON schema strictly separated."""
    members_list = [{"user_id": m.user_id, "display_name": m.display_name} for m in members]
    members_json = json.dumps(members_list, ensure_ascii=False)
    return (
        "You are a financial expense parser for a shared expense tracker.\n"
        "Your task is to parse user text into a structured JSON expense object.\n"
        f"Active group members: {members_json}\n"
        f"Default current user ID (payer if unspecified): {current_user_id}\n\n"
        "Rules:\n"
        "1. All amounts MUST be integers in kuruş (1 TL = 100 kuruş). "
        "E.g. 960 TL -> 96000, 640.50 TL -> 64050.\n"
        "2. split_type must be one of: 'EQUAL', 'EXACT', 'PERCENTAGE'.\n"
        "3. Match participant names to the active group members list. "
        "If a person is mentioned who is not in the group, set user_id to null.\n"
        "4. Output MUST be valid raw JSON with this exact schema:\n"
        "{\n"
        '  "title": "string",\n'
        '  "total_amount_kurus": integer,\n'
        '  "paid_by_user_id": integer or null,\n'
        '  "split_type": "EQUAL" | "EXACT" | "PERCENTAGE",\n'
        '  "participants": [\n'
        '    {"user_id": integer or null, "display_name": "string", '
        '"share_amount_kurus": integer or null, "percentage_bps": integer or null}\n'
        "  ]\n"
        "}"
    )


class HTTPLLMExpenseParser:
    """HTTP client calling LLM completion APIs with strict JSON validation and degradation."""

    def __init__(
        self,
        provider: str = "fallback",
        api_key: str = "",
        model: str = "",
        base_url: str = "",
        timeout: float = 10.0,
        fallback_parser: RuleBasedFallbackParser | None = None,
    ) -> None:
        self.provider = provider.lower()
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.timeout = timeout
        self.fallback = fallback_parser or RuleBasedFallbackParser()

    async def parse(
        self,
        text: str,
        members: list[GroupMemberRef],
        current_user_id: int,
    ) -> ExpenseDraft:
        """Parse natural language expense with LLM, falling back cleanly on any failure."""
        # 1. Missing API key -> immediate fallback
        if not self.api_key:
            draft = await self.fallback.parse(text, members, current_user_id)
            draft.warnings.append("LLM API key not configured; fell back to rule-based parser.")
            return draft

        system_prompt = _build_system_prompt(members, current_user_id)

        # 2. Call LLM provider via HTTP
        try:
            content_str = await self._call_provider(text, system_prompt)
        except (httpx.HTTPError, TimeoutError, Exception) as exc:
            logger.warning("LLM request failed (%s): %s", type(exc).__name__, exc)
            draft = await self.fallback.parse(text, members, current_user_id)
            draft.warnings.append(
                f"LLM request timed out or failed ({type(exc).__name__}); "
                "fell back to rule-based parser."
            )
            return draft

        # 3. Parse JSON safely
        try:
            cleaned_json = self._clean_json_markdown(content_str)
            raw_data = json.loads(cleaned_json)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("LLM output is not valid JSON: %s", exc)
            draft = await self.fallback.parse(text, members, current_user_id)
            draft.warnings.append("LLM returned invalid JSON; fell back to rule-based parser.")
            return draft

        # 4. Validate through Pydantic schema
        try:
            parsed_resp = _RawLLMExpenseResponse.model_validate(raw_data)
        except ValidationError as exc:
            logger.warning("LLM JSON failed schema validation: %s", exc)
            draft = await self.fallback.parse(text, members, current_user_id)
            draft.warnings.append("LLM response violated schema; fell back to rule-based parser.")
            return draft

        # 5. Reconcile against active members and monetary invariants
        return self._reconcile(parsed_resp, members, current_user_id)

    async def _call_provider(self, user_text: str, system_prompt: str) -> str:
        """Execute provider-specific async HTTP request with strict user message isolation."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if self.provider == "gemini":
                url = self.base_url or (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{self.model or 'gemini-1.5-flash'}:generateContent?key={self.api_key}"
                )
                payload: dict[str, Any] = {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_text}]}],
                    "generationConfig": {"response_mime_type": "application/json"},
                }
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
                return str(data["candidates"][0]["content"]["parts"][0]["text"])

            # Default / OpenAI compatible
            url = self.base_url or "https://api.openai.com/v1/chat/completions"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            payload = {
                "model": self.model or "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                ],
                "response_format": {"type": "json_object"},
            }
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"])

    @staticmethod
    def _clean_json_markdown(content: str) -> str:
        """Strip markdown code fence blocks if returned by LLM."""
        stripped = content.strip()
        if stripped.startswith("```"):
            stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
            stripped = re.sub(r"\s*```$", "", stripped)
        return stripped.strip()

    def _reconcile(
        self,
        raw: _RawLLMExpenseResponse,
        members: list[GroupMemberRef],
        current_user_id: int,
    ) -> ExpenseDraft:
        """Validate member IDs, calculate totals, and record warnings for mismatches."""
        warnings: list[str] = []
        member_id_map = {m.user_id: m for m in members}
        norm_name_map = {normalize_turkish(m.display_name): m for m in members}

        # 1. Reconcile Payer
        paid_by_id = raw.paid_by_user_id
        if paid_by_id is not None:
            if paid_by_id not in member_id_map:
                warnings.append(
                    f"Payer ID {paid_by_id} is not an active member; defaulted to current user."
                )
                paid_by_id = current_user_id
        else:
            paid_by_id = current_user_id

        # 2. Reconcile Participants
        reconciled_participants: list[SplitParticipantDraft] = []
        for p in raw.participants:
            matched_user_id: int | None = None
            display_name = p.display_name

            if p.user_id is not None and p.user_id in member_id_map:
                matched_user_id = p.user_id
                display_name = member_id_map[p.user_id].display_name
            else:
                norm_p_name = normalize_turkish(p.display_name)
                if norm_p_name in norm_name_map:
                    matched = norm_name_map[norm_p_name]
                    matched_user_id = matched.user_id
                    display_name = matched.display_name
                else:
                    warnings.append(
                        f"Unknown participant '{p.display_name}' could not be matched to a member."
                    )

            reconciled_participants.append(
                SplitParticipantDraft(
                    user_id=matched_user_id,
                    display_name=display_name,
                    share_amount_kurus=p.share_amount_kurus,
                    percentage_bps=p.percentage_bps,
                )
            )

        # 3. Reconcile share amounts against total_amount_kurus
        if raw.split_type == SplitType.EXACT:
            share_sum = sum(p.share_amount_kurus or 0 for p in reconciled_participants)
            if share_sum != raw.total_amount_kurus:
                warnings.append(
                    f"Sum of participant shares ({share_sum}) does not match "
                    f"total amount ({raw.total_amount_kurus})."
                )
        elif raw.split_type == SplitType.PERCENTAGE:
            bps_sum = sum(p.percentage_bps or 0 for p in reconciled_participants)
            if bps_sum != 10000:
                warnings.append(
                    f"Sum of participant percentages ({bps_sum} bps) does not equal 100.00%."
                )

        return ExpenseDraft(
            title=raw.title[:200] if raw.title else "Harcama",
            total_amount_kurus=raw.total_amount_kurus,
            paid_by_user_id=paid_by_id,
            split_type=raw.split_type,
            participants=reconciled_participants,
            warnings=warnings,
            parser_source="llm",
        )
