import React, { useState, useEffect } from 'react';
import {
  Users,
  Plus,
  KeyRound,
  LogOut,
  ChevronRight,
  Loader2,
  AlertCircle,
  Building2,
} from 'lucide-react';
import { api, ApiError } from '../api/client';
import { GroupResponse, UserResponse } from '../types/api';

interface GroupsPageProps {
  currentUser: UserResponse;
  onSelectGroup: (groupId: number) => void;
  onLogout: () => void;
}

export const GroupsPage: React.FC<GroupsPageProps> = ({
  currentUser,
  onSelectGroup,
  onLogout,
}) => {
  const [groups, setGroups] = useState<GroupResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create group state
  const [newGroupName, setNewGroupName] = useState('');
  const [isCreating, setIsCreating] = useState(false);

  // Join group state
  const [inviteCode, setInviteCode] = useState('');
  const [isJoining, setIsJoining] = useState(false);

  const fetchGroups = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await api.groups.list();
      setGroups(data);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Failed to load groups.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchGroups();
  }, []);

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newGroupName.trim()) return;

    setIsCreating(true);
    setError(null);
    try {
      const created = await api.groups.create(newGroupName.trim());
      setNewGroupName('');
      setGroups((prev) => [...prev, created]);
      onSelectGroup(created.id);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Failed to create group.');
      }
    } finally {
      setIsCreating(false);
    }
  };

  const handleJoinGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteCode.trim()) return;

    setIsJoining(true);
    setError(null);
    try {
      const joined = await api.groups.join(inviteCode.trim());
      setInviteCode('');
      setGroups((prev) => {
        if (prev.some((g) => g.id === joined.id)) return prev;
        return [...prev, joined];
      });
      onSelectGroup(joined.id);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Failed to join group with this invite code.');
      }
    } finally {
      setIsJoining(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas text-slateInk-primary pb-16">
      {/* Top Navigation Bar */}
      <nav aria-label="Main Navigation" className="border-b border-hairline bg-surface sticky top-0 z-10 shadow-sm">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-pine text-white flex items-center justify-center font-bold">
              ES
            </div>
            <span className="font-semibold text-slateInk-primary hidden sm:inline">
              Smart Expense Splitter
            </span>
          </div>

          <div className="flex items-center gap-4">
            <span className="text-xs sm:text-sm text-slateInk-secondary font-medium">
              Signed in as <strong className="text-slateInk-primary">{currentUser.display_name}</strong>
            </span>
            <button
              type="button"
              onClick={onLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slateInk-secondary hover:text-crimsonDebt hover:bg-crimsonDebt-light rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-crimsonDebt"
            >
              <LogOut className="w-4 h-4" aria-hidden="true" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      </nav>

      {/* Main Container */}
      <main className="max-w-6xl mx-auto px-4 sm:px-6 pt-8 space-y-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slateInk-primary">
            Your Expense Groups
          </h1>
          <p className="text-sm text-slateInk-secondary mt-1">
            Collaborate, record shared expenses, and track debt simplifications
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2.5 p-3.5 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-xl text-crimsonDebt text-xs font-medium"
          >
            <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {/* Quick Actions: Create and Join */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Create Group Form */}
          <section className="bg-surface border border-hairline rounded-2xl p-6 shadow-sm space-y-4">
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-pine-light rounded-lg text-pine">
                <Plus className="w-5 h-5" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slateInk-primary">Create New Group</h2>
                <p className="text-xs text-slateInk-secondary mt-0.5">
                  Start a fresh ledger for trips, flatmates, or teams
                </p>
              </div>
            </div>

            <form onSubmit={handleCreateGroup} className="space-y-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="new-group-name"
                  className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
                >
                  Group Name
                </label>
                <input
                  id="new-group-name"
                  type="text"
                  required
                  value={newGroupName}
                  onChange={(e) => setNewGroupName(e.target.value)}
                  placeholder="e.g. Summer Vacation, Flat 4B"
                  className="w-full px-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                />
              </div>

              <button
                type="submit"
                disabled={isCreating || !newGroupName.trim()}
                className="w-full inline-flex items-center justify-center gap-2 py-2 px-4 rounded-lg bg-pine hover:bg-pine-hover disabled:opacity-50 text-white text-sm font-semibold shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
              >
                {isCreating ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                    <span>Creating Group...</span>
                  </>
                ) : (
                  'Create Group'
                )}
              </button>
            </form>
          </section>

          {/* Join Group by Code */}
          <section className="bg-surface border border-hairline rounded-2xl p-6 shadow-sm space-y-4">
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-hairline/60 rounded-lg text-slateInk-primary">
                <KeyRound className="w-5 h-5" aria-hidden="true" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-slateInk-primary">Join With Invite Code</h2>
                <p className="text-xs text-slateInk-secondary mt-0.5">
                  Enter an invite code provided by a group member
                </p>
              </div>
            </div>

            <form onSubmit={handleJoinGroup} className="space-y-3">
              <div className="space-y-1.5">
                <label
                  htmlFor="join-invite-code"
                  className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
                >
                  Invite Code
                </label>
                <input
                  id="join-invite-code"
                  type="text"
                  required
                  value={inviteCode}
                  onChange={(e) => setInviteCode(e.target.value)}
                  placeholder="e.g. A1B2C3D4"
                  className="w-full px-3 py-2 font-mono uppercase bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                />
              </div>

              <button
                type="submit"
                disabled={isJoining || !inviteCode.trim()}
                className="w-full inline-flex items-center justify-center gap-2 py-2 px-4 rounded-lg bg-slateInk-primary hover:bg-slateInk-primary/90 disabled:opacity-50 text-white text-sm font-semibold shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slateInk-primary"
              >
                {isJoining ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                    <span>Joining...</span>
                  </>
                ) : (
                  'Join Group'
                )}
              </button>
            </form>
          </section>
        </div>

        {/* Groups List */}
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-slateInk-primary flex items-center gap-2">
              <Building2 className="w-5 h-5 text-pine" aria-hidden="true" />
              Active Groups ({groups.length})
            </h2>
          </div>

          {isLoading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 className="w-6 h-6 animate-spin text-pine" aria-hidden="true" />
            </div>
          ) : groups.length === 0 ? (
            <div className="text-center py-16 bg-surface border border-hairline rounded-2xl p-6 text-slateInk-secondary text-sm">
              You are not a member of any expense groups yet. Create one above or join with an invite code.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {groups.map((group) => {
                const memberCount = group.members.filter((m) => !m.left_at).length;
                return (
                  <button
                    key={group.id}
                    type="button"
                    onClick={() => onSelectGroup(group.id)}
                    className="p-5 bg-surface hover:bg-canvas/50 border border-hairline rounded-xl text-left transition-all hover:border-pine/40 shadow-sm flex flex-col justify-between group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                  >
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-mono font-medium text-slateInk-secondary px-2 py-0.5 bg-hairline/60 rounded">
                          #{group.id}
                        </span>
                        <ChevronRight className="w-4 h-4 text-slateInk-secondary group-hover:text-pine transition-colors" />
                      </div>
                      <h3 className="text-base font-semibold text-slateInk-primary group-hover:text-pine transition-colors">
                        {group.name}
                      </h3>
                    </div>

                    <div className="mt-6 pt-3 border-t border-hairline/60 flex items-center justify-between text-xs text-slateInk-secondary">
                      <span className="flex items-center gap-1.5 font-medium">
                        <Users className="w-3.5 h-3.5" aria-hidden="true" />
                        {memberCount} {memberCount === 1 ? 'member' : 'members'}
                      </span>
                      <span>Created {new Date(group.created_at).toLocaleDateString()}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
};
