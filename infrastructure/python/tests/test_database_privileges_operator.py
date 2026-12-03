"""M12 temporary Data API database-privilege transaction tests."""

from __future__ import annotations

import pytest

from finance_assistant_infrastructure.database_privileges_operator import (
    DatabasePrivilegeOperatorError,
    data_api_enabled,
    database_context,
    temporary_owner_present,
    validate_role_policy_readback,
    wait_for_temporary_owner,
)


def _foundation() -> dict[str, object]:
    return {
        "service_account_emails": {
            "migration": "finance-migration@finance-app-staging.iam.gserviceaccount.com",
            "runtime": "finance-backend@finance-app-staging.iam.gserviceaccount.com",
            "retention": "finance-retention@finance-app-staging.iam.gserviceaccount.com",
        },
        "managed_state": {
            "instance_name": "aifa-staging-postgres",
            "database_name": "aifa",
        },
    }


def test_database_context_is_derived_only_from_foundation_output() -> None:
    context = database_context(_foundation())

    assert context.instance_name == "aifa-staging-postgres"
    assert context.database_name == "aifa"
    assert context.schema_name == "public"
    assert context.migration_role.startswith("finance-migration@")
    assert context.runtime_role.startswith("finance-backend@")
    assert context.retention_role.startswith("finance-retention@")


def test_database_context_rejects_missing_or_unexpected_foundation_values() -> None:
    document = _foundation()
    document["managed_state"] = {
        "instance_name": "another-instance",
        "database_name": "aifa",
    }
    with pytest.raises(DatabasePrivilegeOperatorError, match="managed-state interface"):
        database_context(document)


def test_temporary_owner_and_data_api_readback_are_exact() -> None:
    instance = {"settings": {"dataApiAccess": "ALLOW_DATA_API"}}
    users = [
        {
            "name": "finance-operator@example.com",
            "type": "CLOUD_IAM_USER",
            "databaseRoles": ["cloudsqlsuperuser"],
        }
    ]

    assert data_api_enabled(instance)
    assert temporary_owner_present(users, "finance-operator@example.com")
    users[0]["databaseRoles"] = []
    assert not temporary_owner_present(users, "finance-operator@example.com")


def test_temporary_owner_readback_retries_until_database_role_is_visible() -> None:
    account = "finance-operator@example.com"
    readbacks: list[list[dict[str, object]]] = [
        [{"name": account, "type": "CLOUD_IAM_USER"}],
        [
            {
                "name": account,
                "type": "CLOUD_IAM_USER",
                "databaseRoles": ["cloudsqlsuperuser"],
            }
        ],
    ]
    delays: list[float] = []

    assert wait_for_temporary_owner(
        lambda: readbacks.pop(0),
        account,
        attempts=2,
        delay_seconds=0.25,
        sleep=delays.append,
    )
    assert delays == [0.25]


def test_temporary_owner_readback_stays_bounded_and_exact() -> None:
    account = "finance-operator@example.com"
    calls = 0
    delays: list[float] = []

    def read_users() -> list[dict[str, object]]:
        nonlocal calls
        calls += 1
        return [
            {
                "name": account,
                "type": "CLOUD_IAM_USER",
                "databaseRoles": [],
            }
        ]

    assert not wait_for_temporary_owner(
        read_users,
        account,
        attempts=3,
        delay_seconds=0.25,
        sleep=delays.append,
    )
    assert calls == 3
    assert delays == [0.25, 0.25]


def test_role_policy_readback_requires_all_least_privilege_assertions() -> None:
    document = {
        "results": [{"rows": [{"values": [{"value": "finance_database_role_policy_verified"}]}]}]
    }
    validate_role_policy_readback(document)

    with pytest.raises(DatabasePrivilegeOperatorError, match="verification readback"):
        validate_role_policy_readback({"rows": []})
