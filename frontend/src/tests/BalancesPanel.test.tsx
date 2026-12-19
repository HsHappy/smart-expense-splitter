import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { BalancesPanel } from '../components/BalancesPanel';
import { GroupBalancesResponse } from '../types/api';

describe('BalancesPanel', () => {
  const sampleBalances: GroupBalancesResponse = {
    members: [
      { user_id: 1, net_balance_kurus: 96000 },
      { user_id: 2, net_balance_kurus: -96000 },
    ],
    simplified_transfers: [
      { from_user_id: 2, to_user_id: 1, amount_kurus: 96000 },
    ],
    pending_settlements_count: 2,
  };

  const memberMap = {
    1: { display_name: 'Alice' },
    2: { display_name: 'Bob' },
  };

  it('formats 96000 kurus cleanly as 960,00 TL and renders member balances', () => {
    render(
      <BalancesPanel
        balances={sampleBalances}
        memberMap={memberMap}
        currentUserId={1}
        onMarkPaid={vi.fn()}
      />
    );

    expect(screen.getByText('+960,00 TL')).toBeInTheDocument();
    expect(screen.getByText('-960,00 TL')).toBeInTheDocument();
    expect(screen.getAllByText('Alice').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Bob').length).toBeGreaterThanOrEqual(1);
  });

  it('displays pending settlement warning indicator when pending_settlements_count > 0', () => {
    render(
      <BalancesPanel
        balances={sampleBalances}
        memberMap={memberMap}
        currentUserId={1}
        onMarkPaid={vi.fn()}
      />
    );

    expect(
      screen.getByText(/2 pending settlements awaiting confirmation/i)
    ).toBeInTheDocument();
  });

  it('shows simplified transfer list and invokes onMarkPaid on button click', async () => {
    const user = userEvent.setup();
    const handleMarkPaid = vi.fn();

    render(
      <BalancesPanel
        balances={sampleBalances}
        memberMap={memberMap}
        currentUserId={2}
        onMarkPaid={handleMarkPaid}
      />
    );

    const markPaidBtn = screen.getByRole('button', { name: /mark paid/i });
    expect(markPaidBtn).toBeInTheDocument();

    await user.click(markPaidBtn);

    expect(handleMarkPaid).toHaveBeenCalledWith({
      from_user_id: 2,
      to_user_id: 1,
      amount_kurus: 96000,
    });
  });
});
