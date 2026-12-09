import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from codegen import compile_c

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = ROOT / "tests" / "golden"
HAS_GCC = shutil.which("gcc") is not None


@unittest.skipUnless(HAS_GCC, "gcc não encontrado")
class RuntimeTestCase(unittest.TestCase):

  def test_runtime_data_operations(self):
    with tempfile.TemporaryDirectory() as directory:
      executable = Path(directory) / "test_basic"
      test_source = ROOT / "tests" / "runtime" / "test_basic.c"
      # O driver compila "program.c" + runtime; aqui o teste é o programa
      compile_c(test_source.read_text(encoding="utf-8"), executable)
      result = subprocess.run([str(executable)], capture_output=True,
                              text=True, cwd=directory)
    self.assertEqual(result.returncode, 0, result.stderr)

  def test_golden_calcmd01(self):
    # O C escrito à mão deve compilar pelo driver e produzir a saída salva
    with tempfile.TemporaryDirectory() as directory:
      executable = Path(directory) / "calcmd01"
      source = (GOLDEN_DIR / "calcmd01.c").read_text(encoding="utf-8")
      compile_c(source, executable)
      result = subprocess.run(
        [str(executable)], text=True, capture_output=True,
        input=(GOLDEN_DIR / "calcmd01.stdin").read_text(encoding="utf-8"))
    expected = (GOLDEN_DIR / "calcmd01.out").read_text(encoding="utf-8")
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, expected)


if __name__ == "__main__":
  unittest.main()
