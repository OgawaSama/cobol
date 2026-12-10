/*
 * cobrt.c - implementacao do runtime COBOL.
 *
 * Estado: versao inicial funcional, escrita no Dia 0 para que o C gerado
 * (e tests/golden/calcmd01.c) ja compile e rode. Funciona: move,
 * comparacao, aritmetica, DISPLAY/ACCEPT, subscritos, CALL.
 * Implementacao da Parte 3 concluida: edicao numerica, arquivos LINE
 * SEQUENTIAL, INSPECT e FUNCTION REVERSE.
 */
#include "cobrt.h"

#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int g_decimal_comma = 0;

static uint8_t return_code_data[4] = {'0', '0', '0', '0'};
cob_field cob_return_code = {return_code_data, 4, COB_NUMERIC, 4, 0, 1, NULL};

/* ------------------------------------------------------------------ */
/* utilitarios                                                         */
/* ------------------------------------------------------------------ */

void cob_runtime_error(const char *format, ...) {
  va_list args;
  fflush(stdout);
  fprintf(stderr, "cobrt: error: ");
  va_start(args, format);
  vfprintf(stderr, format, args);
  va_end(args);
  fprintf(stderr, "\n");
  exit(1);
}

static cob_int pow10_int(int n) {
  cob_int result = 1;
  while (n-- > 0) result *= 10;
  return result;
}

static int sign_of(cob_int v) { return (v > 0) - (v < 0); }

/* ------------------------------------------------------------------ */
/* inicializacao                                                       */
/* ------------------------------------------------------------------ */

void cob_init(int decimal_comma) {
  g_decimal_comma = decimal_comma;
  setvbuf(stdout, NULL, _IOFBF, 1 << 16);
}

int cob_get_return_code(void) {
  return (int)cob_num_to_int(cob_num_from_field(&cob_return_code));
}

void cob_stop_run(void) {
  fflush(stdout);
  exit(cob_get_return_code() & 0xFF);
}

/* ------------------------------------------------------------------ */
/* enderecamento                                                       */
/* ------------------------------------------------------------------ */

cob_field cob_subscript(const cob_field *f, cob_int index, size_t stride) {
  cob_field result = *f;
  /* Sem checagem de limite, como o GnuCOBOL sem -debug */
  result.data += (ptrdiff_t)(index - 1) * (ptrdiff_t)stride;
  return result;
}

cob_field cob_refmod(const cob_field *f, cob_int start, cob_int length) {
  cob_field result = *f;
  size_t offset = start > 0 ? (size_t)(start - 1) : 0;
  if (offset > f->size) offset = f->size;
  result.data += offset;
  result.size = (length < 0 || offset + (size_t)length > f->size)
                    ? f->size - offset : (size_t)length;
  result.category = COB_ALNUM;   /* ref-mod e sempre alfanumerica */
  result.digits = result.scale = result.is_signed = 0;
  result.edit_mask = NULL;
  return result;
}

/* ------------------------------------------------------------------ */
/* numeros                                                             */
/* ------------------------------------------------------------------ */

/* Le um numero de texto livre: [espacos][sinal]digitos[,digitos] */
static cob_num parse_text(const uint8_t *text, size_t size) {
  cob_num n = COB_NUM(0, 0);
  char decimal = g_decimal_comma ? ',' : '.';
  size_t i = 0;
  int negative = 0, seen_point = 0;

  while (i < size && text[i] == ' ') i++;
  if (i < size && (text[i] == '+' || text[i] == '-')) {
    negative = text[i] == '-';
    i++;
  }
  for (; i < size; i++) {
    if (text[i] >= '0' && text[i] <= '9') {
      n.value = n.value * 10 + (text[i] - '0');
      if (seen_point) n.scale++;
    } else if (text[i] == decimal && !seen_point) {
      seen_point = 1;
    } else {
      break;
    }
  }
  if (negative) n.value = -n.value;
  return n;
}

cob_num cob_num_from_field(const cob_field *f) {
  cob_num n = COB_NUM(0, 0);
  if (f->category != COB_NUMERIC) {
    return parse_text(f->data, f->size);
  }
  int negative = 0;
  for (size_t i = 0; i < f->size; i++) {
    uint8_t c = f->data[i];
    int digit = 0;
    if (c >= '0' && c <= '9') {
      digit = c - '0';
    } else if (f->is_signed && i == f->size - 1 && c >= 'p' && c <= 'y') {
      digit = c - 'p';
      negative = 1;
    }
    n.value = n.value * 10 + digit;
  }
  n.scale = f->scale;
  if (negative) n.value = -n.value;
  return n;
}

cob_int cob_num_to_int(cob_num n) {
  return n.value / pow10_int(n.scale);
}

/* Reescala v para a escala dada (trunca em direcao a zero) */
static cob_int rescale(cob_num v, int scale) {
  if (v.scale > scale) return v.value / pow10_int(v.scale - scale);
  return v.value * pow10_int(scale - v.scale);
}

cob_num cob_add(cob_num a, cob_num b) {
  int scale = a.scale > b.scale ? a.scale : b.scale;
  cob_num r = COB_NUM(rescale(a, scale) + rescale(b, scale), scale);
  r.error = a.error || b.error;
  return r;
}

cob_num cob_neg(cob_num a) {
  a.value = -a.value;
  return a;
}

cob_num cob_sub(cob_num a, cob_num b) { return cob_add(a, cob_neg(b)); }

cob_num cob_mul(cob_num a, cob_num b) {
  cob_num r = COB_NUM(a.value * b.value, a.scale + b.scale);
  r.error = a.error || b.error;
  return r;
}

#define COB_DIV_SCALE 18

cob_num cob_div(cob_num a, cob_num b) {
  cob_num r = COB_NUM(0, COB_DIV_SCALE);
  if (a.error || b.error || b.value == 0) {
    r.error = 1;
    return r;
  }
  /* a/10^sa / (b/10^sb) * 10^S  =  a * 10^(S + sb - sa) / b */
  int shift = COB_DIV_SCALE + b.scale - a.scale;
  if (shift >= 0) {
    r.value = a.value * pow10_int(shift) / b.value;
  } else {
    r.value = a.value / pow10_int(-shift) / b.value;
  }
  return r;
}

cob_num cob_pow(cob_num a, cob_num b) {
  /* So expoente inteiro nao negativo; o resto fica para depois */
  cob_int exponent = cob_num_to_int(b);
  cob_num r = COB_NUM(1, 0);
  if (exponent < 0) {
    r.error = 1;
    return r;
  }
  while (exponent-- > 0) r = cob_mul(r, a);
  return r;
}

int cob_store(cob_num v, cob_field *dst) {
  return cob_store_opt(v, dst, 0);
}

int cob_store_opt(cob_num v, cob_field *dst, int flags) {
  if (v.error) return 1;
  if (dst->category == COB_NUMERIC_EDITED) {
    cob_edit(v, dst);
    return 0;
  }
  if (dst->category != COB_NUMERIC) {
    cob_runtime_error("COMPUTE/ADD into a non-numeric field");
  }

  cob_int value = rescale(v, dst->scale);
  if ((flags & COB_STORE_ROUNDED) && v.scale > dst->scale) {
    /* meio para longe de zero: olha o primeiro digito descartado */
    cob_int divisor = pow10_int(v.scale - dst->scale);
    cob_int rest = v.value % divisor;
    if (rest < 0) rest = -rest;
    if (rest * 2 >= divisor) value += v.value < 0 ? -1 : 1;
  }
  int negative = value < 0;
  if (negative) value = -value;
  if ((flags & COB_STORE_SIZE_ERROR) && value >= pow10_int(dst->digits))
    return 1;                            /* SIZE ERROR: nao altera o destino */
  value %= pow10_int(dst->digits);       /* trunca digitos altos */

  for (size_t i = dst->size; i-- > 0;) {
    dst->data[i] = (uint8_t)('0' + (int)(value % 10));
    value /= 10;
  }
  /* Sem sinal guarda o valor absoluto; com sinal usa overpunch */
  if (dst->is_signed && negative && dst->size > 0) {
    dst->data[dst->size - 1] += 0x40;
  }
  return 0;
}

void cob_edit(cob_num v, cob_field *dst) {
  const char *mask = dst->edit_mask;
  if (!mask) {
    memset(dst->data, ' ', dst->size);
    return;
  }

  cob_int value = v.error ? 0 : v.value;
  int negative = value < 0;
  if (negative) value = -value;
  value = rescale(COB_NUM(value, v.scale), dst->scale);
  value %= pow10_int(dst->digits);

  char digits[128];
  if (dst->digits >= (int)sizeof(digits)) {
    cob_runtime_error("numeric edited field has too many digits");
  }
  for (int i = dst->digits - 1; i >= 0; i--) {
    digits[i] = (char)('0' + (int)(value % 10));
    value /= 10;
  }

  char point = g_decimal_comma ? ',' : '.';
  char separator = g_decimal_comma ? '.' : ',';
  int decimal_seen = 0;
  int integer_digits = dst->digits - dst->scale;
  int seen_integer = 0;   /* ja saiu um digito significativo? */
  int integer_index = 0;
  int fraction_index = integer_digits;

  size_t output_size = dst->size;
  memset(dst->data, ' ', output_size);
  size_t out = 0;

  for (size_t i = 0; i < strlen(mask) && out < output_size;) {
    const char *m = mask + i;
    if (strncmp(m, "CR", 2) == 0) {
      dst->data[out++] = negative ? 'C' : ' ';
      if (out < output_size) dst->data[out++] = negative ? 'R' : ' ';
      i += 2;
    } else if (strncmp(m, "DB", 2) == 0) {
      dst->data[out++] = negative ? 'D' : ' ';
      if (out < output_size) dst->data[out++] = negative ? 'B' : ' ';
      i += 2;
    } else {
      char c = mask[i++];
      if (c == 'Z' || c == '9' || c == '*') {
        if (!decimal_seen) {
          if (integer_index < integer_digits) {
            char digit = digits[integer_index++];
            if (c == '9') {
              dst->data[out++] = digit;
              seen_integer = 1;
            } else if (c == '*') {
              if (!seen_integer && digit == '0')
                dst->data[out++] = '*';
              else {
                dst->data[out++] = digit;
                seen_integer = 1;
              }
            } else {
              if (!seen_integer && digit == '0')
                dst->data[out++] = ' ';
              else {
                dst->data[out++] = digit;
                seen_integer = 1;
              }
            }
          } else {
            decimal_seen = 1;
            if (fraction_index < dst->digits) {
              char digit = digits[fraction_index++];
              dst->data[out++] = digit;
            }
          }
        } else if (fraction_index < dst->digits) {
          char digit = digits[fraction_index++];
          if (c == '*')
            dst->data[out++] = digit;
          else
            dst->data[out++] = digit;
        }
      } else if (c == '.' || c == ',') {
        if (c == point) {
          decimal_seen = 1;
          dst->data[out++] = point;
        } else if (c == separator) {
          /* separador antes do primeiro digito significativo vira branco */
          dst->data[out++] = seen_integer ? separator
                                          : (strchr(mask, '*') ? '*' : ' ');
        } else {
          dst->data[out++] = c;
        }
      } else if (c == '+') {
        dst->data[out++] = negative ? '-' : '+';
      } else if (c == '-') {
        dst->data[out++] = negative ? '-' : ' ';
      } else if (c == '$') {
        dst->data[out++] = '$';
      } else if (c == 'B') {
        dst->data[out++] = ' ';
      } else if (c == '/') {
        dst->data[out++] = '/';
      } else if (c == '0') {
        dst->data[out++] = '0';
      } else {
        dst->data[out++] = c;
      }
    }
  }
}

/* ------------------------------------------------------------------ */
/* MOVE                                                                */
/* ------------------------------------------------------------------ */

static void fill(cob_field *dst, uint8_t byte) {
  memset(dst->data, byte, dst->size);
}

void cob_move_fig(int fig, cob_field *dst) {
  switch (fig) {
    case COB_FIG_ZERO:
      if (dst->category == COB_NUMERIC_EDITED) cob_edit(COB_NUM(0, 0), dst);
      else fill(dst, '0');
      break;
    case COB_FIG_SPACE:      fill(dst, ' ');  break;
    case COB_FIG_HIGH_VALUE: fill(dst, 0xFF); break;
    case COB_FIG_LOW_VALUE:  fill(dst, 0x00); break;
    case COB_FIG_QUOTE:      fill(dst, '"');  break;
  }
}

void cob_move_num(cob_num src, cob_field *dst) {
  if (dst->category == COB_NUMERIC || dst->category == COB_NUMERIC_EDITED) {
    cob_store(src, dst);
    return;
  }
  /* Para alfanumerico: parte inteira em texto, alinhada a esquerda */
  char text[64];
  int length = snprintf(text, sizeof text, "%lld",
                        (long long)cob_num_to_int(src));
  cob_field temp = {(uint8_t *)text, (size_t)length, COB_ALNUM, 0, 0, 0, NULL};
  cob_move(&temp, dst);
}

void cob_move(const cob_field *src, cob_field *dst) {
  int numeric_dst = dst->category == COB_NUMERIC ||
                    dst->category == COB_NUMERIC_EDITED;
  /* Grupo em qualquer lado: copia de bytes, como alfanumerico */
  if (numeric_dst && src->category != COB_GROUP &&
      src->category != COB_NUMERIC_EDITED) {
    cob_store(cob_num_from_field(src), dst);
    return;
  }
  size_t n = src->size < dst->size ? src->size : dst->size;
  memmove(dst->data, src->data, n);          /* a esquerda, trunca a direita */
  if (dst->size > n) memset(dst->data + n, ' ', dst->size - n);
}

/* ------------------------------------------------------------------ */
/* comparacao                                                          */
/* ------------------------------------------------------------------ */

int cob_cmp_nums(cob_num a, cob_num b) {
  int scale = a.scale > b.scale ? a.scale : b.scale;
  cob_int x = rescale(a, scale), y = rescale(b, scale);
  return (x > y) - (x < y);
}

int cob_cmp_num(const cob_field *a, cob_num b) {
  return cob_cmp_nums(cob_num_from_field(a), b);
}

int cob_cmp(const cob_field *a, const cob_field *b) {
  if (a->category == COB_NUMERIC && b->category == COB_NUMERIC) {
    return cob_cmp_nums(cob_num_from_field(a), cob_num_from_field(b));
  }
  /* Alfanumerico: o menor e completado com espacos */
  size_t common = a->size < b->size ? a->size : b->size;
  int c = memcmp(a->data, b->data, common);
  if (c != 0) return sign_of(c);
  for (size_t i = common; i < a->size; i++) {
    if (a->data[i] != ' ') return a->data[i] > ' ' ? 1 : -1;
  }
  for (size_t i = common; i < b->size; i++) {
    if (b->data[i] != ' ') return b->data[i] > ' ' ? -1 : 1;
  }
  return 0;
}

int cob_cmp_fig(const cob_field *a, int fig) {
  if (fig == COB_FIG_ZERO && a->category == COB_NUMERIC) {
    return cob_cmp_num(a, COB_NUM(0, 0));
  }
  uint8_t byte = ' ';
  switch (fig) {
    case COB_FIG_ZERO:       byte = '0';  break;
    case COB_FIG_SPACE:      byte = ' ';  break;
    case COB_FIG_HIGH_VALUE: byte = 0xFF; break;
    case COB_FIG_LOW_VALUE:  byte = 0x00; break;
    case COB_FIG_QUOTE:      byte = '"';  break;
  }
  for (size_t i = 0; i < a->size; i++) {
    if (a->data[i] != byte) return a->data[i] > byte ? 1 : -1;
  }
  return 0;
}

int cob_is_numeric(const cob_field *f) {
  if (f->size == 0) return 0;
  for (size_t i = 0; i < f->size; i++) {
    uint8_t c = f->data[i];
    int overpunch = f->is_signed && i == f->size - 1 && c >= 'p' && c <= 'y';
    if (!(c >= '0' && c <= '9') && !overpunch) return 0;
  }
  return 1;
}

int cob_is_alphabetic(const cob_field *f) {
  for (size_t i = 0; i < f->size; i++) {
    uint8_t c = f->data[i];
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == ' ')) {
      return 0;
    }
  }
  return f->size > 0;
}

/* ------------------------------------------------------------------ */
/* terminal                                                            */
/* ------------------------------------------------------------------ */

void cob_display_field(const cob_field *f) {
  if (f->category != COB_NUMERIC || f->size == 0) {
    /* Demais categorias: os bytes como estao */
    fwrite(f->data, 1, f->size, stdout);
    return;
  }
  /* Numerico: sinal na frente (so se tiver sinal), digitos sem
   * overpunch e, com escala, o ponto (ou virgula) decimal, como o
   * GnuCOBOL: PIC S9(3)V99 com -12,5 mostra -012.50 */
  char digits[64];
  size_t size = f->size < sizeof digits ? f->size : sizeof digits;
  if (f->is_signed) {
    cob_num n = cob_num_from_field(f);
    cob_int value = n.value < 0 ? -n.value : n.value;
    for (size_t i = size; i-- > 0;) {
      digits[i] = (char)('0' + (int)(value % 10));
      value /= 10;
    }
    fputc(n.value < 0 ? '-' : '+', stdout);
  } else {
    memcpy(digits, f->data, size);
  }
  size_t integer = size;
  if (f->scale > 0) integer = size > (size_t)f->scale ? size - (size_t)f->scale : 0;
  if (f->scale > 0) {
    fwrite(digits, 1, integer, stdout);
    fputc(g_decimal_comma ? ',' : '.', stdout);
    fwrite(digits + integer, 1, size - integer, stdout);
  } else {
    fwrite(digits, 1, size, stdout);
  }
}

void cob_display_newline(void) { fputc('\n', stdout); }

void cob_accept(cob_field *dst) {
  char line[4096];
  fflush(stdout);                       /* o prompt aparece antes da leitura */
  if (!fgets(line, sizeof line, stdin)) {
    if (dst->category == COB_NUMERIC ||
        dst->category == COB_NUMERIC_EDITED) {
      cob_move_fig(COB_FIG_ZERO, dst);
    } else {
      cob_move_fig(COB_FIG_SPACE, dst);
    }
    return;
  }
  size_t length = strcspn(line, "\r\n");
  cob_field temp = {(uint8_t *)line, length, COB_ALNUM, 0, 0, 0, NULL};
  cob_move(&temp, dst);
}

/* ------------------------------------------------------------------ */
/* arquivos, INSPECT, REVERSE                                         */
/* ------------------------------------------------------------------ */

static void open_file(cob_file *f, int mode, int fatal) {
  if (f->is_open && f->fp) {
    fclose(f->fp);
    f->fp = NULL;
    f->is_open = 0;
  }
  const char *open_mode;
  /* EXTEND e I-O exigem arquivo existente (como o GnuCOBOL: status 35) */
  if ((mode == COB_OPEN_EXTEND || mode == COB_OPEN_IO) &&
      access(f->path, F_OK) != 0) {
    f->fp = NULL;
    goto open_failed;
  }
  switch (mode) {
    case COB_OPEN_INPUT:  open_mode = "r"; break;
    case COB_OPEN_OUTPUT: open_mode = "w"; break;
    case COB_OPEN_EXTEND: open_mode = "a"; break;
    case COB_OPEN_IO:     open_mode = "r+"; break;
    default:
      cob_runtime_error("unknown open mode for file '%s'", f->name);
  }
  f->fp = fopen(f->path, open_mode);
  if (!f->fp) {
open_failed:
    if (f->status) {
      cob_field status = COB_LIT("35");
      cob_move(&status, f->status);
    } else if (fatal) {
      cob_runtime_error("cannot open file '%s' (assigned to '%s')",
                        f->name, f->path);
    }
    f->mode = mode;
    f->is_open = 0;
    return;
  }
  f->mode = mode;
  f->is_open = 1;
  if (f->status) {
    cob_field status = COB_LIT("00");
    cob_move(&status, f->status);
  }
}

void cob_open(cob_file *f, int mode) { open_file(f, mode, 1); }

/* Como o GnuCOBOL, num OPEN com varios arquivos so a falha do ultimo
 * (sem FILE STATUS) aborta; os anteriores seguem em silencio. */
void cob_open_nofail(cob_file *f, int mode) { open_file(f, mode, 0); }

void cob_close(cob_file *f) {
  if (f->is_open && f->fp) {
    if (fclose(f->fp) != 0 && f->status) {
      cob_field status = COB_LIT("30");
      cob_move(&status, f->status);
    } else if (f->status) {
      cob_field status = COB_LIT("00");
      cob_move(&status, f->status);
    }
  }
  f->fp = NULL;
  f->is_open = 0;
}

int cob_read(cob_file *f) {
  if (!f->is_open || !f->fp) {
    if (f->status) {
      cob_field status = COB_LIT("47");
      cob_move(&status, f->status);
    }
    cob_runtime_error("attempt to read unopened file '%s'", f->name);
  }
  memset(f->record->data, ' ', f->record->size);
  char *line = (char *)malloc(f->record->size + 4096);
  if (!line) cob_runtime_error("out of memory reading file '%s'", f->name);
  if (!fgets(line, (int)(f->record->size + 4096), f->fp)) {
    free(line);
    if (f->status) {
      cob_field status = COB_LIT("10");
      cob_move(&status, f->status);
    }
    return 0;
  }
  size_t length = strcspn(line, "\r\n");
  if (length > f->record->size) length = f->record->size;
  memcpy(f->record->data, line, length);
  free(line);
  if (f->status) {
    cob_field status = COB_LIT("00");
    cob_move(&status, f->status);
  }
  return 1;
}

void cob_write(cob_file *f, const cob_field *record) {
  if (!f->is_open || !f->fp) {
    if (f->status) {
      cob_field status = COB_LIT("48");
      cob_move(&status, f->status);
    }
    cob_runtime_error("attempt to write to unopened file '%s'", f->name);
  }
  size_t end = record->size;
  while (end > 0 && record->data[end - 1] == ' ') end--;
  if (end) fwrite(record->data, 1, end, f->fp);
  fputc('\n', f->fp);
  if (ferror(f->fp)) {
    if (f->status) {
      cob_field status = COB_LIT("30");
      cob_move(&status, f->status);
    }
    cob_runtime_error("error writing file '%s'", f->name);
  }
  if (f->status) {
    cob_field status = COB_LIT("00");
    cob_move(&status, f->status);
  }
}

void cob_inspect_tally(const cob_field *target, int mode,
                       const cob_field *pattern, cob_field *counter) {
  if (!target || !counter) cob_runtime_error("invalid INSPECT operands");
  cob_int count = 0;
  if (mode == COB_TALLY_CHARACTERS) {
    count = (cob_int)target->size;
  } else if (mode == COB_TALLY_LEADING) {
    if (!pattern || pattern->size == 0) return;
    size_t i = 0;
    while (i + pattern->size <= target->size &&
           memcmp(target->data + i, pattern->data, pattern->size) == 0) {
      i += pattern->size;
      count++;
    }
  } else {
    if (!pattern || pattern->size == 0) return;
    for (size_t i = 0; i + pattern->size <= target->size;) {
      if (memcmp(target->data + i, pattern->data, pattern->size) == 0) {
        count++;
        i += pattern->size;
      } else {
        i++;
      }
    }
  }
  cob_store(cob_add(cob_num_from_field(counter), COB_NUM(count, 0)), counter);
}

cob_field cob_func_reverse(const cob_field *src) {
  static uint8_t reverse_buffer[65536];
  static cob_field result = {reverse_buffer, 0, COB_ALNUM, 0, 0, 0, NULL};
  if (src->size > sizeof(reverse_buffer))
    cob_runtime_error("REVERSE field is too large");
  result.size = src->size;
  for (size_t i = 0; i < src->size; i++)
    reverse_buffer[i] = src->data[src->size - 1 - i];
  return result;
}

void cob_move_all(const cob_field *pattern, cob_field *dst) {
  if (!pattern || pattern->size == 0) {
    cob_move_fig(COB_FIG_SPACE, dst);
    return;
  }
  for (size_t i = 0; i < dst->size; i++)
    dst->data[i] = pattern->data[i % pattern->size];
}

void cob_inspect_replace(cob_field *target, int mode,
                         const cob_field *pattern,
                         const cob_field *replacement) {
  if (!target || !replacement || replacement->size == 0)
    cob_runtime_error("invalid INSPECT REPLACING operands");
  if (mode == COB_REPLACE_CHARACTERS) {
    for (size_t i = 0; i < target->size; i++)
      target->data[i] = replacement->data[0];
    return;
  }
  if (!pattern || pattern->size == 0) return;
  size_t length = pattern->size < replacement->size ? pattern->size
                                                    : replacement->size;
  for (size_t i = 0; i + pattern->size <= target->size;) {
    if (memcmp(target->data + i, pattern->data, pattern->size) == 0) {
      memcpy(target->data + i, replacement->data, length);
      i += pattern->size;
      if (mode == COB_REPLACE_FIRST) return;
    } else {
      if (mode == COB_REPLACE_LEADING) return;
      i++;
    }
  }
}

/* Procura o delimitador mais a esquerda a partir de start; devolve a
 * posicao (ou size se nao ha) e o delimitador achado em *found. */
static size_t find_delimiter(const cob_field *source, size_t start,
                             int delim_count, const cob_delim *delims,
                             const cob_delim **found) {
  for (size_t i = start; i < source->size; i++) {
    for (int d = 0; d < delim_count; d++) {
      const cob_field *value = delims[d].value;
      if (value->size && i + value->size <= source->size &&
          memcmp(source->data + i, value->data, value->size) == 0) {
        *found = &delims[d];
        return i;
      }
    }
  }
  *found = NULL;
  return source->size;
}

int cob_unstring(const cob_field *source, int delim_count,
                 const cob_delim *delims, int target_count,
                 cob_field **targets, cob_field **counts,
                 cob_field **delimiters, cob_field *tallying,
                 cob_field *pointer) {
  size_t position = 0;
  if (pointer) position = (size_t)cob_num_to_int(cob_num_from_field(pointer)) - 1;
  if (position > source->size) return 1;
  int overflow = 0, filled = 0;

  for (int t = 0; t < target_count; t++) {
    if (position >= source->size) break;
    const cob_delim *found;
    size_t end = find_delimiter(source, position, delim_count, delims, &found);
    cob_field piece = {source->data + position, end - position, COB_ALNUM,
                       0, 0, 0, NULL};
    cob_move(&piece, targets[t]);
    if (counts && counts[t])
      cob_move_num(COB_NUM((cob_int)piece.size, 0), counts[t]);
    if (delimiters && delimiters[t]) {
      if (found) cob_move(found->value, delimiters[t]);
      else cob_move_fig(COB_FIG_SPACE, delimiters[t]);
    }
    filled++;
    if (!found) { position = source->size; continue; }
    position = end + found->value->size;
    if (found->all) {
      /* delimitadores repetidos contam como um so */
      for (int again = 1; again;) {
        again = 0;
        for (int d = 0; d < delim_count; d++) {
          const cob_field *value = delims[d].value;
          if (value->size && position + value->size <= source->size &&
              memcmp(source->data + position, value->data, value->size) == 0) {
            position += value->size;
            again = 1;
            break;
          }
        }
      }
    }
  }
  if (position < source->size) overflow = 1;
  if (tallying)
    cob_store(cob_add(cob_num_from_field(tallying), COB_NUM(filled, 0)),
              tallying);
  if (pointer) cob_move_num(COB_NUM((cob_int)position + 1, 0), pointer);
  return overflow;
}

int cob_string(int part_count, const cob_string_part *parts,
               cob_field *target, cob_field *pointer) {
  size_t position = 0;
  if (pointer) position = (size_t)cob_num_to_int(cob_num_from_field(pointer)) - 1;
  if (position >= target->size) return 1;
  int overflow = 0;

  for (int p = 0; p < part_count && !overflow; p++) {
    const cob_field *value = parts[p].value;
    size_t length = value->size;
    const cob_field *delimiter = parts[p].delimiter;
    if (delimiter && delimiter->size) {
      for (size_t i = 0; i + delimiter->size <= value->size; i++) {
        if (memcmp(value->data + i, delimiter->data, delimiter->size) == 0) {
          length = i;
          break;
        }
      }
    }
    size_t room = target->size - position;
    if (length > room) {
      length = room;
      overflow = 1;
    }
    memcpy(target->data + position, value->data, length);
    position += length;
  }
  if (pointer) cob_move_num(COB_NUM((cob_int)position + 1, 0), pointer);
  return overflow;
}

void cob_accept_special(int kind, cob_field *dst) {
  time_t now = time(NULL);
  struct tm tm;
  localtime_r(&now, &tm);
  char text[32];
  switch (kind) {
    case COB_ACCEPT_DATE:
      snprintf(text, sizeof text, "%02d%02d%02d", tm.tm_year % 100,
               tm.tm_mon + 1, tm.tm_mday);
      break;
    case COB_ACCEPT_DATE_YYYYMMDD:
      snprintf(text, sizeof text, "%04d%02d%02d", tm.tm_year + 1900,
               tm.tm_mon + 1, tm.tm_mday);
      break;
    case COB_ACCEPT_DAY:
      snprintf(text, sizeof text, "%02d%03d", tm.tm_year % 100,
               tm.tm_yday + 1);
      break;
    case COB_ACCEPT_DAY_YYYYDDD:
      snprintf(text, sizeof text, "%04d%03d", tm.tm_year + 1900,
               tm.tm_yday + 1);
      break;
    case COB_ACCEPT_DAY_OF_WEEK:
      /* 1 = segunda ... 7 = domingo */
      snprintf(text, sizeof text, "%d", tm.tm_wday == 0 ? 7 : tm.tm_wday);
      break;
    default:   /* HHMMSScc */
      snprintf(text, sizeof text, "%02d%02d%02d00", tm.tm_hour, tm.tm_min,
               tm.tm_sec);
      break;
  }
  cob_field source = {(uint8_t *)text, strlen(text), COB_ALNUM, 0, 0, 0, NULL};
  cob_move(&source, dst);
}

/* ---- funcoes intrinsecas numericas ---------------------------------- */

static cob_int floor_div(cob_int a, cob_int b) {
  cob_int q = a / b;
  if ((a % b != 0) && ((a < 0) != (b < 0))) q--;
  return q;
}

cob_num cob_func_mod(cob_num a, cob_num b) {
  int scale = a.scale > b.scale ? a.scale : b.scale;
  cob_int av = rescale(a, scale), bv = rescale(b, scale);
  cob_num r = COB_NUM(0, scale);
  if (a.error || b.error || bv == 0) { r.error = 1; return r; }
  r.value = av - bv * floor_div(av, bv);
  return r;
}

cob_num cob_func_rem(cob_num a, cob_num b) {
  int scale = a.scale > b.scale ? a.scale : b.scale;
  cob_int av = rescale(a, scale), bv = rescale(b, scale);
  cob_num r = COB_NUM(0, scale);
  if (a.error || b.error || bv == 0) { r.error = 1; return r; }
  r.value = av - bv * (av / bv);
  return r;
}

cob_num cob_func_integer(cob_num a) {
  cob_num r = COB_NUM(floor_div(a.value, pow10_int(a.scale)), 0);
  r.error = a.error;
  return r;
}

cob_num cob_func_abs(cob_num a) {
  if (a.value < 0) a.value = -a.value;
  return a;
}

cob_num cob_func_ord(const cob_field *f) {
  return COB_NUM(f->size ? (cob_int)f->data[0] + 1 : 0, 0);
}

cob_num cob_func_length(const cob_field *f) {
  return COB_NUM((cob_int)f->size, 0);
}

cob_num cob_func_integer_of_date(cob_num date) {
  cob_int value = cob_num_to_int(date);
  long long y = (long long)(value / 10000);
  long long m = (long long)(value / 100 % 100);
  long long d = (long long)(value % 100);
  /* dias desde 1970-01-01 (algoritmo days_from_civil) + 134775 */
  y -= m <= 2;
  long long era = (y >= 0 ? y : y - 399) / 400;
  long long yoe = y - era * 400;
  long long doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  long long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return COB_NUM(era * 146097 + doe - 719468 + 134775, 0);
}

/* ------------------------------------------------------------------ */
/* CALL                                                                */
/* ------------------------------------------------------------------ */

#define COB_MAX_PROGRAMS 64
static struct { const char *name; cob_program_fn fn; } programs[COB_MAX_PROGRAMS];
static int program_count = 0;

void cob_register(const char *name, cob_program_fn fn) {
  if (program_count >= COB_MAX_PROGRAMS) {
    cob_runtime_error("too many registered programs");
  }
  programs[program_count].name = name;
  programs[program_count].fn = fn;
  program_count++;
}

void cob_call(const char *name, int argc, cob_field **args) {
  (void)argc;
  for (int i = 0; i < program_count; i++) {
    if (strcmp(programs[i].name, name) == 0) {
      cob_move_num(COB_NUM(programs[i].fn(args), 0), &cob_return_code);
      return;
    }
  }
  cob_runtime_error("module '%s' not found", name);
}
