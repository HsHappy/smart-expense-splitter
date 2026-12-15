import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ExpenseDraftModal } from '../components/ExpenseDraftModal';
import { ExpenseDraft, GroupMemberResponse } from '../types/api';

describe('ExpenseDraftModal', () => {
  const sampleDraft: ExpenseDraft = {
    title: 'Dinner at Kadikoy',
    total_amount_kurus: 96000,
    paid_by_user_id: 1,
    split_type: 'EQUAL',
    participants: [
      { user_id: 1, display_name: 'Alice', share_amount_kurus: 48000, percentage_bps: 5000 },
      { user_id: 2, display_name: 'Bob', share_amount_kurus: 48000, percentage_bps: 5000 },
    ],
    warnings: ['Ambiguous participant resolved to Bob', 'Rounding difference adjusted by 1 kurus'],
    parser_source: 'llm',
  };

  const sampleMembers: GroupMemberResponse[] = [
    { id: 1, group_id: 1, user_id: 1, role: 'OWNER', joined_at: '2026-01-01', left_at: null },
    { id: 2, group_id: 1, user_id: 2, role: 'MEMBER', joined_at: '2026-01-01', left_at: null },
    { id: 3, group_id: 1, user_id: 3, role: 'MEMBER', joined_at: '2026-01-01', left_at: null },
  ];

  const memberMap = {
    1: { display_name: 'Alice' },
    2: { display_name: 'Bob' },
    3: { display_name: 'Charlie' },
  };

  it('displays parser warnings and draft details', () => {
    render(
      <ExpenseDraftModal
        isOpen={true}
        draft={sampleDraft}
        onConfirm={vi.fn()}
        onClose={vi.fn()}
      />
    );

    expect(screen.getByText(/Ambiguous participant resolved to Bob/i)).toBeInTheDocument();
    expect(screen.getByText(/Rounding difference adjusted by 1 kurus/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Title/i)).toHaveValue('Dinner at Kadikoy');
    expect(screen.getByLabelText(/Total Amount/i)).toHaveValue('960,00');
  });

  it('lets the user adjust title and amount before confirming', async () => {
    const user = userEvent.setup();
    const handleConfirm = vi.fn();

    render(
      <ExpenseDraftModal
        isOpen={true}
        draft={sampleDraft}
        onConfirm={handleConfirm}
        onClose={vi.fn()}
      />
    );

    const titleInput = screen.getByLabelText(/Title/i);
    const amountInput = screen.getByLabelText(/Total Amount/i);
    const confirmButton = screen.getByRole('button', { name: /confirm/i });

    await user.clear(titleInput);
    await user.type(titleInput, 'Team Dinner');

    await user.clear(amountInput);
    await user.type(amountInput, '1000,00');

    await user.click(confirmButton);

    expect(handleConfirm).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Team Dinner',
        total_amount_kurus: 100000,
      })
    );
  });

  it('calls onClose when Cancel button is clicked', async () => {
    const user = userEvent.setup();
    const handleClose = vi.fn();

    render(
      <ExpenseDraftModal
        isOpen={true}
        draft={sampleDraft}
        onConfirm={vi.fn()}
        onClose={handleClose}
      />
    );

    const cancelButton = screen.getByRole('button', { name: /cancel/i });
    await user.click(cancelButton);

    expect(handleClose).toHaveBeenCalled();
  });

  it('blocks confirmation when a participant is unresolved and allows assigning to a member', async () => {
    const user = userEvent.setup();
    const handleConfirm = vi.fn();

    const unresolvedDraft: ExpenseDraft = {
      title: 'Lunch',
      total_amount_kurus: 30000,
      paid_by_user_id: 1,
      split_type: 'EQUAL',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 15000, percentage_bps: 5000 },
        { user_id: null, display_name: 'Mystery Guest', share_amount_kurus: 15000, percentage_bps: 5000 },
      ],
      warnings: [],
      parser_source: 'fallback',
    };

    render(
      <ExpenseDraftModal
        isOpen={true}
        draft={unresolvedDraft}
        members={sampleMembers}
        memberMap={memberMap}
        onConfirm={handleConfirm}
        onClose={vi.fn()}
      />
    );

    // Initial attempt to confirm without assigning should fail
    const confirmButton = screen.getByRole('button', { name: /confirm/i });
    await user.click(confirmButton);

    expect(handleConfirm).not.toHaveBeenCalled();
    expect(screen.getByText(/Please assign all participants to group members/i)).toBeInTheDocument();

    // Assign the mystery guest to Charlie (user_id 3)
    const select = screen.getByLabelText(/Assign to:/i);
    await user.selectOptions(select, '3');

    // Confirm again
    await user.click(confirmButton);
    expect(handleConfirm).toHaveBeenCalledWith(
      expect.objectContaining({
        participants: expect.arrayContaining([
          expect.objectContaining({ user_id: 1 }),
          expect.objectContaining({ user_id: 3 }),
        ]),
      })
    );
  });

  it('blocks confirmation when duplicate participants are selected', async () => {
    const user = userEvent.setup();
    const handleConfirm = vi.fn();

    const draftWithDupes: ExpenseDraft = {
      title: 'Cafe',
      total_amount_kurus: 20000,
      paid_by_user_id: 1,
      split_type: 'EQUAL',
      participants: [
        { user_id: 1, display_name: 'Alice', share_amount_kurus: 10000, percentage_bps: null },
        { user_id: 1, display_name: 'Alice Copy', share_amount_kurus: 10000, percentage_bps: null },
      ],
      warnings: [],
      parser_source: 'llm',
    };

    render(
      <ExpenseDraftModal
        isOpen={true}
        draft={draftWithDupes}
        members={sampleMembers}
        memberMap={memberMap}
        onConfirm={handleConfirm}
        onClose={vi.fn()}
      />
    );

    const confirmButton = screen.getByRole('button', { name: /confirm/i });
    await user.click(confirmButton);

    expect(handleConfirm).not.toHaveBeenCalled();
    expect(screen.getByText(/Duplicate participant detected/i)).toBeInTheDocument();
  });
});
