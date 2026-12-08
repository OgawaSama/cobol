# Handlers dos comandos de DADOS. Dona: Parte 1.
#
# Nós a implementar (veja parser/ast.py), cada um com @handles(...):
#   Move, Add, Subtract, Compute, Initialize, Display, Accept
#
# Convenções (ver tests/golden/calcmd01.c):
#   DISPLAY a b  ->  cob_display_field(a); cob_display_field(b);
#                    cob_display_newline();     (sem o newline se
#                    no_advancing). Numérico literal em DISPLAY precisa de
#                    um cob_field temporário ou de cob_move_num.
#   COMPUTE x = e ->  (void)cob_store(<num_expr(e)>, <field_ptr(x)>);
#                    (um store por destino)
#   MOVE lit TO x ->  cob_move(&L_n, x)  |  cob_move_num(COB_NUM(..), x)
#                    |  cob_move_fig(COB_FIG_..., x)   (um por destino)
#   INITIALIZE    ->  expandir o grupo em itens elementares (sem FILLER):
#                    alfanumérico -> espaços, numérico -> zeros, ou o valor
#                    de REPLACING.
#
# Use as funções de codegen/expressions.py e emita com ctx.emit(...).

from parser import ast  # noqa: F401
from .registry import handles  # noqa: F401
