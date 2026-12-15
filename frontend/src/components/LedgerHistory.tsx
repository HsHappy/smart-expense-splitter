import React, { useState, useRef } from 'react';
import {
  RotateCcw,
  Edit2,
  FileText,
  AlertCircle,
  X,
  Loader2,
  Check,
} from 'lucide-react';
import { api, ApiError } from '../api/client';
import {
  ExpenseResponse,
  GroupMemberResponse,
  SplitType,
} from '../types/api';
import { formatKurusToTl, parseTlToKurus } from '../utils/money';

interface LedgerHistoryProps {
  groupId: number;
  expenses: ExpenseResponse[];
  memberMap: Record<number, { display_name: string }>;
  currentUserId: number;
  groupCreatorId: number;
  members: GroupMemberResponse[];
  onRefresh: () => void;
}

export const LedgerHistory: React.FC<LedgerHistoryProps> = ({
  groupId,
  expenses,
  memberMap,
  currentUserId,
  groupCreatorId,
  members,
  onRefresh,
}) => {
  const [editingExpense, setEditingExpense] = useState<ExpenseResponse | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editAmountStr, setEditAmountStr] = useState('');
  const [editPaidBy, setEditPaidBy] = useState<number>(currentUserId);
  const [editSplitType, setEditSplitType] = useState<SplitType>('EQUAL');
  const [editParticipants, setEditParticipants] = useState<Set<number>>(new Set());
  const [editCustomValues, setEditCustomValues] = useState<Record<number, string>>({});

  const [isLoading, setIsLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const editDialogRef = useRef<HTMLDialogElement>(null);

  const canManage = (exp: ExpenseResponse) => {
    return (
      currentUserId === exp.created_by_user_id ||
      currentUserId === exp.paid_by_user_id ||
      currentUserId === groupCreatorId
    );
  };

  const handleReverse = async (exp: ExpenseResponse) => {
    if (
      !window.confirm(
        `Are you sure you want to reverse "${exp.title}"? This appends an immutable offsetting reversal entry.`
      )
    ) {
      return;
    }

    setIsLoading(true);
    setActionError(null);
    try {
      await api.expenses.reverse(groupId, exp.id);
      onRefresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setActionError(err.detail);
      } else {
        setActionError('Failed to reverse expense.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const openEditModal = (exp: ExpenseResponse) => {
    setEditingExpense(exp);
    setEditTitle(exp.title);
    const abs = Math.abs(exp.total_amount_kurus);
    const tl = Math.floor(abs / 100);
    const cents = (abs % 100).toString().padStart(2, '0');
    setEditAmountStr(`${tl},${cents}`);
    setEditPaidBy(exp.paid_by_user_id);
    const splitType = (exp.split_type as SplitType) || 'EQUAL';
    setEditSplitType(splitType);
    setEditParticipants(new Set(exp.splits.map((s) => s.user_id)));

    const initialValues: Record<number, string> = {};
    for (const s of exp.splits) {
      if (splitType === 'EXACT') {
        const sAbs = Math.abs(s.share_amount_kurus);
        const sTl = Math.floor(sAbs / 100);
        const sCents = (sAbs % 100).toString().padStart(2, '0');
        initialValues[s.user_id] = `${sTl},${sCents}`;
      } else if (splitType === 'PERCENTAGE' && exp.total_amount_kurus > 0) {
        const pct = (s.share_amount_kurus / exp.total_amount_kurus) * 100;
        initialValues[s.user_id] = pct.toFixed(2);
      }
    }
    setEditCustomValues(initialValues);
    setActionError(null);
    setModalError(null);

    if (editDialogRef.current && !editDialogRef.current.open) {
      editDialogRef.current.showModal();
    }
  };

  const closeEditModal = () => {
    if (editDialogRef.current?.open) {
      editDialogRef.current.close();
    }
    setEditingExpense(null);
    setModalError(null);
  };

  const handleEditCustomValueChange = (userId: number, val: string) => {
    setEditCustomValues((prev) => ({ ...prev, [userId]: val }));
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingExpense) return;
    setModalError(null);

    const totalKurus = parseTlToKurus(editAmountStr);
    if (!totalKurus || totalKurus <= 0) {
      setModalError('Please enter a valid positive amount.');
      return;
    }

    if (!editTitle.trim()) {
      setModalError('Title cannot be empty.');
      return;
    }

    let participants: { user_id: number; value?: number | null }[] = [];

    if (editSplitType === 'EQUAL') {
      if (editParticipants.size === 0) {
        setModalError('At least one participant must be selected for equal split.');
        return;
      }
      participants = Array.from(editParticipants).map((uid) => ({
        user_id: uid,
        value: null,
      }));
    } else if (editSplitType === 'EXACT') {
      let sumKurus = 0;
      for (const m of members) {
        const valStr = editCustomValues[m.user_id] || '0';
        const k = parseTlToKurus(valStr) || 0;
        if (k > 0) {
          participants.push({ user_id: m.user_id, value: k });
          sumKurus += k;
        }
      }
      if (participants.length === 0) {
        setModalError('At least one participant must have an exact amount allocated.');
        return;
      }
      if (sumKurus !== totalKurus) {
        setModalError(
          `Sum of participant shares (${(sumKurus / 100).toFixed(2)} TL) must match total amount (${(totalKurus / 100).toFixed(2)} TL).`
        );
        return;
      }
    } else if (editSplitType === 'PERCENTAGE') {
      let sumBps = 0;
      for (const m of members) {
        const pctStr = (editCustomValues[m.user_id] || '').trim();
        if (pctStr) {
          const pctNum = parseFloat(pctStr);
          if (isNaN(pctNum) || pctNum <= 0) continue;
          const bps = Math.round(pctNum * 100);
          participants.push({ user_id: m.user_id, value: bps });
          sumBps += bps;
        }
      }
      if (participants.length === 0) {
        setModalError('At least one participant must have a percentage allocated.');
        return;
      }
      if (sumBps !== 10000) {
        setModalError(
          `Sum of percentages must equal 100% (currently ${(sumBps / 100).toFixed(2)}%).`
        );
        return;
      }
    }

    setIsLoading(true);

    try {
      await api.expenses.update(groupId, editingExpense.id, {
        title: editTitle.trim(),
        total_amount_kurus: totalKurus,
        paid_by_user_id: editPaidBy,
        split_type: editSplitType,
        participants,
      });

      closeEditModal();
      onRefresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setModalError(err.detail);
      } else {
        setModalError('Failed to update expense.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slateInk-primary flex items-center gap-2">
            <FileText className="w-4 h-4 text-pine" aria-hidden="true" />
            Immutable Ledger History
          </h2>
          <p className="text-xs text-slateInk-secondary mt-0.5">
            Complete audit trail of all expenses and reversal corrections
          </p>
        </div>
        <span className="text-xs font-semibold px-2.5 py-1 bg-hairline/60 rounded-lg text-slateInk-secondary">
          {expenses.length} {expenses.length === 1 ? 'Entry' : 'Entries'}
        </span>
      </div>

      {actionError && (
        <div
          role="alert"
          className="flex items-center gap-2 p-3 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg text-crimsonDebt text-xs font-medium"
        >
          <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{actionError}</span>
        </div>
      )}

      {expenses.length === 0 ? (
        <div className="text-center py-10 bg-surface border border-hairline rounded-xl text-slateInk-secondary text-sm">
          No ledger transactions yet. Use natural input or the form above to add an expense.
        </div>
      ) : (
        <div className="space-y-3">
          {expenses.map((exp) => {
            const payerName =
              memberMap[exp.paid_by_user_id]?.display_name || `User #${exp.paid_by_user_id}`;
            const creatorName =
              memberMap[exp.created_by_user_id]?.display_name || `User #${exp.created_by_user_id}`;
            const isReversal = exp.entry_type === 'REVERSAL';
            const isManaged = canManage(exp);
            const formattedDate = new Date(exp.created_at).toLocaleString();

            return (
              <article
                key={exp.id}
                className={`p-4 rounded-xl border transition-all ${
                  isReversal
                    ? 'bg-crimsonDebt-light/30 border-crimsonDebt/30'
                    : exp.is_reversed
                      ? 'bg-canvas/50 border-hairline opacity-75'
                      : 'bg-surface border-hairline shadow-sm'
                }`}
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-bold font-mono px-1.5 py-0.5 bg-hairline/60 rounded text-slateInk-secondary">
                        #{exp.id}
                      </span>
                      <h3
                        className={`text-sm font-semibold ${
                          exp.is_reversed ? 'line-through text-slateInk-secondary' : 'text-slateInk-primary'
                        }`}
                      >
                        {exp.title}
                      </h3>

                      {isReversal && (
                        <span className="text-xs font-bold px-2 py-0.5 bg-crimsonDebt text-white rounded-md uppercase tracking-wider">
                          Reversal of #{exp.reverses_expense_id}
                        </span>
                      )}

                      {exp.is_reversed && (
                        <span className="text-xs font-semibold px-2 py-0.5 bg-slateInk-secondary/20 text-slateInk-secondary rounded-md">
                          Reversed
                        </span>
                      )}

                      <span className="text-xs text-slateInk-secondary bg-hairline/40 px-2 py-0.5 rounded">
                        {exp.split_type}
                      </span>
                    </div>

                    <div className="text-xs text-slateInk-secondary flex items-center gap-2 flex-wrap">
                      <span>
                        Paid by <strong className="text-slateInk-primary">{payerName}</strong>
                      </span>
                      <span>•</span>
                      <span>Recorded by {creatorName}</span>
                      <span>•</span>
                      <time dateTime={exp.created_at}>{formattedDate}</time>
                    </div>
                  </div>

                  <div className="flex items-center sm:flex-col sm:items-end justify-between sm:justify-center gap-2">
                    <div
                      className={`text-base font-bold tabular-nums ${
                        isReversal ? 'text-crimsonDebt' : 'text-slateInk-primary'
                      }`}
                    >
                      {isReversal ? '-' : ''}
                      {formatKurusToTl(exp.total_amount_kurus)}
                    </div>

                    {!isReversal && !exp.is_reversed && isManaged && (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => openEditModal(exp)}
                          disabled={isLoading}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                          title="Edit Expense"
                        >
                          <Edit2 className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Edit</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleReverse(exp)}
                          disabled={isLoading}
                          className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-crimsonDebt hover:bg-crimsonDebt-light rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-crimsonDebt"
                          title="Append Reversal Entry"
                        >
                          <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Reverse</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {/* Splits breakdown */}
                {exp.splits.length > 0 && (
                  <div className="mt-3 pt-2.5 border-t border-hairline/60">
                    <div className="text-xs font-medium text-slateInk-secondary mb-1.5">
                      Split Distribution:
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {exp.splits.map((s) => {
                        const name = memberMap[s.user_id]?.display_name || `User #${s.user_id}`;
                        return (
                          <span
                            key={s.id}
                            className="inline-flex items-center gap-1.5 px-2 py-1 bg-canvas border border-hairline rounded text-xs text-slateInk-primary"
                          >
                            <span>{name}:</span>
                            <span className="font-semibold tabular-nums text-slateInk-primary">
                              {formatKurusToTl(s.share_amount_kurus)}
                            </span>
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      {/* Edit Expense Modal (Native <dialog>) */}
      <dialog
        ref={editDialogRef}
        aria-labelledby="edit-expense-heading"
        className="backdrop:bg-slateInk-primary/40 backdrop:backdrop-blur-sm bg-surface border border-hairline rounded-xl shadow-2xl p-0 w-full max-w-lg m-auto overflow-hidden text-slateInk-primary"
        onCancel={(e) => {
          e.preventDefault();
          closeEditModal();
        }}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-hairline bg-canvas">
          <h2 id="edit-expense-heading" className="text-base font-semibold text-slateInk-primary">
            Edit Expense (Reverses &amp; Replaces)
          </h2>
          <button
            type="button"
            onClick={closeEditModal}
            aria-label="Close edit dialog"
            className="p-1 rounded-md text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleEditSubmit} className="p-6 space-y-4">
          {modalError && (
            <div
              role="alert"
              className="flex items-center gap-2 p-3 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg text-crimsonDebt text-xs font-medium"
            >
              <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{modalError}</span>
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="edit-title" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              Title
            </label>
            <input
              id="edit-title"
              type="text"
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
              required
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="edit-amount" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
                Total Amount (TL)
              </label>
              <div className="relative">
                <input
                  id="edit-amount"
                  type="text"
                  inputMode="decimal"
                  value={editAmountStr}
                  onChange={(e) => setEditAmountStr(e.target.value)}
                  className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm tabular-nums text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                  required
                />
                <span className="absolute right-3 top-2 text-xs text-slateInk-secondary pointer-events-none">
                  TL
                </span>
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="edit-paid-by" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
                Paid By
              </label>
              <select
                id="edit-paid-by"
                value={editPaidBy}
                onChange={(e) => setEditPaidBy(Number(e.target.value))}
                className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
              >
                {members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {memberMap[m.user_id]?.display_name || `User #${m.user_id}`}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="edit-split-type" className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              Split Strategy
            </label>
            <select
              id="edit-split-type"
              value={editSplitType}
              onChange={(e) => setEditSplitType(e.target.value as SplitType)}
              className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              <option value="EQUAL">Equal Split</option>
              <option value="EXACT">Exact Amounts (TL)</option>
              <option value="PERCENTAGE">Percentage (%)</option>
            </select>
          </div>

          <div className="space-y-2 pt-2 border-t border-hairline">
            <span className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary">
              {editSplitType === 'EQUAL'
                ? 'Select Participants for Equal Split'
                : editSplitType === 'EXACT'
                  ? 'Specify Exact Amount for Each Participant (TL)'
                  : 'Specify Percentage for Each Participant (%)'}
            </span>

            <div className="max-h-48 overflow-y-auto divide-y divide-hairline border border-hairline rounded-lg bg-canvas/30">
              {members.map((m) => {
                const name = memberMap[m.user_id]?.display_name || `User #${m.user_id}`;

                if (editSplitType === 'EQUAL') {
                  const checked = editParticipants.has(m.user_id);
                  return (
                    <label
                      key={m.user_id}
                      htmlFor={`edit-participant-${m.user_id}`}
                      className="flex items-center justify-between px-3.5 py-2 text-sm hover:bg-canvas cursor-pointer"
                    >
                      <span className="text-slateInk-primary font-medium">{name}</span>
                      <input
                        id={`edit-participant-${m.user_id}`}
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          setEditParticipants((prev) => {
                            const next = new Set(prev);
                            if (next.has(m.user_id)) {
                              if (next.size > 1) next.delete(m.user_id);
                            } else {
                              next.add(m.user_id);
                            }
                            return next;
                          });
                        }}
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
                      htmlFor={`edit-participant-val-${m.user_id}`}
                      className="text-slateInk-primary font-medium"
                    >
                      {name}
                    </label>
                    <div className="relative w-32">
                      <input
                        id={`edit-participant-val-${m.user_id}`}
                        type="text"
                        inputMode="decimal"
                        placeholder={editSplitType === 'EXACT' ? '0,00' : '0%'}
                        value={editCustomValues[m.user_id] || ''}
                        onChange={(e) => handleEditCustomValueChange(m.user_id, e.target.value)}
                        className="w-full px-2.5 py-1.5 text-right bg-surface border border-hairline rounded-md text-xs tabular-nums text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                      />
                      <span className="absolute right-2 top-1.5 text-xs text-slateInk-secondary pointer-events-none">
                        {editSplitType === 'EXACT' ? 'TL' : '%'}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-hairline">
            <button
              type="button"
              onClick={closeEditModal}
              className="px-4 py-2 text-sm font-medium text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/50 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-pine hover:bg-pine-hover disabled:opacity-50 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine shadow-sm"
            >
              {isLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  <span>Saving...</span>
                </>
              ) : (
                <>
                  <Check className="w-4 h-4" aria-hidden="true" />
                  <span>Update Expense</span>
                </>
              )}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
};
