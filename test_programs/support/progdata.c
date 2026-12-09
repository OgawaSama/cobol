#include "cobrt.h"

#include <string.h>

static int progdata(cob_field **args) {
  if (!args || !args[0]) return 1;

  cob_field ano = cob_refmod(args[0], 1, 4);
  cob_field mes = cob_refmod(args[0], 5, 2);
  cob_field dia = cob_refmod(args[0], 7, 2);
  cob_move_num(COB_NUM(2026, 0), &ano);
  cob_move_num(COB_NUM(12, 0), &mes);
  cob_move_num(COB_NUM(8, 0), &dia);
  return 0;
}

__attribute__((constructor))
static void register_progdata(void) {
  cob_register("PROGDATA", progdata);
}
