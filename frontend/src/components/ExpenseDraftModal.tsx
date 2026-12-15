import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Bot, Cpu, Trash2, UserCheck, X } from 'lucide-react';
import { ExpenseDraft, GroupMemberResponse, SplitParticipantDraft } from '../types/api';
import { formatKurusToTl, parseTlToKurus } from '../utils/money';

interface ExpenseDraftModalProps {
  isOpen: boolean;
  draft: ExpenseDraft | null;
  members?: GroupMemberResponse[];
  memberMap?: Record<number, { display_name: string }>;
  onConfirm: (updatedDraft: ExpenseDraft) => void;
  onClose: () => void;
}

const EMPTY_MEMBERS: GroupMemberResponse[] = [];
const EMPTY_MEMBER_MAP: Record<number, { display_name: string }> = {};

export const ExpenseDraftModal: React.FC<ExpenseDraftModalProps> = ({
  isOpen,
  draft,
  members = EMPTY_MEMBERS,
  memberMap = EMPTY_MEMBER_MAP,
  onConfirm,
  onClose,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);

  const [title, setTitle] = useState('');
  const [amountStr, setAmountStr] = useState('');
  const [paidByUserId, setPaidByUserId] = useState<number | null>(null);
  const [participants, setParticipants] = useState<SplitParticipantDraft[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen && draft) {
      setTitle(draft.title);
      setPaidByUserId(draft.paid_by_user_id || (members.length > 0 ? members[0].user_id : null));
      setParticipants(draft.participants ? [...draft.participants] : []);

      // Format kuruş to TL string without the ' TL' suffix for the input field:
      const abs = Math.abs(draft.total_amount_kurus);
      const tl = Math.floor(abs / 100);
      const cents = (abs % 100).toString().padStart(2, '0');
      setAmountStr(`${tl},${cents}`);
      setError(null);

      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [isOpen, draft]);

  if (!isOpen || !draft) {
    return null;
  }

  const handleParticipantUserChange = (index: number, newUserId: number | null) => {
    setParticipants((prev) => {
      const copy = [...prev];
      const memberName = newUserId && memberMap[newUserId] ? memberMap[newUserId].display_name : copy[index].display_name;
      copy[index] = {
        ...copy[index],
        user_id: newUserId,
        display_name: memberName,
      };
      return copy;
    });
  };

  const handleRemoveParticipant = (index: number) => {
    setParticipants((prev) => prev.filter((_, i) => i !== index));
  };

  const handleConfirm = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!title.trim()) {
      setError('Title cannot be empty');
      return;
    }

    const kurus = parseTlToKurus(amountStr);
    if (kurus === null || kurus <= 0) {
      setError('Please enter a valid positive amount');
      return;
    }

    if (participants.length === 0) {
      setError('At least one participant is required');
      return;
    }

    const hasUnresolved = participants.some(
      (p) => p.user_id === null || p.user_id === undefined || p.user_id <= 0
    );
    if (hasUnresolved) {
      setError('Please assign all participants to group members before confirming.');
      return;
    }

    const seen = new Set<number>();
    for (const p of participants) {
      if (seen.has(p.user_id!)) {
        setError(`Duplicate participant detected for member #${p.user_id}`);
        return;
      }
      seen.add(p.user_id!);
    }

    onConfirm({
      ...draft,
      title: title.trim(),
      total_amount_kurus: kurus,
      paid_by_user_id: paidByUserId,
      participants,
    });
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="draft-modal-heading"
      className="backdrop:bg-slateInk-primary/40 backdrop:backdrop-blur-sm bg-surface border border-hairline rounded-xl shadow-2xl p-0 w-full max-w-lg m-auto overflow-hidden text-slateInk-primary"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="flex items-center justify-between px-6 py-4 border-b border-hairline bg-canvas">
        <div className="flex items-center gap-2">
          {draft.parser_source === 'llm' ? (
            <Bot className="w-5 h-5 text-pine" aria-hidden="true" />
          ) : (
            <Cpu className="w-5 h-5 text-slateInk-secondary" aria-hidden="true" />
          )}
          <h2 id="draft-modal-heading" className="text-lg font-semibold text-slateInk-primary">
            Review Parsed Expense Draft
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close dialog"
          className="p-1 rounded-md text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <form onSubmit={handleConfirm} className="p-6 space-y-5">
        <div className="flex items-center justify-between text-xs font-medium text-slateInk-secondary bg-hairline/40 px-3 py-1.5 rounded-lg">
          <span>Parser Source:</span>
          <span className="font-semibold text-slateInk-primary uppercase tracking-wide">
            {draft.parser_source === 'llm' ? 'Gemini AI' : 'Rule-Based Fallback'}
          </span>
        </div>

        {draft.warnings && draft.warnings.length > 0 && (
          <div
            className="p-3 bg-amberPending-light border border-amberPending/30 rounded-lg text-amberPending text-sm space-y-1"
            role="alert"
          >
            <div className="flex items-center gap-2 font-medium">
              <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>Parser Warnings:</span>
            </div>
            <ul className="list-disc list-inside space-y-0.5 pl-1 text-xs">
              {draft.warnings.map((warn, index) => (
                <li key={index}>{warn}</li>
              ))}
            </ul>
          </div>
        )}

        {error && (
          <div
            className="p-3 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg text-crimsonDebt text-sm"
            role="alert"
          >
            {error}
          </div>
        )}

        <div className="space-y-1.5">
          <label htmlFor="draft-title" className="block text-sm font-medium text-slateInk-primary">
            Title
          </label>
          <input
            id="draft-title"
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            required
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label htmlFor="draft-amount" className="block text-sm font-medium text-slateInk-primary">
              Total Amount (TL)
            </label>
            <div className="relative">
              <input
                id="draft-amount"
                type="text"
                inputMode="decimal"
                value={amountStr}
                onChange={(e) => setAmountStr(e.target.value)}
                className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                required
              />
              <span className="absolute right-3 top-2 text-sm text-slateInk-secondary pointer-events-none">
                TL
              </span>
            </div>
          </div>

          {members.length > 0 && (
            <div className="space-y-1.5">
              <label htmlFor="draft-paid-by" className="block text-sm font-medium text-slateInk-primary">
                Paid By
              </label>
              <select
                id="draft-paid-by"
                value={paidByUserId ?? ''}
                onChange={(e) => setPaidByUserId(Number(e.target.value))}
                className="w-full px-3 py-2 bg-surface border border-hairline rounded-lg text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
              >
                {members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {memberMap[m.user_id]?.display_name || `User #${m.user_id}`}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="space-y-2">
          <span className="block text-sm font-medium text-slateInk-primary">
            Participant Allocation ({draft.split_type})
          </span>
          <div className="border border-hairline rounded-lg divide-y divide-hairline bg-canvas/50 max-h-56 overflow-y-auto">
            {participants.map((p, i) => {
              const isUnresolved = p.user_id === null || p.user_id === undefined || p.user_id <= 0;

              return (
                <div key={i} className="flex flex-col sm:flex-row sm:items-center justify-between p-3 gap-2 text-sm">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="text-slateInk-primary font-medium">{p.display_name}</span>
                      {isUnresolved && (
                        <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 bg-amberPending-light text-amberPending border border-amberPending/30 rounded">
                          Unresolved
                        </span>
                      )}
                    </div>
                    {isUnresolved && members.length > 0 && (
                      <div className="flex items-center gap-1.5 pt-1">
                        <label htmlFor={`resolve-participant-${i}`} className="text-xs text-slateInk-secondary">
                          Assign to:
                        </label>
                        <select
                          id={`resolve-participant-${i}`}
                          value={p.user_id ?? ''}
                          onChange={(e) =>
                            handleParticipantUserChange(
                              i,
                              e.target.value ? Number(e.target.value) : null
                            )
                          }
                          className="text-xs px-2 py-1 bg-surface border border-hairline rounded focus-visible:ring-1 focus-visible:ring-pine"
                        >
                          <option value="">-- Select Member --</option>
                          {members.map((m) => (
                            <option key={m.user_id} value={m.user_id}>
                              {memberMap[m.user_id]?.display_name || `User #${m.user_id}`}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                  </div>

                  <div className="flex items-center justify-between sm:justify-end gap-3">
                    <span className="text-slateInk-secondary tabular-nums">
                      {p.share_amount_kurus != null
                        ? formatKurusToTl(p.share_amount_kurus)
                        : p.percentage_bps != null
                          ? `${(p.percentage_bps / 100).toFixed(2)}%`
                          : 'Equal split'}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleRemoveParticipant(i)}
                      aria-label={`Remove participant ${p.display_name}`}
                      className="p-1 text-slateInk-secondary hover:text-crimsonDebt hover:bg-crimsonDebt-light rounded transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-crimsonDebt"
                    >
                      <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="flex items-center justify-end gap-3 pt-4 border-t border-hairline">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/50 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
          >
            Cancel
          </button>
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-pine hover:bg-pine-hover rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine shadow-sm"
          >
            <UserCheck className="w-4 h-4" aria-hidden="true" />
            <span>Confirm & Save</span>
          </button>
        </div>
      </form>
    </dialog>
  );
};
