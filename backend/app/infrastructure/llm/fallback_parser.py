"""Rule-based natural language expense parser fallback adapter."""

import re
from decimal import Decimal
from typing import Final

from app.application.parser_service import (
    ExpenseDraft,
    GroupMemberRef,
    SplitParticipantDraft,
)
from app.domain.money import (
    DomainValidationError,
    SplitParticipantInput,
    SplitType,
    allocate_splits,
)

TURKISH_CHAR_MAP: Final[dict[str, str]] = {
    "İ": "i",
    "I": "ı",
    "Ş": "ş",
    "Ğ": "ğ",
    "Ü": "ü",
    "Ö": "ö",
    "Ç": "ç",
    "ı": "i",
    "ş": "s",
    "ğ": "g",
    "ü": "u",
    "ö": "o",
    "ç": "c",
}

EVERYONE_KEYWORDS: Final[set[str]] = {
    "herkes",
    "everyone",
    "all",
    "tüm grup",
    "tum grup",
    "hepimiz",
    "bütün grup",
    "butun grup",
}


def normalize_turkish(text: str) -> str:
    """Normalize Turkish characters to lowercase ASCII equivalents for tolerant matching."""
    out = text
    for char, repl in TURKISH_CHAR_MAP.items():
        out = out.replace(char, repl)
    return out.lower()


def parse_kurus_amount(amount_str: str) -> int:
    """Parse monetary string to integer kuruş without any float arithmetic."""
    s = amount_str.strip().replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")

    dec = Decimal(s)
    return int((dec * Decimal(100)).to_integral_value())


class RuleBasedFallbackParser:
    """Deterministic regex & rule-based parser for Turkish and English expense phrases."""

    async def parse(
        self,
        text: str,
        members: list[GroupMemberRef],
        current_user_id: int,
    ) -> ExpenseDraft:
        """Parse natural language sentence into a draft using deterministic regex matching."""
        warnings: list[str] = []
        raw_text = text.strip()
        norm_text = normalize_turkish(raw_text)

        # 1. Extract monetary amount
        # Prioritize numbers with currency keywords (TL, ₺, TRY, lira)
        curr_pattern = re.compile(
            r"(?:₺|TRY|try)?\s*(\d+(?:[.,]\d{1,2})?)\s*(?:TL|tl|Tl|tL|₺|TRY|try|lira|Lira|lirası)?",
            re.IGNORECASE,
        )
        amount_matches = list(curr_pattern.finditer(raw_text))

        # Filter out matches that are empty or purely 0
        total_amount_kurus = 0
        amount_span: tuple[int, int] | None = None

        # Look for match with explicit currency symbol first
        for m in amount_matches:
            full_match = m.group(0).strip()
            num_part = m.group(1)
            if not num_part:
                continue
            has_currency = any(c in full_match.lower() for c in ("tl", "₺", "try", "lira"))
            if has_currency:
                try:
                    total_amount_kurus = parse_kurus_amount(num_part)
                    amount_span = m.span()
                    break
                except Exception:
                    continue

        # If no explicit currency symbol found, take the first valid number match
        if amount_span is None:
            for m in amount_matches:
                num_part = m.group(1)
                if not num_part:
                    continue
                try:
                    total_amount_kurus = parse_kurus_amount(num_part)
                    amount_span = m.span()
                    break
                except Exception:
                    continue

        if total_amount_kurus <= 0:
            warnings.append("Could not extract a valid expense amount.")

        # 2. Extract Payer (e.g., 'Ali ödedi', 'ödeyen: Ali', 'paid by Ali')
        paid_by_user_id = current_user_id
        payer_found = False

        # Sort members by name length descending to avoid partial matches
        sorted_members = sorted(members, key=lambda m: len(m.display_name), reverse=True)

        for member in sorted_members:
            norm_name = normalize_turkish(member.display_name)
            # Patterns: "X ödedi", "X paid", "ödeyen X", "paid by X"
            payer_patterns = [
                rf"\b{re.escape(norm_name)}\b\s+(?:odedi|tarafindan odendi|karsiladi|verdi|paid)",
                rf"(?:odeyen|odeme|paid by|payer)\s*[:=]?\s*\b{re.escape(norm_name)}\b",
            ]
            for pat in payer_patterns:
                if re.search(pat, norm_text):
                    paid_by_user_id = member.user_id
                    payer_found = True
                    break
            if payer_found:
                break

        # 3. Extract Exclusions (e.g. 'Ayşe hariç', 'excluding Ayse', 'Ali haricinde')
        # Limit search to the clause immediately preceding/following the keyword to avoid greediness
        excluded_ids: set[int] = set()
        norm_text_for_participants = norm_text

        # Turkish exclusion: words immediately preceding 'haric|disinda|haricinde|olmadan'
        tr_excl_kw = re.search(r"\b(?:haric|disinda|haricinde|olmadan)\b", norm_text)
        if tr_excl_kw:
            prefix = norm_text[: tr_excl_kw.start()]
            # Split by punctuation or clause boundaries (odedi, paid, esit)
            clause_match = re.split(r"[,;.\n]|\b(?:odedi|ödedi|paid|esit|eşit)\b", prefix)
            clause = clause_match[-1] if clause_match else prefix
            clause_start = tr_excl_kw.start() - len(clause)
            for member in sorted_members:
                norm_name = normalize_turkish(member.display_name)
                if re.search(rf"\b{re.escape(norm_name)}\b", clause):
                    excluded_ids.add(member.user_id)
            # Mask local exclusion clause so excluded names are not re-counted as participants
            norm_text_for_participants = (
                norm_text[: max(0, clause_start)] + " " + norm_text[tr_excl_kw.end() :]
            )

        # English exclusion: words immediately following 'except|without|excluding'
        en_excl_kw = re.search(r"\b(?:except|without|excluding)\s+([^,;.\n]+)", norm_text)
        if en_excl_kw:
            clause = en_excl_kw.group(1)
            for member in sorted_members:
                norm_name = normalize_turkish(member.display_name)
                if re.search(rf"\b{re.escape(norm_name)}\b", clause):
                    excluded_ids.add(member.user_id)
            norm_text_for_participants = (
                norm_text[: en_excl_kw.start()] + " " + norm_text[en_excl_kw.end() :]
            )

        # 4. Determine Participants and Split Type
        participants: list[GroupMemberRef] = []
        is_everyone = any(
            re.search(rf"\b{re.escape(k)}\b", norm_text_for_participants) for k in EVERYONE_KEYWORDS
        )

        # Check which members are explicitly mentioned outside of the exclusion clause
        mentioned_members = []
        for member in sorted_members:
            if member.user_id in excluded_ids:
                continue
            norm_name = normalize_turkish(member.display_name)
            if re.search(rf"\b{re.escape(norm_name)}\b", norm_text_for_participants):
                mentioned_members.append(member)

        has_explicit_participant_list = mentioned_members and not (
            payer_found
            and len(mentioned_members) == 1
            and mentioned_members[0].user_id == paid_by_user_id
        )

        if has_explicit_participant_list:
            participants = [m for m in mentioned_members if m.user_id not in excluded_ids]
        elif excluded_ids:
            # All members except excluded ones
            participants = [m for m in members if m.user_id not in excluded_ids]
        elif is_everyone:
            # Everyone in the group
            participants = list(members)
        else:
            # Default to all members
            participants = list(members)

        # 5. Extract Title
        title = "Harcama"
        if amount_span:
            # Text before the amount
            prefix = raw_text[: amount_span[0]].strip().strip(",").strip(":")
            if prefix:
                title = prefix
            else:
                # Text after amount
                suffix = raw_text[amount_span[1] :].strip().strip(",").strip(":")
                # Strip out payer/split keywords from suffix
                cleaned_suffix = re.sub(
                    r"\b(esit|eşit|herkes|ödedi|odedi|paid|hariç|haric)\b.*$",
                    "",
                    suffix,
                    flags=re.IGNORECASE,
                ).strip()
                if cleaned_suffix:
                    title = cleaned_suffix

        # Clean title from trailing split/status words
        title = re.sub(
            r"\b(esit|eşit|herkes|ödedi|odedi|paid|hariç|haric)\b.*$",
            "",
            title,
            flags=re.IGNORECASE,
        ).strip()
        if not title:
            title = "Harcama"

        # 6. Allocate shares
        split_type = SplitType.EQUAL
        alloc_map: dict[int, int] = {}
        if total_amount_kurus > 0 and participants:
            try:
                inputs = [SplitParticipantInput(user_id=p.user_id) for p in participants]
                allocated = allocate_splits(total_amount_kurus, split_type, inputs)
                alloc_map = {a.user_id: a.share_amount_kurus for a in allocated}
            except DomainValidationError as err:
                warnings.append(str(err))

        participant_drafts = [
            SplitParticipantDraft(
                user_id=p.user_id,
                display_name=p.display_name,
                share_amount_kurus=alloc_map.get(p.user_id),
                percentage_bps=None,
            )
            for p in participants
        ]

        return ExpenseDraft(
            title=title[:200],
            total_amount_kurus=total_amount_kurus,
            paid_by_user_id=paid_by_user_id,
            split_type=split_type,
            participants=participant_drafts,
            warnings=warnings,
            parser_source="fallback",
        )
