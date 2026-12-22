"""G12 V2: the version summary PDF (G12-8)."""

from agents.da_version_summary import summary_pdf
from db_table_functions.db_tbl_da_rulebook import save_new_version
from tests.test_da_admin_history import ADMIN, with_rounds


def test_pdf_has_summary_first_and_detail_after(make_settings, seed_rulebook, published_rulebook):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    save_new_version(settings.db_path, with_rounds(seed_rulebook, 4), 1, ADMIN, "Rounds four")

    data, name = summary_pdf(settings.db_path, 2)

    assert name == "rulebook-v2-summary.pdf"
    assert data.startswith(b"%PDF")
    assert summary_pdf(settings.db_path, 99) is None
    text = data.decode("latin-1")
    # The PDF writer keeps text in plain strings, so the order of the words is the page order.
    assert text.index("Build and test: 1 changed") < text.index("Detail")
    assert "Max fix rounds" in text.split("Detail")[1]
