"""
e-CALLISTO FITS Analyzer
Version 3.3.1
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""


import pytest

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from src.ui.widgets.matplotlib_widget import MplCanvas
from src.ui.common.mpl_style import apply_origin_style, style_axes
apply_origin_style()


def test_mpl_canvas_is_figure_canvas_subclass():
    assert issubclass(MplCanvas, FigureCanvas)


def test_graphs_draw_the_sun_sign_in_any_interface_font(recwarn):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    figure = Figure()
    figure.supylabel("Height (R☉)")
    FigureCanvasAgg(figure).draw()
    assert not [w for w in recwarn if "missing from" in str(w.message)]
