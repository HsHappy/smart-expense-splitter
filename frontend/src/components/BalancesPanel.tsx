import React from 'react';
import { AlertCircle, ArrowRight, CheckCircle2, DollarSign } from 'lucide-react';
import { GroupBalancesResponse, TransferSuggestionResponse } from '../types/api';
import { formatKurusToTl } from '../utils/money';

interface BalancesPanelProps {
  balances: GroupBalancesResponse;
  memberMap: Record<number, { display_name: string }>;
  currentUserId: number;
  onMarkPaid: (transfer: TransferSuggestionResponse) => void;
}

export const BalancesPanel: React.FC<BalancesPanelProps> = ({
  balances,
  memberMap,
  currentUserId: _currentUserId,
  onMarkPaid,
}) => {
  const formatNetBalance = (kurus: number): string => {
    if (kurus > 0) {
      return `+${formatKurusToTl(kurus)}`;
    }
    return formatKurusToTl(kurus);
  };

  return (
    <div className="space-y-6">
      {balances.pending_settlements_count > 0 && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-2.5 p-3.5 bg-amberPending-light border border-amberPending/30 rounded-xl text-amberPending text-sm font-medium"
        >
          <AlertCircle className="w-5 h-5 shrink-0" aria-hidden="true" />
          <span>
            {balances.pending_settlements_count}{' '}
            {balances.pending_settlements_count === 1
              ? 'pending settlement awaiting confirmation'
              : 'pending settlements awaiting confirmation'}
          </span>
        </div>
      )}

      {/* Member Net Balances Table */}
      <section className="bg-surface border border-hairline rounded-xl p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slateInk-primary flex items-center gap-2">
            <DollarSign className="w-4 h-4 text-pine" aria-hidden="true" />
            Member Net Balances
          </h2>
          <span className="text-xs text-slateInk-secondary font-medium">Exact Ledger State</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Group member net balances table</caption>
            <thead>
              <tr className="border-b border-hairline text-slateInk-secondary text-xs uppercase tracking-wider">
                <th scope="col" className="pb-2 font-medium">
                  Member
                </th>
                <th scope="col" className="pb-2 font-medium text-right">
                  Net Balance
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {balances.members.map((member) => {
                const name = memberMap[member.user_id]?.display_name || `User #${member.user_id}`;
                const isPositive = member.net_balance_kurus > 0;
                const isNegative = member.net_balance_kurus < 0;

                return (
                  <tr key={member.user_id} className="hover:bg-canvas/50 transition-colors">
                    <td className="py-2.5 text-slateInk-primary font-medium">{name}</td>
                    <td
                      className={`py-2.5 text-right font-semibold tabular-nums ${
                        isPositive
                          ? 'text-pine'
                          : isNegative
                            ? 'text-crimsonDebt'
                            : 'text-slateInk-secondary'
                      }`}
                    >
                      {formatNetBalance(member.net_balance_kurus)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Simplified Transfers (Minimum Cash Flow) */}
      <section className="bg-surface border border-hairline rounded-xl p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slateInk-primary">
              Simplified Debt Transfers
            </h2>
            <p className="text-xs text-slateInk-secondary mt-0.5">
              Minimized transactions needed to settle all debts
            </p>
          </div>
          <span className="text-xs px-2.5 py-1 bg-pine-light text-pine font-medium rounded-full">
            {balances.simplified_transfers.length}{' '}
            {balances.simplified_transfers.length === 1 ? 'Transfer' : 'Transfers'}
          </span>
        </div>

        {balances.simplified_transfers.length === 0 ? (
          <div className="flex items-center justify-center gap-2 p-6 text-sm text-slateInk-secondary bg-canvas rounded-lg">
            <CheckCircle2 className="w-4 h-4 text-pine" aria-hidden="true" />
            <span>All group balances are settled! No payments required.</span>
          </div>
        ) : (
          <ul className="divide-y divide-hairline">
            {balances.simplified_transfers.map((transfer, idx) => {
              const fromName =
                memberMap[transfer.from_user_id]?.display_name || `User #${transfer.from_user_id}`;
              const toName =
                memberMap[transfer.to_user_id]?.display_name || `User #${transfer.to_user_id}`;

              return (
                <li
                  key={idx}
                  className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div className="flex items-center gap-2 text-sm">
                    <span className="font-semibold text-slateInk-primary">{fromName}</span>
                    <ArrowRight className="w-4 h-4 text-slateInk-secondary shrink-0" aria-hidden="true" />
                    <span className="font-semibold text-slateInk-primary">{toName}</span>
                    <span className="text-slateInk-secondary ml-1">owes</span>
                    <span className="font-bold text-slateInk-primary tabular-nums">
                      {formatKurusToTl(transfer.amount_kurus)}
                    </span>
                  </div>

                  <button
                    type="button"
                    onClick={() => onMarkPaid(transfer)}
                    className="inline-flex items-center justify-center px-3 py-1.5 text-xs font-semibold text-pine hover:text-white bg-pine-light hover:bg-pine border border-pine/30 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                  >
                    Mark Paid
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
};
