import { ExpenseCreateRequest, ExpenseDraft, ExpenseParticipantInput } from '../types/api';

/**
 * Safely maps an ExpenseDraft to an ExpenseCreateRequest payload.
 *
 * Guarantees:
 * - EQUAL split participants always have value = null (satisfies backend allocate_splits invariant).
 * - PERCENTAGE split participants have value = percentage_bps.
 * - EXACT split participants have value = share_amount_kurus.
 * - Throws an Error if any participant has an unresolved user_id (null).
 * - Throws an Error if duplicate user_ids are detected.
 * - Throws an Error if no participants are included.
 */
export function mapDraftToExpenseCreateRequest(
  draft: ExpenseDraft,
  defaultPayerId: number
): ExpenseCreateRequest {
  const paidBy = draft.paid_by_user_id ?? defaultPayerId;
  if (!paidBy || paidBy <= 0) {
    throw new Error('A valid paying member must be selected.');
  }

  if (!draft.title.trim()) {
    throw new Error('Expense title cannot be empty.');
  }

  if (draft.total_amount_kurus <= 0) {
    throw new Error('Total amount must be greater than zero.');
  }

  const seenUserIds = new Set<number>();
  const participants: ExpenseParticipantInput[] = [];

  for (const p of draft.participants) {
    if (p.user_id === null || p.user_id === undefined || p.user_id <= 0) {
      throw new Error(
        `Participant "${p.display_name || 'Unknown'}" must be assigned to an active group member.`
      );
    }

    if (seenUserIds.has(p.user_id)) {
      throw new Error(`Duplicate participant detected for member #${p.user_id}.`);
    }
    seenUserIds.add(p.user_id);

    let val: number | null = null;
    if (draft.split_type === 'EXACT') {
      val = p.share_amount_kurus ?? null;
    } else if (draft.split_type === 'PERCENTAGE') {
      val = p.percentage_bps ?? null;
    } else {
      // EQUAL split MUST always have value: null
      val = null;
    }

    participants.push({
      user_id: p.user_id,
      value: val,
    });
  }

  if (participants.length === 0) {
    throw new Error('At least one participant must be included in the expense.');
  }

  return {
    title: draft.title.trim(),
    total_amount_kurus: draft.total_amount_kurus,
    paid_by_user_id: paidBy,
    split_type: draft.split_type,
    participants,
  };
}
