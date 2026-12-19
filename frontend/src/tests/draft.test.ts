import { describe, it, expect } from 'vitest';
import { mapDraftToExpenseCreateRequest } from '../utils/draft';
import { ExpenseDraft } from '../types/api';

describe('mapDraftToExpenseCreateRequest', () => {
  it('maps EQUAL split with value: null even if share_amount_kurus is present', () => {
    const draft: ExpenseDraft = {
      title: 'Dinner',
      total_amount_kurus: 96000,
      paid_by_user_id: 1,
      split_type: 'EQUAL',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 48000, percentage_bps: 5000 },
        { user_id: 2, display_name: 'Bob', share_amount_kurus: 48000, percentage_bps: 5000 },
      ],
      warnings: [],
      parser_source: 'llm',
    };

    const req = mapDraftToExpenseCreateRequest(draft, 1);
    expect(req.split_type).toBe('EQUAL');
    expect(req.participants).toEqual([
      { user_id: 1, value: null },
      { user_id: 2, value: null },
    ]);
  });

  it('maps EXACT split with value: share_amount_kurus', () => {
    const draft: ExpenseDraft = {
      title: 'Groceries',
      total_amount_kurus: 50000,
      paid_by_user_id: 2,
      split_type: 'EXACT',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 20000, percentage_bps: null },
        { user_id: 2, display_name: 'Bob', share_amount_kurus: 30000, percentage_bps: null },
      ],
      warnings: [],
      parser_source: 'fallback',
    };

    const req = mapDraftToExpenseCreateRequest(draft, 2);
    expect(req.split_type).toBe('EXACT');
    expect(req.participants).toEqual([
      { user_id: 1, value: 20000 },
      { user_id: 2, value: 30000 },
    ]);
  });

  it('maps PERCENTAGE split with value: percentage_bps', () => {
    const draft: ExpenseDraft = {
      title: 'Hotel',
      total_amount_kurus: 100000,
      paid_by_user_id: 1,
      split_type: 'PERCENTAGE',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 60000, percentage_bps: 6000 },
        { user_id: 2, display_name: 'Bob', share_amount_kurus: 40000, percentage_bps: 4000 },
      ],
      warnings: [],
      parser_source: 'llm',
    };

    const req = mapDraftToExpenseCreateRequest(draft, 1);
    expect(req.split_type).toBe('PERCENTAGE');
    expect(req.participants).toEqual([
      { user_id: 1, value: 6000 },
      { user_id: 2, value: 4000 },
    ]);
  });

  it('throws when a participant user_id is null or unresolved', () => {
    const draft: ExpenseDraft = {
      title: 'Taxi',
      total_amount_kurus: 30000,
      paid_by_user_id: 1,
      split_type: 'EQUAL',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 15000, percentage_bps: null },
        { user_id: null, display_name: 'Unknown Person', share_amount_kurus: 15000, percentage_bps: null },
      ],
      warnings: [],
      parser_source: 'fallback',
    };

    expect(() => mapDraftToExpenseCreateRequest(draft, 1)).toThrow(
      /must be assigned to an active group member/i
    );
  });

  it('throws when duplicate participant user_ids are detected', () => {
    const draft: ExpenseDraft = {
      title: 'Coffee',
      total_amount_kurus: 20000,
      paid_by_user_id: 1,
      split_type: 'EQUAL',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 10000, percentage_bps: null },
        { user_id: 1, display_name: 'Alice Alias', share_amount_kurus: 10000, percentage_bps: null },
      ],
      warnings: [],
      parser_source: 'llm',
    };

    expect(() => mapDraftToExpenseCreateRequest(draft, 1)).toThrow(
      /Duplicate participant detected/i
    );
  });
});
