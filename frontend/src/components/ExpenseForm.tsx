import React, { useState } from 'react';
import { PlusCircle, Loader2, AlertCircle } from 'lucide-react';
import { api, ApiError } from '../api/client';
import { GroupMemberResponse, SplitType } from '../types/api';
import { parseTlToKurus } from '../utils/money';

interface ExpenseFormProps {
  groupId: number;
  members: GroupMemberResponse[];
  memberMap: Record<number, { display_name: string }>;
  currentUserId: number;
  onSuccess: () => void;
}

export const ExpenseForm: React.FC<ExpenseFormProps> = ({
  groupId,
  members,
  memberMap,
  currentUserId,
  onSuccess,
}) => {
  const [title, setTitle] = useState('');
  const [amountStr, setAmountStr] = useState('');
  const [paidByUserId, setPaidByUserId] = useState<number>(currentUserId);
  const [splitType, setSplitType] = useState<SplitType>('EQUAL');

  // Selected participants for EQUAL
  const [selectedUserIds, setSelectedUserIds] = useState<Set<number>>(
    new Set(members.map((m) => m.user_id))
  );

  // Per-user values for EXACT (TL string) or PERCENTAGE (% string)
  const [customValues, setCustomValues] = useState<Record<number, string>>({});

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleUser = (userId: number) => {
    setSelectedUserIds((prev) => {
      const next = new Set(prev);
      if (next.has(userId)) {
        if (next.size > 1) next.delete(userId);
      } else {
        next.add(userId);
      }
      return next;
    });
  };

  const handleCustomValueChange = (userId: number, val: string) => {
    setCustomValues((prev) => ({ ...prev, [userId]: val }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const totalKurus = parseTlToKurus(amountStr);
    if (!totalKurus || totalKurus <= 0) {
      setError('Please enter a valid positive amount.');
      return;
    }

    if (!title.trim()) {
      setError('Title cannot be empty.');
      return;
    }

    let participants: { user_id: number; value?: number | null }[] = [];

    if (splitType === 'EQUAL') {
      if (selectedUserIds.size === 0) {
        setError('At least one participant must be selected.');
        return;
      }
      participants = Array.from(selectedUserIds).map((userId) => ({
        user_id: userId,
        value: null,
      }));
    } else if (splitType === 'EXACT') {
      let sumKurus = 0;
      for (const m of members) {
        const valStr = customValues[m.user_id] || '0';
        const k = parseTlToKurus(valStr) || 0;
        if (k > 0) {
          participants.push({ user_id: m.user_id, value: k });
          sumKurus += k;
        }
      }
      if (participants.length === 0) {
        setError('At least one participant must have an exact amount.');
        return;
      }
      if (sumKurus !== totalKurus) {
        setError(
          `Sum of shares (${(sumKurus / 100).toFixed(2)} TL) must exactly equal total amount (${(totalKurus / 100).toFixed(2)} TL).`
        );
        return;
      }
    } else if (splitType === 'PERCENTAGE') {
      let sumBps = 0;
      for (const m of members) {
        const pctStr = (customValues[m.user_id] || '').trim();
        if (pctStr) {
          // Parse percentage, e.g. "50" or "50.5" -> basis points
          const pctNum = parseFloat(pctStr);
          if (isNaN(pctNum) || pctNum <= 0) continue;
          const bps = Math.round(pctNum * 100);
          participants.push({ user_id: m.user_id, value: bps });
          sumBps += bps;
        }
      }
      if (participants.length === 0) {
        setError('At least one participant must have a percentage allocated.');
        return;
      }
      if (sumBps !== 10000) {
        setError(`Sum of percentages must equal 100% (currently ${(sumBps / 100).toFixed(2)}%).`);
        return;
      }
    }

    setIsLoading(true);
    try {
      await api.expenses.create(groupId, {
        title: title.trim(),
        total_amount_kurus: totalKurus,
        paid_by_user_id: paidByUserId,
        split_type: splitType,
        participants,
      });

      // Reset form
      setTitle('');
      setAmountStr('');
      setCustomValues({});
      onSuccess();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Failed to record expense.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="bg-surface border border-hairline rounded-xl p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slateInk-primary">Record New Expense</h2>
          <p className="text-xs text-slateInk-secondary mt-0.5">
            Add an item manually with precise split allocation
          </p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 p-3 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg text-crimsonDebt text-xs font-medium"
        >
          <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label htmlFor="expense-title" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              Expense Description
            </label>
            <input
              id="expense-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Grocery run, Team dinner"
              className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="expense-amount" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              Total Amount (TL)
            </label>
            <div className="relative">
              <input
                id="expense-amount"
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

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label htmlFor="expense-paid-by" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              Paid By
            </label>
            <select
              id="expense-paid-by"
              value={paidByUserId}
              onChange={(e) => setPaidByUserId(Number(e.target.value))}
              className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              {members.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {memberMap[m.user_id]?.display_name || `User #${m.user_id}`}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="expense-split-type" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              Split Strategy
            </label>
            <select
              id="expense-split-type"
              value={splitType}
              onChange={(e) => setSplitType(e.target.value as SplitType)}
              className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              <option value="EQUAL">Equal Split</option>
              <option value="EXACT">Exact Amounts (TL)</option>
              <option value="PERCENTAGE">Percentage (%)</option>
            </select>
          </div>
        </div>

        {/* Dynamic Participants Allocations */}
        <div className="space-y-2 pt-2 border-t border-hairline">
          <span className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
            {splitType === 'EQUAL'
              ? 'Select Participants for Equal Split'
              : splitType === 'EXACT'
                ? 'Specify Exact Amount for Each Participant (TL)'
                : 'Specify Percentage for Each Participant (%)'}
          </span>

          <div className="border border-hairline rounded-lg divide-y divide-hairline bg-canvas/30 max-h-56 overflow-y-auto">
            {members.map((m) => {
              const name = memberMap[m.user_id]?.display_name || `User #${m.user_id}`;

              if (splitType === 'EQUAL') {
                const isChecked = selectedUserIds.has(m.user_id);
                return (
                  <label
                    key={m.user_id}
                    htmlFor={`participant-check-${m.user_id}`}
                    className="flex items-center justify-between px-3.5 py-2.5 text-sm hover:bg-canvas cursor-pointer transition-colors"
                  >
                    <span className="text-slateInk-primary font-medium">{name}</span>
                    <input
                      id={`participant-check-${m.user_id}`}
                      type="checkbox"
                      checked={isChecked}
                      onChange={() => toggleUser(m.user_id)}
                      className="w-4 h-4 text-pine rounded border-hairline focus:ring-pine"
                    />
                  </label>
                );
              }

              return (
                <div
                  key={m.user_id}
                  className="flex items-center justify-between px-3.5 py-2 text-sm gap-4"
                >
                  <label
                    htmlFor={`participant-val-${m.user_id}`}
                    className="text-slateInk-primary font-medium"
                  >
                    {name}
                  </label>
                  <div className="relative w-32">
                    <input
                      id={`participant-val-${m.user_id}`}
                      type="text"
                      inputMode="decimal"
                      placeholder={splitType === 'EXACT' ? '0,00' : '0%'}
                      value={customValues[m.user_id] || ''}
                      onChange={(e) => handleCustomValueChange(m.user_id, e.target.value)}
                      className="w-full px-2.5 py-1.5 text-right bg-surface border border-hairline rounded-md text-xs tabular-nums text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                    />
                    <span className="absolute right-2 top-1.5 text-xs text-slateInk-secondary pointer-events-none">
                      {splitType === 'EXACT' ? 'TL' : '%'}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="flex justify-end pt-2">
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-pine hover:bg-pine-hover disabled:opacity-50 disabled:cursor-not-allowed rounded-lg shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
          >
            {isLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                <span>Saving Expense...</span>
              </>
            ) : (
              <>
                <PlusCircle className="w-4 h-4" aria-hidden="true" />
                <span>Save Expense to Ledger</span>
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};
