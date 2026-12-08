# Gerador de C. Cada programa COBOL vira um .c que usa runtime/cobrt.h.
#
# A convenção do C gerado está em tests/golden/calcmd01.c e no PLANO.md
# (seção 4). Entrada: semantics.AnnotatedProgram. Saída: texto C.
#
# Organização (um dono por arquivo, para ninguém editar o do outro):
#   context.py          Context (saída, literais) e CodegenError   (comum)
#   registry.py         @handles e emit_statements                 (comum)
#   expressions.py      operandos, expressões, condições           (Parte 1)
#   data_statements.py  MOVE, ADD, COMPUTE, DISPLAY, ...           (Parte 1)
#   program.py          esqueleto: memória, campos, main           (Parte 2)
#   flow.py             IF, PERFORM, EVALUATE, GO TO, CALL, ...    (Parte 2)
#   file_statements.py  OPEN, READ, WRITE, INSPECT                 (Parte 3)
#   driver.py           chama o gcc                                (pronto)

from . import data_statements, file_statements, flow  # noqa: F401 (registro)
from .context import CodegenError, Context
from .driver import CompileError, compile_c
from .program import generate_c
from .registry import emit_statement, emit_statements, handles

__all__ = ["generate_c", "compile_c", "CompileError", "CodegenError",
           "Context", "handles", "emit_statement", "emit_statements"]
