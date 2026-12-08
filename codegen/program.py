# Esqueleto do programa C. Dona: Parte 2.
#
# generate_c() monta o arquivo inteiro seguindo tests/golden/calcmd01.c:
#   1. #include "cobrt.h"
#   2. uma área de memória por annotated.area_sizes
#      (static uint8_t mem_working[N]; mem_linkage; mem_file_<FD>)
#   3. um cob_field estático por item (DataItemInfo.c_name), apontando
#      para a área + offset; os literais (ctx.literal_declarations())
#      entram DEPOIS de gerar o procedimento, pois só aí são conhecidos
#   4. objetos cob_file (FileInfo.c_name) para cada FD
#   5. protótipos e funções das sections/parágrafos
#   6. init_storage(): VALUE ou zeros/espaços por item elementar
#   7. main(): cob_init(decimal_comma), init_storage, as sections em ordem,
#      cob_stop_run. Subprograma (using não vazio): função
#      int prog(cob_field **args) que aponta os campos da LINKAGE para
#      args[i]->data, e o main só registra com cob_register.

from semantics import AnnotatedProgram


def generate_c(annotated: AnnotatedProgram) -> str:
  # [TODO] Parte 2
  raise NotImplementedError("geração de C ainda não implementada")
