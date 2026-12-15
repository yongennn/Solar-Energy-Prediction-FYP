"""Regression checks for the existing nested dashboard's source resolution."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import engine


class ProjectPathTests(unittest.TestCase):
    def test_root_contains_final_pipelines(self):
        for name in ('energy_inference.py', 'solar_weather_pipeline.py',
                     'household_demand_pipeline.py', 'energy_analysis_pipeline.py'):
            self.assertTrue((engine.FYP_ROOT / name).is_file(), name)
        self.assertEqual(Path(engine.inference.__file__).resolve(),
                         engine.FYP_ROOT / 'energy_inference.py')

    def test_import_from_unrelated_working_directory(self):
        code = ('import sys; sys.path.insert(0, ' + repr(str(ROOT)) + '); '
                'from backend import engine; '
                'assert engine.FYP_ROOT.is_dir(); '
                'assert engine.inference.__file__; print("OK")')
        result = subprocess.run([sys.executable, '-B', '-c', code],
                                cwd=tempfile.gettempdir(), capture_output=True,
                                text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_assets_and_exact_model_files_exist(self):
        self.assertTrue((ROOT / 'assets' / 'dashboard.css').is_file())
        self.assertEqual(len(engine.model_revision()), 7)  # 2 manifests + 5 models
        self.assertTrue((engine.FYP_ROOT / engine.PROFILE).is_file())


if __name__ == '__main__':
    unittest.main(verbosity=2)
