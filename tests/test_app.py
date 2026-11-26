import pathlib

import pytest
from streamlit.testing.v1 import AppTest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(page):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
    at.run()
    if page:
        at.switch_page(page).run()
    assert not at.exception, at.exception
    return at


@pytest.mark.parametrize("page", [None, "views/coronado.py", "views/national.py", "views/method.py"])
def test_pages_render(page):
    run(page)


def press(at, label):
    next(b for b in at.button if b.label == label).click().run()


def test_buttons_and_controls():
    at = run(None)
    press(at, "Compare site counts")
    assert not at.exception and len(at.dataframe) == 2
    at.sidebar.selectbox[0].select("Alaska").run()
    assert not at.exception
    at = run("views/coronado.py")
    press(at, "Run N = 1 to 12")
    assert not at.exception and len(at.dataframe) == 2
    at.sidebar.slider[0].set_value(1)
    at.sidebar.button[0].click().run()
    assert not at.exception and len(at.error) == 1
