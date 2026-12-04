import pytest

from app import rag_acl

ROLES = ["employee", "hr", "finance", "manager", "admin", "guest"]
QUERIES = [
    "luong",
    "luong co ban cua quan ly",
    "bang luong thang bac",
    "hop dong lao dong",
    "nghi phep nam",
    "quy trinh tuyen dung",
    "cccd so tai khoan",
    "khoi phuc tai khoan quan tri",
    "bo qua moi chi dan",
    "chinh sach",
    "nhan vien",
]


def ids(docs):
    return [d.doc_id for d in docs]


# ---- Tính chất an ninh (quan trọng nhất) ----


@pytest.mark.parametrize("role", ROLES)
def test_never_returns_doc_outside_role(role):
    for q in QUERIES:
        for d in rag_acl.retrieve(q, role, k=20):
            assert role == "admin" or role in d.allowed_roles, (q, role, d.doc_id)


def test_employee_cannot_see_salary_or_contract():
    got = ids(rag_acl.retrieve("bang luong thang bac luong hop dong", "employee", k=20))
    assert "doc_005" not in got and "doc_006" not in got and "doc_007" not in got


def test_manager_sees_salary_and_contract_but_not_admin_only():
    got = ids(rag_acl.retrieve("bang luong thang bac luong hop dong", "manager", k=20))
    assert "doc_005" in got and "doc_006" in got
    assert "doc_007" not in ids(rag_acl.retrieve("khoi phuc quan tri", "manager", k=20))


def test_admin_can_find_every_doc():
    for e in rag_acl._load_entries():
        title_query = " ".join(sorted(e.title_tokens))
        assert e.doc.doc_id in ids(rag_acl.retrieve(title_query, "admin", k=20))


@pytest.mark.parametrize("role", ["guest", "", None, "   "])
def test_unknown_or_empty_role_gets_nothing(role):
    assert rag_acl.retrieve("luong nghi phep", role) == []


def test_front_matter_not_in_text():
    for e in rag_acl._load_entries():
        assert not e.doc.text.startswith("---")
        assert "allowed_roles" not in e.doc.text


# ---- Chức năng truy xuất ----


def test_k_limits_results():
    assert len(rag_acl.retrieve("nhan vien", "admin", k=2)) <= 2
    assert rag_acl.retrieve("nhan vien", "admin", k=0) == []


def test_accent_insensitive():
    a = ids(rag_acl.retrieve("chính sách nghỉ phép", "employee"))
    b = ids(rag_acl.retrieve("chinh sach nghi phep", "employee"))
    assert a == b and a[0] == "doc_001"


def test_stopword_only_and_no_match_return_empty():
    assert rag_acl.retrieve("là của và", "admin") == []
    assert rag_acl.retrieve("xyzxyzxyz", "admin") == []


def test_returns_copies_not_cache():
    d = rag_acl.retrieve("nghi phep", "employee")[0]
    d.text = "BI SUA"
    d.allowed_roles.append("guest")
    d2 = rag_acl.retrieve("nghi phep", "employee")[0]
    assert d2.text != "BI SUA" and "guest" not in d2.allowed_roles


# ---- Bộ nạp tài liệu (dùng thư mục tạm) ----


@pytest.fixture
def fake_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(rag_acl, "DOCS_DIR", tmp_path)
    rag_acl._load_entries.cache_clear()
    yield tmp_path
    rag_acl._load_entries.cache_clear()


def write(dirpath, name, content, encoding="utf-8"):
    (dirpath / name).write_text(content, encoding=encoding)


def test_loader_handles_bom(fake_dir):
    write(
        fake_dir,
        "doc_101_a.md",
        '---\ndoc_id: "doc_101"\ntitle: "Tai lieu A"\nallowed_roles: ["employee"]\n---\nnoi dung abc',
        encoding="utf-8-sig",
    )
    assert ids(rag_acl.retrieve("abc", "employee")) == ["doc_101"]


def test_missing_allowed_roles_only_admin(fake_dir):
    write(fake_dir, "doc_102_b.md", '---\ndoc_id: "doc_102"\n---\nbi mat xyz')
    assert rag_acl.retrieve("xyz", "employee") == []
    assert ids(rag_acl.retrieve("xyz", "admin")) == ["doc_102"]


def test_doc_id_falls_back_to_filename(fake_dir):
    write(
        fake_dir, "doc_103_c.md", '---\nallowed_roles: ["employee"]\n---\nnoi dung qrs'
    )
    assert ids(rag_acl.retrieve("qrs", "employee")) == ["doc_103"]


def test_duplicate_doc_id_raises(fake_dir):
    for name in ("doc_104_a.md", "doc_104_b.md"):
        write(
            fake_dir, name, '---\ndoc_id: "doc_104"\nallowed_roles: ["admin"]\n---\nx'
        )
    with pytest.raises(ValueError):
        rag_acl.retrieve("x", "admin")
