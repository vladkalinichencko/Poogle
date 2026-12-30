import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


WORKER_PATH = (
    Path(__file__).resolve().parent.parent
    / "Sources"
    / "Poogle"
    / "Resources"
    / "embedding_worker.py"
)


class FakeDocument:
    def __init__(self, page_count=0, error=None):
        self.page_count = page_count
        self.metadata = {}
        self.entered = False
        self.exited = False
        self._error = error

    def __enter__(self):
        self.entered = True
        return self

    def __exit__(self, exc_type, exc, tb):
        self.exited = True
        return False

    def __iter__(self):
        if self._error is not None:
            raise self._error
        return iter([])

    def __getitem__(self, index):
        raise AssertionError(f"Unexpected page access: {index}")


def load_worker(fake_fitz):
    fake_mx = types.ModuleType("mlx.core")
    fake_mlx = types.ModuleType("mlx")
    fake_mlx.core = fake_mx

    fake_mlx_embeddings = types.ModuleType("mlx_embeddings")
    fake_mlx_embeddings.generate = mock.Mock()
    fake_mlx_embeddings.load = mock.Mock()

    fake_mlx_lm = types.ModuleType("mlx_lm")
    fake_mlx_lm.load = mock.Mock()

    modules = {
        "fitz": fake_fitz,
        "mlx": fake_mlx,
        "mlx.core": fake_mx,
        "mlx_embeddings": fake_mlx_embeddings,
        "mlx_lm": fake_mlx_lm,
    }
    spec = importlib.util.spec_from_file_location("embedding_worker", WORKER_PATH)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, modules):
        spec.loader.exec_module(module)
    return module


def make_fake_fitz(document):
    fake_fitz = types.ModuleType("fitz")
    fake_fitz.TOOLS = types.SimpleNamespace(
        mupdf_display_errors=lambda _flag: None,
        mupdf_display_warnings=lambda _flag: None,
    )
    fake_fitz.open = mock.Mock(return_value=document)
    return fake_fitz


class EmbeddingWorkerEmptyPDFTests(unittest.TestCase):
    def test_extract_pdf_handles_zero_page_pdf_and_closes_document(self):
        doc = FakeDocument(page_count=0)
        worker = load_worker(make_fake_fitz(doc))

        result = worker.extract_pdf("/tmp/empty_paper.pdf")

        self.assertEqual(
            result,
            {"title": "empty paper", "abstract": "", "body": ""},
        )
        self.assertTrue(doc.entered)
        self.assertTrue(doc.exited)

    def test_extract_title_handles_zero_page_pdf_and_closes_document(self):
        doc = FakeDocument(page_count=0)
        worker = load_worker(make_fake_fitz(doc))

        result = worker.extract_title("/tmp/empty_paper.pdf")

        self.assertEqual(result, "empty paper")
        self.assertTrue(doc.entered)
        self.assertTrue(doc.exited)

    def test_extract_pdf_closes_document_on_error(self):
        doc = FakeDocument(page_count=1, error=RuntimeError("corrupt page"))
        worker = load_worker(make_fake_fitz(doc))

        with self.assertRaisesRegex(RuntimeError, "corrupt page"):
            worker.extract_pdf("/tmp/broken_paper.pdf")

        self.assertTrue(doc.entered)
        self.assertTrue(doc.exited)


if __name__ == "__main__":
    unittest.main()
