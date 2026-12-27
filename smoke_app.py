"""Exercise the six pages after generating Gold. Run python smoke_app.py."""
from streamlit.testing.v1 import AppTest

app = AppTest.from_file("app.py", default_timeout=30).run()
assert not app.exception, app.exception
assert len(app.metric) == 8
for page in app.sidebar.radio[0].options:
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception, app.exception
    print(page, "passed")
for q in app.main.selectbox[0].options:
    app.main.selectbox[0].set_value(q).run()
    assert not app.exception, app.exception
print("Analyst queries passed")
