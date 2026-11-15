# Smart Expense Splitter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an API-first, full-stack shared expense tracker and deterministic debt simplifier with an immutable ledger, confirmed settlements, and a human-in-the-loop natural-language expense parser, meeting all course quality, security, database, Docker, and GitHub PR requirements.

**Architecture:** Layered Python 3.12+ backend (`api -> application -> domain <- infrastructure`) backed by PostgreSQL 16 and FastAPI, paired with a React + TypeScript (Vite) SPA. All financial calculations (kuruş integer arithmetic, immutable reversals, greedy minimum-cash-flow debt simplification) live in framework-free `app/domain/`, while the LLM expense parser sits behind an `ExpenseParser` port with a deterministic fallback adapter and mandatory user draft confirmation.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL 16, PyJWT, pwdlib (Argon2), httpx, pytest, ruff, mypy, React 18, TypeScript, Vite, Vitest, Docker Compose, SonarQube, GitHub Actions.

**Spec:** [2026-11-15-smart-expense-splitter-design.md](../specs/2026-11-15-smart-expense-splitter-design.md)

## Global Constraints

- **Money representation:** All monetary values use integer kuruş (`int` / PostgreSQL `BIGINT`); `float` is forbidden in financial math.
- **Single payer (v1):** Every expense has exactly one `paid_by_user_id` (any active member of the group).
- **Immutable ledger:** `expenses` and `expense_splits` rows are never updated or deleted; reversals append a negating `REVERSAL` entry (`reverses_expense_id`), and edits execute `REVERSAL` + new `EXPENSE` inside one atomic database transaction.
- **Authorization:** Only active group members may access a group (`403 Forbidden` otherwise); only `created_by_user_id`, `paid_by_user_id`, or the group founder may reverse or edit an expense (`403 Forbidden` otherwise).
- **Flexible settlements:** Any active member (`from_user == current_user`) may create a `PENDING` settlement to another active member (`to_user != from_user`, `amount_kurus > 0`) without balance-cap locking; only `CONFIRMED` settlements affect net balances.
- **LLM boundary:** `ExpenseParser` outputs a non-persisted `ExpenseDraft` preview; LLM never performs balance arithmetic or writes directly to the database.
- **Runtime reproducibility:** Primary development and verification environment is Docker Compose (since host `python` points to WindowsApps store alias while `docker` and `git` are installed).
- **Course process:** Frequent meaningful commits across 2 developers with feature branches and at least 3 reviewed Pull Requests (`main` protected), A-grade SonarQube readiness, and documented AI usage in `README.md`.

## Review Focus

- **Degenerate split inputs:** `total_amount_kurus <= 0`, empty participant list, or duplicate `user_id` in splits must fail validation (`ValueError` / `422`), never divide by zero or create partial ledger entries. *(Pinned in Task 2)*
- **Cross-group IDOR & unauthorized reversal:** A non-member requesting group resources or a non-author/non-payer/non-founder attempting `reverse`/`edit` must receive `403 Forbidden`, and reversing an already-reversed expense must fail with `409 Conflict`. *(Pinned in Task 5 & Task 6)*
- **Rounding remainder & cyclic debt invariants:** Uneven splits (`100` kuruş across 3 members) and cyclic multi-member debts must preserve `sum(shares) == total_amount_kurus` and `sum(net_balances) == 0` deterministically. *(Pinned in Task 2 & Task 3)*
- **Malformed or mismatched LLM output:** Invalid JSON, unknown member names, or non-reconciling amounts from the LLM provider must never persist to DB and must either emit structured `warnings` or safely degrade to `RuleBasedFallbackParser`. *(Pinned in Task 8)*
- **Leaving group with non-zero balance & self-confirming settlement:** A member with `net_balance != 0` attempting to leave (`409 Conflict`) or a debtor attempting to confirm their own `PENDING` settlement (`403 Forbidden`) must be blocked. *(Pinned in Task 5 & Task 7)*

---

## File Structure

- Root & Infra: `.gitignore`, `.env.example`, `docker-compose.yml`, `sonar-project.properties`, `.github/workflows/ci.yml`, `README.md`
- Backend Domain (`backend/app/domain/`): `money.py`, `ledger.py`, `simplifier.py`, `settlement.py`
- Backend Application (`backend/app/application/`): `ports.py`, `auth_service.py`, `group_service.py`, `expense_service.py`, `settlement_service.py`, `parser_service.py`
- Backend Infrastructure (`backend/app/infrastructure/`): `config.py`, `security.py`, `db/base.py`, `db/models.py`, `db/session.py`, `db/repositories.py`, `llm/fallback_parser.py`, `llm/http_llm_parser.py`
- Backend Migrations & Entry (`backend/`): `pyproject.toml`, `Dockerfile`, `alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial.py`, `app/main.py`
- Backend API (`backend/app/api/`): `deps.py`, `schemas.py`, `auth.py`, `groups.py`, `expenses.py`, `settlements.py`
- Backend Tests (`backend/tests/`): `conftest.py`, `test_health.py`, `domain/test_money.py`, `domain/test_ledger_simplifier.py`, `domain/test_settlement.py`, `integration/test_auth_api.py`, `integration/test_groups_api.py`, `integration/test_expenses_api.py`, `integration/test_settlements_api.py`, `integration/test_parser_api.py`
- Frontend (`frontend/`): `package.json`, `tsconfig.json`, `vite.config.ts`, `Dockerfile`, `src/api/client.ts`, `src/types/api.ts`, `src/pages/AuthPage.tsx`, `src/pages/GroupsPage.tsx`, `src/pages/GroupDetailPage.tsx`, `src/components/NaturalExpenseBox.tsx`, `src/components/ExpenseDraftModal.tsx`, `src/components/ExpenseForm.tsx`, `src/components/BalancesPanel.tsx`, `src/components/LedgerHistory.tsx`, `src/components/SettlementsPanel.tsx`, `src/tests/ExpenseDraftModal.test.tsx`, `src/tests/BalancesPanel.test.tsx`

---

### Task 1: Project Scaffolding, Git Setup, Docker Compose & CI Baseline

**Files:**
- Create: `.gitignore`, `.env.example`, `docker-compose.yml`, `sonar-project.properties`, `.github/workflows/ci.yml`
- Create: `backend/pyproject.toml`, `backend/Dockerfile`, `backend/app/__init__.py`, `backend/app/main.py`
- Test: `backend/tests/test_health.py`

**Interfaces:**
- Produces: `backend/app/main.py:app` (FastAPI app exposing `GET /health -> {"status": "ok"}`), Docker services `db` (Postgres 16), `backend` (port `8000`), `frontend` (port `5173`), optional `sonarqube` (`profile: ["quality"]`).

- [ ] **Step 1: Initialize git repository and write failing health smoke test**

```python
# backend/tests/test_health.py
from fastapi.testclient import TestClient
from app.main import app


def test_health_endpoint_returns_ok():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 2: Run test inside backend container/venv to verify it fails**

Run: `docker compose run --rm backend pytest tests/test_health.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.main'` or image not yet built before `app/main.py`).

- [ ] **Step 3: Create scaffolding files (`docker-compose.yml`, `backend/pyproject.toml`, `backend/Dockerfile`, `backend/app/main.py`, `sonar-project.properties`, `.github/workflows/ci.yml`, `.gitignore`, `.env.example`)**

Configure `backend/pyproject.toml` with Python `>=3.12`, FastAPI, SQLAlchemy 2.0, psycopg[binary], Alembic, Pydantic Settings, PyJWT, pwdlib[argon2], httpx, pytest, pytest-cov, ruff, and mypy. Expose `GET /health` in `backend/app/main.py` with CORS configured from `ALLOWED_ORIGINS`. Configure `docker-compose.yml` with `db` (`postgres:16-alpine`, healthcheck), `backend`, `frontend` placeholder/build, and `sonarqube` under `profiles: ["quality"]`.

- [ ] **Step 4: Build backend image and run health test to verify it passes**

Run: `docker compose build backend && docker compose run --rm backend pytest tests/test_health.py -v`
Expected: PASS (`1 passed`).

- [ ] **Step 5: Commit**

```bash
git init
git add .gitignore .env.example docker-compose.yml sonar-project.properties .github/workflows/ci.yml backend/
git commit -m "chore: scaffold backend, docker-compose, and CI baseline"
```

---

### Task 2: Domain Money & Deterministic Split Math

**Files:**
- Create: `backend/app/domain/__init__.py`, `backend/app/domain/money.py`
- Test: `backend/tests/domain/test_money.py`

**Interfaces:**
- Produces:
  - `SplitType` (`Enum`: `EQUAL`, `EXACT`, `PERCENTAGE`)
  - `SplitParticipantInput(user_id: int, value: int | None = None)` (`value` is kuruş for `EXACT`, basis points `0..10000` for `PERCENTAGE`, `None` for `EQUAL`)
  - `AllocatedSplit(user_id: int, share_amount_kurus: int)`
  - `allocate_splits(total_amount_kurus: int, split_type: SplitType, participants: list[SplitParticipantInput]) -> list[AllocatedSplit]`
  - `DomainValidationError(Exception)`

- [ ] **Step 1: Write failing unit tests covering equal remainder, exact, percentage, and degenerate inputs**

```python
# backend/tests/domain/test_money.py
import pytest
from app.domain.money import (
    DomainValidationError,
    SplitParticipantInput,
    SplitType,
    allocate_splits,
)


def test_equal_split_distributes_remainder_by_sorted_user_id():
    result = allocate_splits(
        100,
        SplitType.EQUAL,
        [SplitParticipantInput(3), SplitParticipantInput(1), SplitParticipantInput(2)],
    )
    assert [(s.user_id, s.share_amount_kurus) for s in result] == [
        (1, 34),
        (2, 33),
        (3, 33),
    ]
    assert sum(s.share_amount_kurus for s in result) == 100


def test_percentage_split_uses_basis_points_and_distributes_remainder():
    result = allocate_splits(
        101,
        SplitType.PERCENTAGE,
        [SplitParticipantInput(1, 5000), SplitParticipantInput(2, 5000)],
    )
    assert [(s.user_id, s.share_amount_kurus) for s in result] == [(1, 51), (2, 50)]


def test_exact_split_validates_sum_equals_total():
    with pytest.raises(DomainValidationError):
        allocate_splits(
            500,
            SplitType.EXACT,
            [SplitParticipantInput(1, 200), SplitParticipantInput(2, 200)],
        )


@pytest.mark.parametrize(
    "total,participants",
    [
        (0, [SplitParticipantInput(1)]),
        (-100, [SplitParticipantInput(1)]),
        (100, []),
        (100, [SplitParticipantInput(1), SplitParticipantInput(1)]),
    ],
)
def test_rejects_degenerate_split_inputs(total, participants):
    with pytest.raises(DomainValidationError):
        allocate_splits(total, SplitType.EQUAL, participants)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose run --rm backend pytest tests/domain/test_money.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'app.domain.money'`).

- [ ] **Step 3: Implement `allocate_splits` and invariants in `backend/app/domain/money.py`**

Sort participants by `user_id` ascending before computing remainders. Enforce `total_amount_kurus > 0`, non-empty unique `user_id`s, non-negative share values, `sum == 10000` for `PERCENTAGE` (integer floor `(total * bps) // 10000` + deterministic `+1` remainder distribution), and `sum == total_amount_kurus` for `EXACT`. Zero framework imports allowed in `app/domain/`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `docker compose run --rm backend pytest tests/domain/test_money.py -v`
Expected: PASS (`7 passed`).

- [ ] **Step 5: Commit**

```bash
git add backend/app/domain/ backend/tests/domain/test_money.py
git commit -m "feat(domain): add kurus split allocation with deterministic remainders"
```

---

### Task 3: Domain Ledger, Minimum-Cash-Flow Simplifier & Settlement State Machine

**Files:**
- Create: `backend/app/domain/ledger.py`, `backend/app/domain/simplifier.py`, `backend/app/domain/settlement.py`
- Test: `backend/tests/domain/test_ledger_simplifier.py`, `backend/tests/domain/test_settlement.py`

**Interfaces:**
- Consumes: `DomainValidationError` from `app.domain.money`
- Produces:
  - `LedgerSplit(user_id: int, share_amount_kurus: int)`
  - `LedgerEntry(expense_id: int, entry_type: Literal["EXPENSE", "REVERSAL"], paid_by_user_id: int, total_amount_kurus: int, splits: list[LedgerSplit])`
  - `ConfirmedSettlement(from_user_id: int, to_user_id: int, amount_kurus: int)`
  - `compute_net_balances(member_ids: list[int], entries: list[LedgerEntry], confirmed_settlements: list[ConfirmedSettlement]) -> dict[int, int]`
  - `TransferSuggestion(from_user_id: int, to_user_id: int, amount_kurus: int)`
  - `simplify_debts(net_balances: dict[int, int]) -> list[TransferSuggestion]`
  - `SettlementStatus` (`PENDING`, `CONFIRMED`, `REJECTED`, `CANCELLED`)
  - `SettlementAction` (`CONFIRM`, `REJECT`, `CANCEL`)
  - `transition_settlement(current_status: SettlementStatus, action: SettlementAction, actor_id: int, from_user_id: int, to_user_id: int) -> SettlementStatus`
  - `DomainAuthorizationError(Exception)`

- [ ] **Step 1: Write failing unit tests for net balances, cyclic simplification, and settlement state transitions**

```python
# backend/tests/domain/test_ledger_simplifier.py
from app.domain.ledger import ConfirmedSettlement, LedgerEntry, LedgerSplit, compute_net_balances
from app.domain.simplifier import TransferSuggestion, simplify_debts


def test_cyclic_expenses_and_reversal_preserve_zero_sum_and_minimize_transfers():
    # A pays 300 for A,B,C -> B:+0-100, C:-100, A:+200
    # B pays 300 for A,B,C -> A:+100, B:+100, C:-200
    entries = [
        LedgerEntry(1, "EXPENSE", 1, 300, [LedgerSplit(1, 100), LedgerSplit(2, 100), LedgerSplit(3, 100)]),
        LedgerEntry(2, "EXPENSE", 2, 300, [LedgerSplit(1, 100), LedgerSplit(2, 100), LedgerSplit(3, 100)]),
        LedgerEntry(3, "EXPENSE", 1, 600, [LedgerSplit(1, 300), LedgerSplit(2, 300)]),
        LedgerEntry(4, "REVERSAL", 1, -600, [LedgerSplit(1, -300), LedgerSplit(2, -300)]),
    ]
    settlements = [ConfirmedSettlement(from_user_id=3, to_user_id=1, amount_kurus=100)]
    balances = compute_net_balances([1, 2, 3], entries, settlements)
    assert balances == {1: 0, 2: 100, 3: -100}
    assert sum(balances.values()) == 0
    assert simplify_debts(balances) == [TransferSuggestion(from_user_id=3, to_user_id=2, amount_kurus=100)]
```

```python
# backend/tests/domain/test_settlement.py
import pytest
from app.domain.money import DomainValidationError
from app.domain.settlement import (
    DomainAuthorizationError,
    SettlementAction,
    SettlementStatus,
    transition_settlement,
)


def test_only_receiver_can_confirm_or_reject_pending_settlement():
    assert transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, 2, 1, 2) == SettlementStatus.CONFIRMED
    with pytest.raises(DomainAuthorizationError):
        transition_settlement(SettlementStatus.PENDING, SettlementAction.CONFIRM, 1, 1, 2)


def test_only_sender_can_cancel_pending_settlement_and_confirmed_is_terminal():
    assert transition_settlement(SettlementStatus.PENDING, SettlementAction.CANCEL, 1, 1, 2) == SettlementStatus.CANCELLED
    with pytest.raises(DomainValidationError):
        transition_settlement(SettlementStatus.CONFIRMED, SettlementAction.REJECT, 2, 1, 2)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `docker compose run --rm backend pytest tests/domain/ -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `ledger.py`, `simplifier.py`, and `settlement.py`**

In `compute_net_balances`, apply `paid_by_user_id += total_amount_kurus`, subtract each `share_amount_kurus`, add `settlement.amount_kurus` to `from_user_id`, subtract from `to_user_id`, and assert `sum == 0`. In `simplify_debts`, verify `sum == 0`, sort creditors (`net > 0`) and debtors (`net < 0`) by `(-abs(amount), user_id)` deterministically, and greedily emit transfers until all balances reach `0`.

- [ ] **Step 4: Run all domain tests to verify they pass**

Run: `docker compose run --rm backend pytest tests/domain/ -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/domain/ backend/tests/domain/
git commit -m "feat(domain): add immutable ledger math, debt simplifier, and settlement state machine"
```

---

### Task 4: Database Models, Alembic Migration & JWT Auth API

**Files:**
- Create: `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`
- Create: `backend/app/infrastructure/__init__.py`, `backend/app/infrastructure/config.py`, `backend/app/infrastructure/security.py`, `backend/app/infrastructure/db/__init__.py`, `backend/app/infrastructure/db/base.py`, `backend/app/infrastructure/db/models.py`, `backend/app/infrastructure/db/session.py`
- Create: `backend/app/application/__init__.py`, `backend/app/application/auth_service.py`
- Create: `backend/app/api/__init__.py`, `backend/app/api/deps.py`, `backend/app/api/schemas.py`, `backend/app/api/auth.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/conftest.py`, `backend/tests/integration/test_auth_api.py`

**Interfaces:**
- Produces:
  - SQLAlchemy models: `User`, `Group`, `GroupMember`, `GroupInvite`, `Expense`, `ExpenseSplit`, `Settlement`
  - `get_db()`, `get_current_user()` in `app/api/deps.py`
  - Auth endpoints: `POST /api/v1/auth/register` (`201`), `POST /api/v1/auth/login` (`200` returning `{access_token, token_type}`), `GET /api/v1/auth/me` (`200`)

- [ ] **Step 1: Write failing integration tests for user registration, duplicate email, login, and `/auth/me`**

```python
# backend/tests/integration/test_auth_api.py
def test_register_login_and_fetch_me(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "ali@example.com", "display_name": "Ali", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert "password_hash" not in reg.json()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ali@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "ali@example.com"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose run --rm backend pytest tests/integration/test_auth_api.py -v`
Expected: FAIL (`404` or missing DB fixtures).

- [ ] **Step 3: Implement SQLAlchemy models, initial Alembic migration, Argon2 + JWT security, and Auth router**

Define all 7 tables in `models.py` (`Expense.currency` defaults to `"TRY"`, `Expense.reverses_expense_id` has unique constraint so an expense can be reversed at most once, `Settlement.amount_kurus` has `CheckConstraint("amount_kurus > 0")`). Wire `conftest.py` to run Alembic migrations against a clean PostgreSQL test database/schema and wrap/clean state per test.

- [ ] **Step 4: Run Alembic upgrade and auth integration tests to verify they pass**

Run: `docker compose up -d db && docker compose run --rm backend pytest tests/integration/test_auth_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/alembic* backend/app/ backend/tests/
git commit -m "feat(auth): add PostgreSQL schema, Alembic migration, and JWT auth endpoints"
```

---

### Task 5: Groups, Shareable Invites & Member Leave Protection

**Files:**
- Create: `backend/app/application/group_service.py`, `backend/app/api/groups.py`
- Modify: `backend/app/api/schemas.py`, `backend/app/main.py`
- Test: `backend/tests/integration/test_groups_api.py`

**Interfaces:**
- Consumes: `get_current_user`, `get_db`, `compute_net_balances`
- Produces:
  - `POST /api/v1/groups` (`201`)
  - `GET /api/v1/groups` (`200`)
  - `GET /api/v1/groups/{group_id}` (`200` for active member, `403` for non-member)
  - `POST /api/v1/groups/{group_id}/invites` (`201` returning `{code, expires_at}`)
  - `POST /api/v1/groups/join` (`200` taking `{code}`)
  - `DELETE /api/v1/groups/{group_id}/members/me` (`204` if `net_balance == 0`, `409` if `net_balance != 0`)

- [ ] **Step 1: Write failing integration tests for group creation, invite join, IDOR `403`, and non-zero balance leave block**

Assert that a user who is not a member of a group receives `403 Forbidden` on `GET /api/v1/groups/{group_id}`, another user can join via invite code, and a member with zero net balance leaves with `204` (while non-zero balance returns `409` — expanded with expense fixture once Task 6 lands, tested here via service/seeded ledger entry).

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose run --rm backend pytest tests/integration/test_groups_api.py -v`
Expected: FAIL (`404 Not Found`).

- [ ] **Step 3: Implement `group_service.py` and `api/groups.py`**

Generate URL-safe random invite codes (`secrets.token_urlsafe(8)`), mark creator as active `GroupMember` and `created_by_user_id` on `Group`, enforce active membership check on every group route, and check `compute_net_balances` before setting `left_at` on leave.

- [ ] **Step 4: Run tests to verify they pass**

Run: `docker compose run --rm backend pytest tests/integration/test_groups_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ backend/tests/integration/test_groups_api.py
git commit -m "feat(groups): add group CRUD, invite codes, IDOR guards, and leave balance check"
```

---

### Task 6: Immutable Expense Ledger, Reversal/Edit & Balance/Simplification API

**Files:**
- Create: `backend/app/application/expense_service.py`, `backend/app/api/expenses.py`
- Modify: `backend/app/api/schemas.py`, `backend/app/main.py`
- Test: `backend/tests/integration/test_expenses_api.py`

**Interfaces:**
- Consumes: `allocate_splits`, `compute_net_balances`, `simplify_debts`, `get_current_user`
- Produces:
  - `POST /api/v1/groups/{group_id}/expenses` (`201`, single `paid_by_user_id`, `split_type`, `participants`)
  - `GET /api/v1/groups/{group_id}/expenses` (`200`, immutable chronological entries with `is_reversed` flag)
  - `POST /api/v1/groups/{group_id}/expenses/{expense_id}/reverse` (`201`, creates negating `REVERSAL`)
  - `PUT /api/v1/groups/{group_id}/expenses/{expense_id}` (`200`, atomic `REVERSAL` + new `EXPENSE` in single DB transaction)
  - `GET /api/v1/groups/{group_id}/balances` (`200`, `{members: [...], simplified_transfers: [...], pending_settlements_count: int}`)

- [ ] **Step 1: Write failing integration tests for expense creation, uneven split, authorized vs unauthorized `403` reversal, double-reversal `409`, atomic edit, and balances**

Test that:
- Member C (neither `created_by`, `paid_by`, nor group founder) receives `403 Forbidden` when calling `/reverse` or `PUT`.
- Authorized member reverses once (`201`), second reversal returns `409 Conflict`.
- `PUT` creates both `REVERSAL` and new `EXPENSE` atomically; balances and `simplified_transfers` update accurately.
- Member with non-zero balance gets `409 Conflict` when trying `DELETE /api/v1/groups/{group_id}/members/me`.

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose run --rm backend pytest tests/integration/test_expenses_api.py -v`
Expected: FAIL (`404 Not Found`).

- [ ] **Step 3: Implement `expense_service.py` and `api/expenses.py`**

Validate that `paid_by_user_id` and every split participant are active members of the group. Wrap `PUT` (edit) in a single transaction that inserts the `REVERSAL` row first (relying on unique `reverses_expense_id` to prevent concurrent double-reversal) and then inserts the replacement `EXPENSE` and splits.

- [ ] **Step 4: Run tests to verify they pass**

Run: `docker compose run --rm backend pytest tests/integration/test_expenses_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ backend/tests/integration/test_expenses_api.py
git commit -m "feat(expenses): add immutable expense ledger, reversal/edit auth, and balances API"
```

---

### Task 7: Confirmed Settlement API

**Files:**
- Create: `backend/app/application/settlement_service.py`, `backend/app/api/settlements.py`
- Modify: `backend/app/api/schemas.py`, `backend/app/main.py`
- Test: `backend/tests/integration/test_settlements_api.py`

**Interfaces:**
- Consumes: `transition_settlement`, `SettlementStatus`, `SettlementAction`, `get_current_user`
- Produces:
  - `POST /api/v1/groups/{group_id}/settlements` (`201`, `{to_user_id, amount_kurus, note?}` -> returns `SettlementResponse` including `has_existing_pending_warning: bool`)
  - `GET /api/v1/groups/{group_id}/settlements` (`200`)
  - `POST /api/v1/groups/{group_id}/settlements/{settlement_id}/confirm` (`200`)
  - `POST /api/v1/groups/{group_id}/settlements/{settlement_id}/reject` (`200`)
  - `POST /api/v1/groups/{group_id}/settlements/{settlement_id}/cancel` (`200`)

- [ ] **Step 1: Write failing integration tests for flexible settlement creation, pending overlap warning, debtor self-confirm `403`, and balance update only after `CONFIRMED`**

Assert that creating a second `PENDING` settlement between the same `(from_user, to_user)` succeeds (`201`) with `has_existing_pending_warning == True`, `PENDING` does not alter `GET /balances`, debtor confirming returns `403`, and receiver confirming updates `GET /balances` net balances.

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose run --rm backend pytest tests/integration/test_settlements_api.py -v`
Expected: FAIL (`404 Not Found`).

- [ ] **Step 3: Implement `settlement_service.py` and `api/settlements.py`**

Enforce `from_user_id == current_user.id`, `to_user_id != from_user_id`, both active members, `amount_kurus > 0`, and delegate status transition checks to `domain/settlement.py`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `docker compose run --rm backend pytest tests/integration/test_settlements_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ backend/tests/integration/test_settlements_api.py
git commit -m "feat(settlements): add pending/confirmed settlement workflow and warnings"
```

---

### Task 8: Natural-Language Expense Parser (`ExpenseParser` Port, Fallback & LLM Adapters)

**Files:**
- Create: `backend/app/application/parser_service.py`, `backend/app/infrastructure/llm/__init__.py`, `backend/app/infrastructure/llm/fallback_parser.py`, `backend/app/infrastructure/llm/http_llm_parser.py`
- Modify: `backend/app/api/expenses.py`, `backend/app/api/schemas.py`, `backend/app/infrastructure/config.py`
- Test: `backend/tests/integration/test_parser_api.py`

**Interfaces:**
- Produces:
  - `SplitParticipantDraft(user_id: int | None, display_name: str, share_amount_kurus: int | None = None, percentage_bps: int | None = None)`
  - `ExpenseDraft(title: str, total_amount_kurus: int, paid_by_user_id: int | None, split_type: SplitType, participants: list[SplitParticipantDraft], warnings: list[str], parser_source: Literal["llm", "fallback"])`
  - `ExpenseParser` protocol (`async def parse(self, text: str, members: list[GroupMemberRef], current_user_id: int) -> ExpenseDraft`)
  - `POST /api/v1/groups/{group_id}/expenses/parse` (`200`, returns `ExpenseDraft`, never mutates `expenses` table)

- [ ] **Step 1: Write failing tests for fallback parsing, LLM malformed-JSON safety, amount mismatch warnings, and non-persistence**

Test:
1. Fallback parser parses `"Akşam yemeği 960 TL, Ali ve Veli eşit"` into `96000` kuruş and matching member IDs without any API key.
2. Mocked LLM returning invalid JSON or mismatched share sum triggers safe warning/fallback instead of `500` or DB write.
3. Calling `POST /api/v1/groups/{group_id}/expenses/parse` leaves `GET /api/v1/groups/{group_id}/expenses` empty (`[]`).

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose run --rm backend pytest tests/integration/test_parser_api.py -v`
Expected: FAIL (`404 Not Found`).

- [ ] **Step 3: Implement `ExpenseParser`, `RuleBasedFallbackParser`, `HTTPLLMExpenseParser`, and `/expenses/parse` endpoint**

Keep system prompt and user text strictly separated; validate LLM JSON through Pydantic; reconcile `sum(participants)` against `total_amount_kurus` and unknown member names into `warnings[]`; fall back cleanly to `RuleBasedFallbackParser` on timeout, missing `LLM_API_KEY`, or invalid JSON.

- [ ] **Step 4: Run tests to verify they pass**

Run: `docker compose run --rm backend pytest tests/integration/test_parser_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/ backend/tests/integration/test_parser_api.py
git commit -m "feat(ai-parser): add ExpenseParser port, LLM adapter, fallback parser, and parse endpoint"
```

---

### Task 9: Frontend SPA (React + TypeScript + Vite)

**Files:**
- Create: `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/Dockerfile`, `frontend/index.html`
- Create: `frontend/src/types/api.ts`, `frontend/src/api/client.ts`, `frontend/src/App.tsx`, `frontend/src/main.tsx`
- Create: `frontend/src/pages/AuthPage.tsx`, `frontend/src/pages/GroupsPage.tsx`, `frontend/src/pages/GroupDetailPage.tsx`
- Create: `frontend/src/components/NaturalExpenseBox.tsx`, `frontend/src/components/ExpenseDraftModal.tsx`, `frontend/src/components/ExpenseForm.tsx`, `frontend/src/components/BalancesPanel.tsx`, `frontend/src/components/LedgerHistory.tsx`, `frontend/src/components/SettlementsPanel.tsx`
- Test: `frontend/src/tests/ExpenseDraftModal.test.tsx`, `frontend/src/tests/BalancesPanel.test.tsx`

**Interfaces:**
- Consumes: Backend REST endpoints under `/api/v1/*` via Vite dev proxy / Nginx `/api` proxy.
- Produces: Complete web workflow (Login/Register, Group list + Create/Join by invite code, Natural-language parse -> Draft review/edit modal -> Save expense, Classic expense form, Balances & Simplified transfers, Ledger history with Reverse/Edit buttons, Settlement create/confirm/reject/cancel + `has_existing_pending_warning` banner).

- [ ] **Step 1: Write failing Vitest tests for `ExpenseDraftModal` (warnings + editable confirmation) and `BalancesPanel` (kuruş formatting + simplified transfer list)**

Assert that `ExpenseDraftModal` displays parser `warnings`, lets the user adjust title/amount before clicking confirm, and `BalancesPanel` formats `96000` kuruş cleanly (`960,00 TL`) and shows pending settlement warning indicator.

- [ ] **Step 2: Run frontend tests to verify they fail**

Run: `docker compose run --rm frontend npm test -- --run`
Expected: FAIL (files not yet created).

- [ ] **Step 3: Implement Vite React TypeScript app, typed API client, pages, and components**

Keep all money inputs converted safely at the UI boundary (`parseTlToKurus` / `formatKurusToTl` using integer string parsing, never float multiplication bugs). Surface clear error banners on `403`/`409`/`422` API responses.

- [ ] **Step 4: Run Vitest and TypeScript typecheck to verify they pass**

Run: `docker compose run --rm frontend sh -c "npm test -- --run && npx tsc --noEmit"`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/
git commit -m "feat(frontend): add React TypeScript SPA for groups, NLP draft review, ledger, and settlements"
```

---

### Task 10: Full-Stack Docker Verification, Quality Gate & Documentation

**Files:**
- Create: `README.md`
- Modify: `sonar-project.properties`, `docker-compose.yml` (if proxy/nginx refinements needed)

**Interfaces:**
- Produces: Verified end-to-end Docker Compose stack, passing lint/type/test/coverage checks, SonarQube scan configuration, and complete `README.md` covering architecture, AI tools & in-app NLP design, challenges/solutions, setup, and 2-person PR workflow.

- [ ] **Step 1: Verify full backend + frontend lint, typecheck, and test suite with coverage**

Run:
```bash
docker compose run --rm backend sh -c "ruff check . && mypy app && pytest --cov=app --cov-report=term-missing"
docker compose run --rm frontend sh -c "npm run lint && npx tsc --noEmit && npm test -- --run"
```
Expected: Zero lint/type errors, all tests passing, domain coverage >= 95%.

- [ ] **Step 2: Verify full Docker Compose boot and API health + frontend serving**

Run: `docker compose up -d --build && docker compose ps`
Expected: `db` healthy, `backend` running on `:8000`, `frontend` serving on `:5173` (or `:80`), Alembic migrations applied cleanly.

- [ ] **Step 3: Write `README.md` per `course-guide.md` requirements**

Document: project goal, layered architecture diagram/overview, database schema summary, **AI usage transparency** (agentic engineering tools used during development + `ExpenseParser` LLM/fallback architecture), challenges encountered & solutions, Docker/SonarQube run instructions, and 2-developer GitHub PR contribution workflow.

- [ ] **Step 4: Re-run full checks after final edits and tear down test containers cleanly**

Run: `docker compose run --rm backend pytest -v && docker compose down`
Expected: All tests pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add README.md sonar-project.properties docker-compose.yml
git commit -m "docs: add architecture, AI usage, and setup documentation"
```

---

## Suggested 2-Developer GitHub PR Split (Course Requirement: >= 3 PRs, Balanced Contributions)

To satisfy the instructor's GitHub tracking and >= 3 PR rule cleanly:
1. **PR #1 (`feat/scaffold-and-domain` — Dev A + Dev B pair/review):** Tasks 1, 2, 3 (Docker, CI, SonarQube config, Domain money/ledger/simplifier/settlement).
2. **PR #2 (`feat/auth-and-groups` — Dev A):** Tasks 4, 5 (DB schema, Alembic, JWT Auth, Groups & Invites).
3. **PR #3 (`feat/expenses-and-settlements-api` — Dev A):** Tasks 6, 7 (Immutable Ledger API, Reversals/Edits, Balances, Settlements).
4. **PR #4 (`feat/ai-expense-parser` — Dev B):** Task 8 (`ExpenseParser` port, LLM + Fallback adapters, `/expenses/parse` endpoint).
5. **PR #5 (`feat/react-web-ui` — Dev B):** Task 9 (React + TypeScript SPA + Vitest tests).
6. **PR #6 (`chore/quality-and-docs` — Dev A + Dev B):** Task 10 (SonarQube scan fixes, coverage polish, `README.md`).
