# Compara a saída dos programas em tests/golden/*.cbl com a do GnuCOBOL
# (os .out foram gerados com `cobc -x -fixed` 3.1.2 e conferidos).

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from codegen import compile_c, generate_c
from lexer.lexer import lexer
from parser import parse
from semantics import analyze

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


@unittest.skipUnless(shutil.which("gcc"), "gcc não encontrado")
class DisplayGoldenTestCase(unittest.TestCase):

  def run_golden(self, name: str) -> None:
    source = (GOLDEN_DIR / f"{name}.cbl").read_text(encoding="utf-8")
    code = generate_c(analyze(parse(lexer(source))))
    with tempfile.TemporaryDirectory() as directory:
      executable = Path(directory) / name
      compile_c(code, executable)
      result = subprocess.run([str(executable)], capture_output=True,
                              text=True, timeout=10)
    expected = (GOLDEN_DIR / f"{name}.out").read_text(encoding="utf-8")
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertEqual(result.stdout, expected)

  def test_display_numeric(self):
    # V (ponto decimal), sinal, COMP, literais
    self.run_golden("display_numeric")

  def test_display_edited(self):
    # Z, *, 9, CR/DB, +/-, B, /, $ com DECIMAL-POINT IS COMMA
    self.run_golden("display_edited")

  def test_feat_arith(self):
    self.run_golden("feat_arith")

  def test_feat_comma(self):
    self.run_golden("feat_comma")

  def test_feat_data(self):
    self.run_golden("feat_data")

  def test_feat_flow(self):
    self.run_golden("feat_flow")

  def test_feat_text(self):
    self.run_golden("feat_text")


if __name__ == "__main__":
  unittest.main()
