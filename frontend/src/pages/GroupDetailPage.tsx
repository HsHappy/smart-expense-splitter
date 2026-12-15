import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  ArrowLeft,
  Share2,
  LogOut,
  Loader2,
  AlertCircle,
  Copy,
  Check,
  X,
  FileText,
  PlusCircle,
  CreditCard,
} from 'lucide-react';
import { api, ApiError } from '../api/client';
import {
  ExpenseDraft,
  ExpenseResponse,
  GroupBalancesResponse,
  GroupInviteResponse,
  GroupResponse,
  SettlementResponse,
  TransferSuggestionResponse,
  UserResponse,
} from '../types/api';
import { mapDraftToExpenseCreateRequest } from '../utils/draft';
import { NaturalExpenseBox } from '../components/NaturalExpenseBox';
import { ExpenseDraftModal } from '../components/ExpenseDraftModal';
import { BalancesPanel } from '../components/BalancesPanel';
import { LedgerHistory } from '../components/LedgerHistory';
import { ExpenseForm } from '../components/ExpenseForm';
import { SettlementsPanel } from '../components/SettlementsPanel';

interface GroupDetailPageProps {
  groupId: number;
  currentUser: UserResponse;
  onBack: () => void;
}

export const GroupDetailPage: React.FC<GroupDetailPageProps> = ({
  groupId,
  currentUser,
  onBack,
}) => {
  const [group, setGroup] = useState<GroupResponse | null>(null);
  const [balances, setBalances] = useState<GroupBalancesResponse | null>(null);
  const [expenses, setExpenses] = useState<ExpenseResponse[]>([]);
  const [settlements, setSettlements] = useState<SettlementResponse[]>([]);

  const [activeTab, setActiveTab] = useState<'ledger' | 'add-expense' | 'settlements'>('ledger');
  const [isLoading, setIsLoading] = useState(true);
  const [pageError, setPageError] = useState<string | null>(null);

  // Invite modal state
  const [invite, setInvite] = useState<GroupInviteResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const inviteDialogRef = useRef<HTMLDialogElement>(null);

  // Natural language draft modal state
  const [activeDraft, setActiveDraft] = useState<ExpenseDraft | null>(null);

  // Pre-filled settlement state from "Mark Paid"
  const [prefillRecipientId, setPrefillRecipientId] = useState<number | undefined>(undefined);
  const [prefillAmountKurus, setPrefillAmountKurus] = useState<number | undefined>(undefined);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setPageError(null);
    try {
      const [g, b, exp, sett] = await Promise.all([
        api.groups.get(groupId),
        api.expenses.getBalances(groupId),
        api.expenses.list(groupId),
        api.settlements.list(groupId),
      ]);
      setGroup(g);
      setBalances(b);
      setExpenses(exp);
      setSettlements(sett);
    } catch (err) {
      if (err instanceof ApiError) {
        setPageError(err.detail);
      } else {
        setPageError('Failed to load group details.');
      }
    } finally {
      setIsLoading(false);
    }
  }, [groupId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Map member user_id to display names
  const memberMap: Record<number, { display_name: string }> = {};
  if (group) {
    for (const m of group.members) {
      // In schemas, user display name is either stored or we display User #id
      memberMap[m.user_id] = { display_name: `User #${m.user_id}` };
    }
    // Set current user name
    memberMap[currentUser.id] = { display_name: currentUser.display_name };
  }

  const handleGenerateInvite = async () => {
    try {
      const inv = await api.groups.createInvite(groupId);
      setInvite(inv);
      setCopied(false);
      if (inviteDialogRef.current && !inviteDialogRef.current.open) {
        inviteDialogRef.current.showModal();
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setPageError(err.detail);
      } else {
        setPageError('Failed to generate invite code.');
      }
    }
  };

  const closeInviteModal = () => {
    if (inviteDialogRef.current?.open) {
      inviteDialogRef.current.close();
    }
    setInvite(null);
  };

  const handleCopyCode = async () => {
    if (!invite) return;
    try {
      await navigator.clipboard.writeText(invite.code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback
    }
  };

  const handleLeaveGroup = async () => {
    if (!window.confirm('Are you sure you want to leave this group? You must have a zero net balance.')) {
      return;
    }
    setPageError(null);
    try {
      await api.groups.leave(groupId);
      onBack();
    } catch (err) {
      if (err instanceof ApiError) {
        setPageError(err.detail);
      } else {
        setPageError('Failed to leave group.');
      }
    }
  };

  const handleSaveDraft = async (updatedDraft: ExpenseDraft) => {
    setPageError(null);
    try {
      const payload = mapDraftToExpenseCreateRequest(updatedDraft, currentUser.id);
      await api.expenses.create(groupId, payload);
      setActiveDraft(null);
      await loadData();
    } catch (err) {
      if (err instanceof ApiError) {
        setPageError(err.detail);
      } else if (err instanceof Error) {
        setPageError(err.message);
      } else {
        setPageError('Failed to save parsed draft.');
      }
    }
  };

  const handleMarkPaid = (transfer: TransferSuggestionResponse) => {
    setPrefillRecipientId(transfer.to_user_id);
    setPrefillAmountKurus(transfer.amount_kurus);
    setActiveTab('settlements');
  };

  if (isLoading && !group) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-pine" aria-hidden="true" />
      </div>
    );
  }

  if (!group) {
    return (
      <div className="min-h-screen bg-canvas p-8 text-center space-y-4">
        <p className="text-crimsonDebt">{pageError || 'Group not found'}</p>
        <button
          type="button"
          onClick={onBack}
          className="px-4 py-2 bg-pine text-white rounded-lg text-sm font-semibold"
        >
          Back to Groups
        </button>
      </div>
    );
  }

  const activeMembers = group.members.filter((m) => !m.left_at);

  return (
    <div className="min-h-screen bg-canvas text-slateInk-primary pb-20">
      {/* Top Header */}
      <header className="border-b border-hairline bg-surface sticky top-0 z-10 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              aria-label="Back to all groups"
              className="p-1.5 rounded-lg text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <h1 className="text-lg sm:text-xl font-bold text-slateInk-primary truncate max-w-xs sm:max-w-md">
              {group.name}
            </h1>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleGenerateInvite}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-pine bg-pine-light hover:bg-pine hover:text-white border border-pine/30 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              <Share2 className="w-3.5 h-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Invite Members</span>
            </button>
            <button
              type="button"
              onClick={handleLeaveGroup}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-crimsonDebt hover:bg-crimsonDebt-light border border-crimsonDebt/30 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-crimsonDebt"
            >
              <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Leave Group</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 pt-6 space-y-6">
        {pageError && (
          <div
            role="alert"
            className="flex items-center gap-2.5 p-3.5 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-xl text-crimsonDebt text-xs font-medium"
          >
            <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>{pageError}</span>
          </div>
        )}

        {/* Member tags */}
        <section aria-label="Group Members" className="flex items-center gap-2 flex-wrap">
          <span className="text-xs font-semibold text-slateInk-secondary">Members:</span>
          {activeMembers.map((m) => (
            <span
              key={m.user_id}
              className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium bg-surface border border-hairline text-slateInk-primary"
            >
              {memberMap[m.user_id]?.display_name || `User #${m.user_id}`}
              {m.role === 'OWNER' && (
                <span className="text-[10px] uppercase font-bold text-pine ml-0.5">Admin</span>
              )}
            </span>
          ))}
        </section>

        {/* Two-Column Responsive Workspace */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column (Balances & NLP Input) */}
          <div className="lg:col-span-5 space-y-6">
            <NaturalExpenseBox groupId={groupId} onParsed={(draft) => setActiveDraft(draft)} />

            {balances && (
              <BalancesPanel
                balances={balances}
                memberMap={memberMap}
                currentUserId={currentUser.id}
                onMarkPaid={handleMarkPaid}
              />
            )}
          </div>

          {/* Right Column (Tabs: Ledger, Form, Settlements) */}
          <div className="lg:col-span-7 space-y-4">
            {/* Tab Navigation */}
            <nav aria-label="Workspace Tabs" className="flex items-center gap-2 border-b border-hairline pb-2">
              <button
                type="button"
                onClick={() => setActiveTab('ledger')}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine ${
                  activeTab === 'ledger'
                    ? 'bg-pine text-white shadow-sm'
                    : 'text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/50'
                }`}
              >
                <FileText className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Ledger History ({expenses.length})</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveTab('add-expense')}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine ${
                  activeTab === 'add-expense'
                    ? 'bg-pine text-white shadow-sm'
                    : 'text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/50'
                }`}
              >
                <PlusCircle className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Add Expense Manually</span>
              </button>

              <button
                type="button"
                onClick={() => setActiveTab('settlements')}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine ${
                  activeTab === 'settlements'
                    ? 'bg-pine text-white shadow-sm'
                    : 'text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/50'
                }`}
              >
                <CreditCard className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Settlements ({settlements.length})</span>
              </button>
            </nav>

            {/* Tab Views */}
            {activeTab === 'ledger' && (
              <LedgerHistory
                groupId={groupId}
                expenses={expenses}
                memberMap={memberMap}
                currentUserId={currentUser.id}
                groupCreatorId={group.created_by_user_id}
                members={activeMembers}
                onRefresh={loadData}
              />
            )}

            {activeTab === 'add-expense' && (
              <ExpenseForm
                groupId={groupId}
                members={activeMembers}
                memberMap={memberMap}
                currentUserId={currentUser.id}
                onSuccess={() => {
                  setActiveTab('ledger');
                  loadData();
                }}
              />
            )}

            {activeTab === 'settlements' && (
              <SettlementsPanel
                groupId={groupId}
                settlements={settlements}
                members={activeMembers}
                memberMap={memberMap}
                currentUserId={currentUser.id}
                initialToUserId={prefillRecipientId}
                initialAmountKurus={prefillAmountKurus}
                onRefresh={loadData}
              />
            )}
          </div>
        </div>
      </main>

      {/* Natural Language Draft Review Modal */}
      <ExpenseDraftModal
        isOpen={Boolean(activeDraft)}
        draft={activeDraft}
        members={activeMembers}
        memberMap={memberMap}
        onConfirm={handleSaveDraft}
        onClose={() => setActiveDraft(null)}
      />

      {/* Invite Code Modal (Native <dialog>) */}
      <dialog
        ref={inviteDialogRef}
        aria-labelledby="invite-modal-heading"
        className="backdrop:bg-slateInk-primary/40 backdrop:backdrop-blur-sm bg-surface border border-hairline rounded-xl shadow-2xl p-0 w-full max-w-sm m-auto overflow-hidden text-slateInk-primary"
        onCancel={(e) => {
          e.preventDefault();
          closeInviteModal();
        }}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-hairline bg-canvas">
          <h2 id="invite-modal-heading" className="text-base font-semibold text-slateInk-primary">
            Group Invite Code
          </h2>
          <button
            type="button"
            onClick={closeInviteModal}
            aria-label="Close invite dialog"
            className="p-1 rounded-md text-slateInk-secondary hover:text-slateInk-primary hover:bg-hairline/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-4 text-center">
          <p className="text-xs text-slateInk-secondary">
            Share this invite code with friends or team members to let them join this group:
          </p>

          <div className="p-3 bg-canvas border border-hairline rounded-lg font-mono text-xl font-bold tracking-widest text-pine select-all">
            {invite?.code}
          </div>

          <button
            type="button"
            onClick={handleCopyCode}
            className="w-full inline-flex items-center justify-center gap-2 py-2 px-4 rounded-lg bg-pine hover:bg-pine-hover text-white text-xs font-semibold shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
          >
            {copied ? (
              <>
                <Check className="w-4 h-4" aria-hidden="true" />
                <span>Copied to Clipboard!</span>
              </>
            ) : (
              <>
                <Copy className="w-4 h-4" aria-hidden="true" />
                <span>Copy Invite Code</span>
              </>
            )}
          </button>
        </div>
      </dialog>
    </div>
  );
};
