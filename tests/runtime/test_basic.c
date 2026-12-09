/* Teste do runtime de dados. Sai com 0 se tudo passar. */
#include <assert.h>
#include <string.h>

#include "cobrt.h"

static uint8_t buf[64];

static cob_field num_field(int offset, int digits, int scale, int is_signed) {
  cob_field f = {buf + offset, (size_t)digits, COB_NUMERIC, digits, scale,
                 is_signed, NULL};
  return f;
}

static cob_field alnum_field(int offset, int size) {
  cob_field f = {buf + offset, (size_t)size, COB_ALNUM, 0, 0, 0, NULL};
  return f;
}

static int equals(const cob_field *f, const char *text) {
  return strlen(text) == f->size && memcmp(f->data, text, f->size) == 0;
}

int main(void) {
  cob_init(1);
  cob_field price = num_field(0, 8, 2, 0);     /* PIC 9(06)V99 */
  cob_field count = num_field(8, 2, 0, 0);     /* PIC 9(02) */
  cob_field delta = num_field(10, 4, 0, 1);    /* PIC S9(4) */
  cob_field name = alnum_field(20, 6);         /* PIC X(6) */

  /* MOVE numerico e arredondamento para baixo */
  cob_move_num(COB_NUM(1250, 2), &price);
  assert(equals(&price, "00001250"));
  cob_move_num(COB_NUM(7, 0), &count);
  assert(equals(&count, "07"));

  /* Aritmetica: 12,50 * 7 = 87,50 e trunca para o destino */
  cob_store(cob_mul(cob_num_from_field(&price), cob_num_from_field(&count)),
            &price);
  assert(equals(&price, "00008750"));

  /* Divisao trunca; divisao por zero nao altera o destino */
  cob_store(cob_div(COB_NUM(10, 0), COB_NUM(3, 0)), &price);
  assert(equals(&price, "00000333"));
  assert(cob_store(cob_div(COB_NUM(1, 0), COB_NUM(0, 0)), &price) == 1);
  assert(equals(&price, "00000333"));

  /* Estouro trunca os digitos altos; sem sinal guarda o absoluto */
  cob_move_num(COB_NUM(123, 0), &count);
  assert(equals(&count, "23"));
  cob_move_num(COB_NUM(-5, 0), &count);
  assert(equals(&count, "05"));

  /* Com sinal: overpunch e leitura de volta */
  cob_move_num(COB_NUM(-12, 0), &delta);
  assert(cob_num_from_field(&delta).value == -12);
  assert(cob_cmp_num(&delta, COB_NUM(0, 0)) < 0);

  /* MOVE alfanumerico: completa com espacos, trunca a direita */
  cob_field text = COB_LIT("AB");
  cob_move(&text, &name);
  assert(equals(&name, "AB    "));
  cob_field longer = COB_LIT("ABCDEFGH");
  cob_move(&longer, &name);
  assert(equals(&name, "ABCDEF"));

  /* MOVE alfanumerico para numerico (e ACCEPT): virgula decimal */
  cob_field typed = COB_LIT("20,50");
  cob_move(&typed, &price);
  assert(equals(&price, "00002050"));

  /* Comparacoes */
  cob_field ab = COB_LIT("AB");
  cob_move(&ab, &name);
  assert(cob_cmp(&name, &ab) == 0);          /* espacos a direita ignorados */
  cob_move_fig(COB_FIG_SPACE, &name);
  assert(cob_cmp_fig(&name, COB_FIG_SPACE) == 0);
  cob_move_fig(COB_FIG_ZERO, &count);
  assert(cob_cmp_fig(&count, COB_FIG_ZERO) == 0);
  assert(cob_is_numeric(&count));
  assert(!cob_is_numeric(&name));

  /* Subscrito e referencia modificada */
  cob_field table = alnum_field(30, 6);        /* 3 ocorrencias de 2 bytes */
  memcpy(buf + 30, "AABBCC", 6);
  cob_field element = alnum_field(30, 2);
  cob_field second = cob_subscript(&element, 2, 2);
  assert(equals(&second, "BB"));
  cob_field part = cob_refmod(&table, 3, 2);
  assert(equals(&part, "BB"));

  /* Numeric-edited output follows DECIMAL-POINT IS COMMA. */
  uint8_t edited_data[6];
  cob_field edited = {edited_data, sizeof edited_data, COB_NUMERIC_EDITED,
                      5, 2, 0, "ZZZ,ZZ"};
  cob_edit(COB_NUM(12345, 2), &edited);
  assert(equals(&edited, "123,45"));

  /* INSPECT tallying and FUNCTION REVERSE. */
  cob_field inspect_target = COB_LIT("A@@B@ ");
  cob_field at = COB_LIT("@");
  cob_field tally = num_field(40, 3, 0, 0);
  cob_move_fig(COB_FIG_ZERO, &tally);
  cob_inspect_tally(&inspect_target, COB_TALLY_ALL, &at, &tally);
  assert(cob_num_from_field(&tally).value == 3);
  cob_field leading_target = COB_LIT("@@@A");
  cob_move_fig(COB_FIG_ZERO, &tally);
  cob_inspect_tally(&leading_target, COB_TALLY_LEADING, &at, &tally);
  assert(cob_num_from_field(&tally).value == 3);
  cob_field reversed_source = COB_LIT("ABCD");
  cob_field reversed = cob_func_reverse(&reversed_source);
  assert(equals(&reversed, "DCBA"));

  /* LINE SEQUENTIAL writes trimmed records and reads them padded. */
  uint8_t record_data[6] = {'A', 'B', ' ', ' ', ' ', ' '};
  cob_field record = {record_data, sizeof record_data, COB_ALNUM,
                      0, 0, 0, NULL};
  cob_file file = {"TEST", "runtime-test.dat", &record, NULL, NULL, 0, 0};
  cob_open(&file, COB_OPEN_OUTPUT);
  cob_write(&file, &record);
  cob_close(&file);
  cob_open(&file, COB_OPEN_INPUT);
  assert(cob_read(&file) == 1);
  assert(equals(&record, "AB    "));
  assert(cob_read(&file) == 0);
  cob_close(&file);
  assert(remove("runtime-test.dat") == 0);

  /* RETURN-CODE comeca em zero */
  assert(cob_get_return_code() == 0);
  return 0;
}
