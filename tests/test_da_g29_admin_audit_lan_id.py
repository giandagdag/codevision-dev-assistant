from agents.da_admin_audit import add_admin_event, read_admin_events


def test_lan_id_is_saved_only_when_given(tmp_path):
    add_admin_event("old_kind", "someone", "text", tmp_path)
    add_admin_event("new_kind", "Ann Admin", "text", tmp_path, lan_id="ADM001")

    old, new = read_admin_events(tmp_path)

    assert set(old) == {"kind", "who", "text", "at"}
    assert new["lan_id"] == "ADM001" and new["who"] == "Ann Admin"
