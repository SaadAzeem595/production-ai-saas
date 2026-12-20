import pytest
from PIL import Image

from evaluation.baseline_source import offline_source


@pytest.fixture(scope="module")
def source_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("v1-source")


@pytest.fixture(scope="module")
def v1(source_dir):
    with offline_source(source_dir) as import_v1:
        # Gradio resolves these four paths at import. Use synthetic stand-ins
        # without copying the repository's example images into the test run.
        examples = source_dir / "examples"
        examples.mkdir()
        for index in range(1, 5):
            Image.new("RGB", (24, 24), "orange").save(examples / f"food-{index}.jpg")
        yield import_v1


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "synthetic.png"
    Image.new("RGB", (1600, 800), "red").save(path)
    return path


@pytest.fixture
def credits(v1, tmp_path, monkeypatch):
    credits = v1("credits_manager")
    monkeypatch.setattr(credits, "DB_FILE", str(tmp_path / "synthetic-credits.json"))
    return credits


@pytest.fixture
def application(v1, credits, monkeypatch):
    app = v1("app")
    monkeypatch.setattr(app, "_stripe_sessions_cache", {"data": None, "time": 0})
    return app
