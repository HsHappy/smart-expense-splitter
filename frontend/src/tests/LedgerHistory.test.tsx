import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { LedgerHistory } from '../components/LedgerHistory';
import { ExpenseResponse, GroupMemberResponse } from '../types/api';
import { api } from '../api/client';

vi.mock('../api/client', () => ({
  api: {
    expenses: {
      update: vi.fn(),
      reverse: vi.fn(),
    },
  },
  ApiError: class extends Error {
    status: number;
    detail: string;
    constructor(status: number, detail: string) {
      super(detail);
      this.status = status;
      this.detail = detail;
    }
  },
}));

describe('LedgerHistory', () => {
  const sampleMembers: GroupMemberResponse[] = [
    { id: 1, group_id: 10, user_id: 1, role: 'OWNER', joined_at: '2026-01-01', left_at: null },
    { id: 2, group_id: 10, user_id: 2, role: 'MEMBER', joined_at: '2026-01-01', left_at: null },
  ];

  const memberMap = {
    1: { display_name: 'Alice' },
    2: { display_name: 'Bob' },
  };

  const sampleExpenses: ExpenseResponse[] = [
    {
      id: 101,
      group_id: 10,
      paid_by_user_id: 1,
      created_by_user_id: 1,
      title: 'Groceries',
      total_amount_kurus: 20000,
      currency: 'TRY',
      split_type: 'EQUAL',
      entry_type: 'EXPENSE',
      reverses_expense_id: null,
      created_at: '2026-01-01T12:00:00Z',
      splits: [
        { id: 1, expense_id: 101, user_id: 1, share_amount_kurus: 10000, created_at: '2026-01-01T12:00:00Z' },
        { id: 2, expense_id: 101, user_id: 2, share_amount_kurus: 10000, created_at: '2026-01-01T12:00:00Z' },
      ],
      is_reversed: false,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders ledger entries with details', () => {
    render(
      <LedgerHistory
        groupId={10}
        expenses={sampleExpenses}
        memberMap={memberMap}
        currentUserId={1}
        groupCreatorId={1}
        members={sampleMembers}
        onRefresh={vi.fn()}
      />
    );

    expect(screen.getByText('Groceries')).toBeInTheDocument();
    expect(screen.getByText('200,00 TL')).toBeInTheDocument();
    expect(screen.getAllByText('Alice').length).toBeGreaterThanOrEqual(1);
  });

  it('opens edit modal and submits updated EQUAL split with value: null', async () => {
    const user = userEvent.setup();
    const handleRefresh = vi.fn();
    vi.mocked(api.expenses.update).mockResolvedValueOnce({} as unknown as ExpenseResponse);

    render(
      <LedgerHistory
        groupId={10}
        expenses={sampleExpenses}
        memberMap={memberMap}
        currentUserId={1}
        groupCreatorId={1}
        members={sampleMembers}
        onRefresh={handleRefresh}
      />
    );

    const editBtn = screen.getByRole('button', { name: /edit/i });
    await user.click(editBtn);

    const titleInput = screen.getByLabelText(/^Title$/i);
    await user.clear(titleInput);
    await user.type(titleInput, 'Supermarket');

    const updateBtn = screen.getByRole('button', { name: /update expense/i });
    await user.click(updateBtn);

    expect(api.expenses.update).toHaveBeenCalledWith(
      10,
      101,
      expect.objectContaining({
        title: 'Supermarket',
        total_amount_kurus: 20000,
        split_type: 'EQUAL',
        participants: [
          { user_id: 1, value: null },
          { user_id: 2, value: null },
        ],
      })
    );
    expect(handleRefresh).toHaveBeenCalled();
  });

  it('submits updated EXACT split with per-member kurus values', async () => {
    const user = userEvent.setup();
    const handleRefresh = vi.fn();
    vi.mocked(api.expenses.update).mockResolvedValueOnce({} as unknown as ExpenseResponse);

    render(
      <LedgerHistory
        groupId={10}
        expenses={sampleExpenses}
        memberMap={memberMap}
        currentUserId={1}
        groupCreatorId={1}
        members={sampleMembers}
        onRefresh={handleRefresh}
      />
    );

    const editBtn = screen.getByRole('button', { name: /edit/i });
    await user.click(editBtn);

    // Switch to EXACT split
    const splitSelect = screen.getByLabelText(/Split Strategy/i);
    await user.selectOptions(splitSelect, 'EXACT');

    // Fill exact values: Alice 120,00 TL (12000 kurus), Bob 80,00 TL (8000 kurus) => sum = 200,00 TL
    const aliceValInput = screen.getByLabelText(/Alice/i);
    const bobValInput = screen.getByLabelText(/Bob/i);

    await user.clear(aliceValInput);
    await user.type(aliceValInput, '120,00');

    await user.clear(bobValInput);
    await user.type(bobValInput, '80,00');

    const updateBtn = screen.getByRole('button', { name: /update expense/i });
    await user.click(updateBtn);

    expect(api.expenses.update).toHaveBeenCalledWith(
      10,
      101,
      expect.objectContaining({
        split_type: 'EXACT',
        participants: [
          { user_id: 1, value: 12000 },
          { user_id: 2, value: 8000 },
        ],
      })
    );
  });
});
