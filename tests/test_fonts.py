"""The owner's fonts (0.9.1): Bebas Neue for PR7-H's own words, Inter wherever case means something (Bebas Neue has
no lowercase): file names, what you type, every list's rows, plots and paths."""
from PySide6.QtGui import QFontDatabase


def family(w):
    return w.font().family()


def test_bebas_for_the_app_inter_where_case_matters(window, qapp, folder):
    assert {"Inter", "Bebas Neue"} <= set(QFontDatabase.families())                 # both bundled and loaded
    window.open_paths([str(folder)])
    window.add_method("replace")
    qapp.processEvents()
    for w in (window.start_btn, window.add_method_btn, window.count_label, window.recursive, window.mode,
              window.output_label, window.editor.title, window.section_buttons["movies"],
              window.table.horizontalHeader()):
        assert family(w) == "Bebas Neue", w
    for w in (window.table, window.method_list, window.filter, window.output, window.editor.inputs["find"]):
        assert family(w) == "Inter", w
    assert window.table.font().letterSpacing() == 0                                  # names keep Inter's spacing
    window.show_section("movies")
    page = window.movies
    assert family(page.d_plot) == "Inter" and family(page.d_path) == "Inter" and family(page.d_title) == "Bebas Neue"
