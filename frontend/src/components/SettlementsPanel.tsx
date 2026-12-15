import React, { useState, useEffect } from 'react';
import {
  CheckCheck,
  XCircle,
  Ban,
  AlertTriangle,
  Loader2,
  DollarSign,
  ArrowRight,
  PlusCircle,
} from 'lucide-react';
import { api, ApiError } from '../api/client';
import {
  GroupMemberResponse,
  SettlementResponse,
} from '../types/api';
import { formatKurusToTl, parseTlToKurus } from '../utils/money';

interface SettlementsPanelProps {
  groupId: number;
  settlements: SettlementResponse[];
  members: GroupMemberResponse[];
  memberMap: Record<number, { display_name: string }>;
  currentUserId: number;
  initialToUserId?: number;
  initialAmountKurus?: number;
  onRefresh: () => void;
}

export const SettlementsPanel: React.FC<SettlementsPanelProps> = ({
  groupId,
  settlements,
  members,
  memberMap,
  currentUserId,
  initialToUserId,
  initialAmountKurus,
  onRefresh,
}) => {
  const eligibleRecipients = members.filter((m) => m.user_id !== currentUserId);

  const [toUserId, setToUserId] = useState<number>(
    initialToUserId || (eligibleRecipients[0]?.user_id ?? 0)
  );
  const [amountStr, setAmountStr] = useState<string>(
    initialAmountKurus ? (initialAmountKurus / 100).toFixed(2).replace('.', ',') : ''
  );
  const [note, setNote] = useState<string>('');

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasWarning, setHasWarning] = useState<boolean>(false);

  useEffect(() => {
    if (initialToUserId) {
      setToUserId(initialToUserId);
    }
    if (initialAmountKurus) {
      const abs = Math.abs(initialAmountKurus);
      const tl = Math.floor(abs / 100);
      const cents = (abs % 100).toString().padStart(2, '0');
      setAmountStr(`${tl},${cents}`);
    }
  }, [initialToUserId, initialAmountKurus]);

  const handleCreateSettlement = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setHasWarning(false);

    if (!toUserId || toUserId === currentUserId) {
      setError('Please select a valid recipient.');
      return;
    }

    const kurus = parseTlToKurus(amountStr);
    if (!kurus || kurus <= 0) {
      setError('Please enter a valid positive payment amount.');
      return;
    }

    setIsLoading(true);
    try {
      const res = await api.settlements.create(groupId, {
        to_user_id: toUserId,
        amount_kurus: kurus,
        note: note.trim() || undefined,
      });

      if (res.has_existing_pending_warning) {
        setHasWarning(true);
      }

      setAmountStr('');
      setNote('');
      onRefresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Failed to record settlement payment.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleAction = async (action: 'confirm' | 'reject' | 'cancel', settlementId: number) => {
    setIsLoading(true);
    setError(null);
    try {
      if (action === 'confirm') {
        await api.settlements.confirm(groupId, settlementId);
      } else if (action === 'reject') {
        await api.settlements.reject(groupId, settlementId);
      } else if (action === 'cancel') {
        await api.settlements.cancel(groupId, settlementId);
      }
      onRefresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError(`Failed to ${action} settlement.`);
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Create Settlement Form */}
      <section className="bg-surface border border-hairline rounded-xl p-5 shadow-sm space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slateInk-primary flex items-center gap-2">
            <DollarSign className="w-4 h-4 text-pine" aria-hidden="true" />
            Record Peer-to-Peer Settlement Payment
          </h2>
          <p className="text-xs text-slateInk-secondary mt-0.5">
            Log a payment you made to a member; creates a PENDING settlement requiring recipient confirmation
          </p>
        </div>

        {hasWarning && (
          <div
            role="alert"
            className="flex items-center gap-2 p-3 bg-amberPending-light border border-amberPending/30 rounded-lg text-amberPending text-xs font-medium"
          >
            <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>
              Warning: Another pending settlement already exists between you and this member.
            </span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 p-3 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg text-crimsonDebt text-xs font-medium"
          >
            <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleCreateSettlement} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label
                htmlFor="settlement-to-user"
                className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
              >
                Pay Recipient
              </label>
              <select
                id="settlement-to-user"
                value={toUserId}
                onChange={(e) => setToUserId(Number(e.target.value))}
                className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
              >
                {eligibleRecipients.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {memberMap[m.user_id]?.display_name || `User #${m.user_id}`}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="settlement-amount"
                className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
              >
                Amount (TL)
              </label>
              <div className="relative">
                <input
                  id="settlement-amount"
                  type="text"
                  inputMode="decimal"
                  value={amountStr}
                  onChange={(e) => setAmountStr(e.target.value)}
                  placeholder="0,00"
                  className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm tabular-nums text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                  required
                />
                <span className="absolute right-3 top-2 text-xs font-semibold text-slateInk-secondary pointer-events-none">
                  TL
                </span>
              </div>
            </div>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="settlement-note"
              className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
            >
              Optional Note
            </label>
            <input
              id="settlement-note"
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. IBAN transfer, cash at cafe"
              className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            />
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={isLoading || eligibleRecipients.length === 0}
              className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-pine hover:bg-pine-hover disabled:opacity-50 disabled:cursor-not-allowed rounded-lg shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              {isLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  <span>Submitting...</span>
                </>
              ) : (
                <>
                  <PlusCircle className="w-4 h-4" aria-hidden="true" />
                  <span>Submit Settlement</span>
                </>
              )}
            </button>
          </div>
        </form>
      </section>

      {/* Settlements History */}
      <section className="bg-surface border border-hairline rounded-xl p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slateInk-primary">Settlement Records</h2>
          <span className="text-xs text-slateInk-secondary font-medium">
            {settlements.length} {settlements.length === 1 ? 'Record' : 'Records'}
          </span>
        </div>

        {settlements.length === 0 ? (
          <div className="text-center py-8 text-slateInk-secondary text-sm bg-canvas/50 rounded-lg">
            No settlement payments recorded yet.
          </div>
        ) : (
          <ul className="divide-y divide-hairline">
            {settlements.map((s) => {
              const senderName =
                memberMap[s.from_user_id]?.display_name || `User #${s.from_user_id}`;
              const recipientName =
                memberMap[s.to_user_id]?.display_name || `User #${s.to_user_id}`;
              const isSender = currentUserId === s.from_user_id;
              const isRecipient = currentUserId === s.to_user_id;
              const formattedDate = new Date(s.created_at).toLocaleString();

              const getStatusBadge = () => {
                switch (s.status) {
                  case 'PENDING':
                    return (
                      <span className="text-xs font-semibold px-2 py-0.5 bg-amberPending-light text-amberPending border border-amberPending/30 rounded-md">
                        Pending
                      </span>
                    );
                  case 'CONFIRMED':
                    return (
                      <span className="text-xs font-semibold px-2 py-0.5 bg-pine-light text-pine border border-pine/30 rounded-md">
                        Confirmed
                      </span>
                    );
                  case 'REJECTED':
                    return (
                      <span className="text-xs font-semibold px-2 py-0.5 bg-crimsonDebt-light text-crimsonDebt border border-crimsonDebt/30 rounded-md">
                        Rejected
                      </span>
                    );
                  case 'CANCELLED':
                    return (
                      <span className="text-xs font-semibold px-2 py-0.5 bg-canvas text-slateInk-secondary border border-hairline rounded-md">
                        Cancelled
                      </span>
                    );
                  default:
                    return null;
                }
              };

              return (
                <li key={s.id} className="py-4 space-y-2">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap text-sm">
                      <span className="font-semibold text-slateInk-primary">{senderName}</span>
                      <ArrowRight className="w-3.5 h-3.5 text-slateInk-secondary shrink-0" aria-hidden="true" />
                      <span className="font-semibold text-slateInk-primary">{recipientName}</span>
                      <span className="font-bold text-slateInk-primary tabular-nums ml-1">
                        {formatKurusToTl(s.amount_kurus)}
                      </span>
                      {getStatusBadge()}
                    </div>

                    {/* Actions */}
                    {s.status === 'PENDING' && (
                      <div className="flex items-center gap-2">
                        {isRecipient && (
                          <>
                            <button
                              type="button"
                              onClick={() => handleAction('confirm', s.id)}
                              disabled={isLoading}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-white bg-pine hover:bg-pine-hover rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine shadow-sm"
                            >
                              <CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />
                              <span>Confirm</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleAction('reject', s.id)}
                              disabled={isLoading}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-crimsonDebt hover:bg-crimsonDebt-light border border-crimsonDebt/30 rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-crimsonDebt"
                            >
                              <XCircle className="w-3.5 h-3.5" aria-hidden="true" />
                              <span>Reject</span>
                            </button>
                          </>
                        )}

                        {isSender && (
                          <button
                            type="button"
                            onClick={() => handleAction('cancel', s.id)}
                            disabled={isLoading}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                          >
                            <Ban className="w-3.5 h-3.5" aria-hidden="true" />
                            <span>Cancel Payment</span>
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center justify-between text-xs text-slateInk-secondary flex-wrap gap-2">
                    {s.note && <span>Note: &quot;{s.note}&quot;</span>}
                    <time dateTime={s.created_at}>{formattedDate}</time>
                  </div>

                  {s.has_existing_pending_warning && (
                    <div className="text-xs text-amberPending font-medium">
                      Notice: Multiple pending transactions exist between these members.
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
};
