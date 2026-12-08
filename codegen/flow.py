# Handlers de FLUXO DE CONTROLE e do esqueleto do programa. Dona: Parte 2.
#
# Nós a implementar, cada um com @handles(...):
#   If, Evaluate, Perform, GoTo, Exit, Continue, StopRun, Goback, Call
#
# Convenções (ver tests/golden/calcmd01.c):
#   PERFORM sec     ->  sec_<NOME>();           (parágrafo: par_<NOME>())
#   PERFORM ... UNTIL c   ->  while (!(c)) { corpo }
#   PERFORM VARYING v FROM a BY b UNTIL c  ->  inicializa v, depois o laço
#                       com o incremento no fim de cada volta
#   GO TO par       ->  goto par_<NOME>;        (mesma section) ou, se o
#                       alvo é outra section, chamada + return
#   STOP RUN        ->  cob_stop_run();
#   GOBACK          ->  return cob_get_return_code();  (subprograma)
#   CALL 'X' USING a b -> cob_call("X", n, (cob_field *[]){a, b});
#
# Condições vêm de codegen/expressions.py (cond_expr, when_condition).

from parser import ast  # noqa: F401
from .registry import handles  # noqa: F401
