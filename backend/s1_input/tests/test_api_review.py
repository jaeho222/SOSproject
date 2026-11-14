import asyncio
import importlib
import sys
import threading
import time
import types
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from starlette.datastructures import UploadFile


# Keep this API-focused test independent of the optional OCR/model stack.
preprocess_module = types.ModuleType("backend.s2_preprocess")
preprocess_module.preprocess = lambda *_args, **_kwargs: {}
sys.modules.setdefault("backend.s2_preprocess", preprocess_module)
api = importlib.import_module("backend.s1_input.api")


class UploadConcurrencyTest(unittest.IsolatedAsyncioTestCase):
    async def test_preprocessing_runs_off_event_loop_and_upload_is_cleaned_up(self):
        with TemporaryDirectory() as temp_dir:
            storage_dir = Path(temp_dir)
            api._storage_dir = lambda: storage_dir
            event_loop_thread = threading.get_ident()
            preprocess_threads = []
            uploaded_paths = []

            def slow_preprocess(path, output_root):
                uploaded_paths.append(path)
                preprocess_threads.append(threading.get_ident())
                time.sleep(0.15)
                return {"output_root": str(output_root)}

            api.preprocess = slow_preprocess
            upload = UploadFile(filename="sample.png", file=BytesIO(b"image"))
            probe_ran = asyncio.Event()

            async def event_loop_probe():
                await asyncio.sleep(0.01)
                probe_ran.set()

            result, _ = await asyncio.gather(
                api.upload_document(upload), event_loop_probe()
            )

            self.assertEqual(result, {"output_root": str(storage_dir)})
            self.assertTrue(probe_ran.is_set())
            self.assertNotEqual(preprocess_threads[0], event_loop_thread)
            self.assertFalse(uploaded_paths[0].exists())
            self.assertTrue(upload.file.closed)


if __name__ == "__main__":
    unittest.main()
