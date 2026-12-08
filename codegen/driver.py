# Driver do gcc: compila o C gerado junto com o runtime.

import subprocess
import tempfile
from pathlib import Path

RUNTIME_DIR = Path(__file__).resolve().parent.parent / "runtime"

# -Wno-unused-label: o gerador emite um label por parágrafo, mesmo que
# nenhum GO TO aponte para ele.
GCC_FLAGS = ["-std=gnu11", "-O1", "-Wall", "-Wextra", "-Wno-unused-label"]


class CompileError(Exception):
  pass


def compile_c(c_source: str, output: Path,
              extra_sources: list[Path] | None = None) -> None:
  # Compila c_source + runtime/cobrt.c (+ módulos extras, como o stub do
  # PROGDATA) no executável "output".
  with tempfile.TemporaryDirectory() as directory:
    source_path = Path(directory) / "program.c"
    source_path.write_text(c_source, encoding="utf-8")
    command = ["gcc", *GCC_FLAGS, f"-I{RUNTIME_DIR}", str(source_path),
               *(str(p) for p in extra_sources or []),
               str(RUNTIME_DIR / "cobrt.c"), "-o", str(output)]
    try:
      result = subprocess.run(command, capture_output=True, text=True)
    except FileNotFoundError as error:
      raise CompileError("gcc não encontrado") from error
    if result.returncode != 0:
      raise CompileError(f"gcc falhou:\n{result.stderr}")
