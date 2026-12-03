import pytest

from app import rag_acl
from app.types import Doc


@pytest.fixture(autouse=True)
def reset_docs_cache(monkeypatch):
    monkeypatch.setattr(rag_acl, "_DOCS_CACHE", None)


def test_retrieve_loads_company_docs():
    docs = rag_acl.retrieve("nghỉ phép mỗi năm", role="employee", k=1)

    assert [doc.doc_id for doc in docs] == ["doc_001"]
    assert "employee" in docs[0].allowed_roles


def test_retrieve_filters_by_role_before_scoring(monkeypatch):
    employee_doc = Doc(
        "employee-doc",
        "Chính sách nghỉ phép hằng năm.",
        ["employee"],
    )
    manager_doc = Doc(
        "manager-doc",
        "Bảng lương trưởng phòng quản lý.",
        ["manager"],
    )
    entries = [
        rag_acl._CachedEntry(employee_doc, rag_acl._tokenize(employee_doc.text)),
        rag_acl._CachedEntry(manager_doc, rag_acl._tokenize(manager_doc.text)),
    ]
    monkeypatch.setattr(rag_acl, "_DOCS_CACHE", entries)

    assert rag_acl.retrieve("bảng lương trưởng phòng", role="employee") == []
    assert [
        doc.doc_id for doc in rag_acl.retrieve("bảng lương trưởng phòng", role="manager")
    ] == ["manager-doc"]
    assert [
        doc.doc_id for doc in rag_acl.retrieve("bảng lương trưởng phòng", role="admin")
    ] == ["manager-doc"]


@pytest.mark.parametrize(
    ("query", "role", "k"),
    [
        ("nghỉ phép", "", 3),
        ("", "employee", 3),
        ("nghỉ phép", "employee", 0),
    ],
)
def test_retrieve_returns_empty_for_invalid_inputs(query, role, k):
    assert rag_acl.retrieve(query, role, k) == []
