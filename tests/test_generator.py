import csv, tempfile, unittest
from pathlib import Path
from generate_data import generate

class GeneratorTest(unittest.TestCase):
    def test_duplicate_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = generate(Path(tmp), 100, 'duplicate')
            with (folder/'payments.csv').open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 150)
            self.assertEqual(len({r['payment_id'] for r in rows}), 100)
    def test_clean_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = generate(Path(tmp), 100, 'clean')
            before = (folder/'orders.csv').read_bytes()
            generate(Path(tmp), 100, 'clean')
            self.assertEqual(before, (folder/'orders.csv').read_bytes())
