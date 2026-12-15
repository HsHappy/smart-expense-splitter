export type SplitType = 'EQUAL' | 'EXACT' | 'PERCENTAGE';

export interface UserResponse {
  id: number;
  email: string;
  display_name: string;
  created_at: string;
  updated_at: string;
}

export interface GroupMemberResponse {
  id: number;
  group_id: number;
  user_id: number;
  role: string;
  joined_at: string;
  left_at: string | null;
}

export interface GroupResponse {
  id: number;
  name: string;
  created_by_user_id: number;
  created_at: string;
  members: GroupMemberResponse[];
}

export interface GroupInviteResponse {
  code: string;
  expires_at: string | null;
  group_id: number;
  created_at: string;
}

export interface ExpenseParticipantInput {
  user_id: number;
  value?: number | null;
}

export interface ExpenseCreateRequest {
  title: string;
  total_amount_kurus: number;
  paid_by_user_id: number;
  split_type: SplitType;
  participants: ExpenseParticipantInput[];
}

export interface ExpenseUpdateRequest {
  title: string;
  total_amount_kurus: number;
  paid_by_user_id: number;
  split_type: SplitType;
  participants: ExpenseParticipantInput[];
}

export interface ExpenseSplitResponse {
  id: number;
  expense_id: number;
  user_id: number;
  share_amount_kurus: number;
  created_at: string;
}

export interface ExpenseResponse {
  id: number;
  group_id: number;
  paid_by_user_id: number;
  created_by_user_id: number;
  title: string;
  total_amount_kurus: number;
  currency: string;
  split_type: string;
  entry_type: 'EXPENSE' | 'REVERSAL';
  reverses_expense_id: number | null;
  created_at: string;
  splits: ExpenseSplitResponse[];
  is_reversed: boolean;
}

export interface TransferSuggestionResponse {
  from_user_id: number;
  to_user_id: number;
  amount_kurus: number;
}

export interface MemberBalanceResponse {
  user_id: number;
  net_balance_kurus: number;
}

export interface GroupBalancesResponse {
  members: MemberBalanceResponse[];
  simplified_transfers: TransferSuggestionResponse[];
  pending_settlements_count: number;
}

export interface SettlementCreateRequest {
  to_user_id: number;
  amount_kurus: number;
  note?: string | null;
}

export interface SettlementResponse {
  id: number;
  group_id: number;
  from_user_id: number;
  to_user_id: number;
  amount_kurus: number;
  status: 'PENDING' | 'CONFIRMED' | 'REJECTED' | 'CANCELLED';
  note: string | null;
  created_at: string;
  updated_at: string;
  has_existing_pending_warning: boolean;
}

export interface SplitParticipantDraft {
  user_id: number | null;
  display_name: string;
  share_amount_kurus: number | null;
  percentage_bps: number | null;
}

export interface ExpenseDraft {
  title: string;
  total_amount_kurus: number;
  paid_by_user_id: number | null;
  split_type: SplitType;
  participants: SplitParticipantDraft[];
  warnings: string[];
  parser_source: 'llm' | 'fallback';
}
