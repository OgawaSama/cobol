# Handlers de ARQUIVOS e TEXTO. Dona: Parte 3.
#
# Nós a implementar, cada um com @handles(...):
#   Open, Close, Read, Write, Inspect
#
# Convenções:
#   OPEN INPUT a EXTEND b -> cob_open(&FILE_A, COB_OPEN_INPUT); ...
#   READ a INTO x AT END s1 NOT AT END s2 ->
#       if (cob_read(&FILE_A)) { cob_move(<registro>, x); s2 }
#       else { s1 }
#     (sem AT END: só o if). Comandos aninhados: emit_statements(ctx, lista)
#   WRITE reg [FROM x] -> [cob_move(x, reg);] cob_write(&FILE_A, reg);
#       O arquivo do registro vem de ctx.annotated.files (FileInfo.records).
#   INSPECT t TALLYING c FOR ALL p ->
#       cob_inspect_tally(t, COB_TALLY_ALL, p, c);
#
# Os objetos cob_file (FILE_<NOME>) são declarados por codegen/program.py.

from parser import ast  # noqa: F401
from .registry import handles  # noqa: F401
