/*
 * cobrt.h - API do runtime COBOL usada pelo C gerado.
 *
 * CONTRATO entre o gerador de C (Parte 2), o runtime de dados e o runtime
 * de E/S (Parte 3). Mudar uma assinatura aqui exige aprovacao dos tres.
 *
 * Modelo: cada item de dados e um cob_field que aponta para um pedaco de um
 * buffer de bytes. Numerico DISPLAY e guardado como digitos ASCII (sem
 * ponto decimal; "size" == "digits"). Numerico com sinal usa overpunch no
 * ultimo digito, como o GnuCOBOL: negativo soma 0x40 ('0'..'9' -> 'p'..'y').
 * COMP e guardado como DISPLAY.
 */
#ifndef COBRT_H
#define COBRT_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

__extension__ typedef __int128 cob_int;  /* inteiro escalado (38 digitos) */

/* cob_field.category (iguais aos de semantics/symbols.py) */
enum { COB_ALNUM, COB_NUMERIC, COB_NUMERIC_EDITED, COB_GROUP };

/* Constantes figurativas */
enum { COB_FIG_ZERO, COB_FIG_SPACE, COB_FIG_HIGH_VALUE, COB_FIG_LOW_VALUE,
       COB_FIG_QUOTE };

typedef struct {
  uint8_t *data;
  size_t size;           /* bytes de UMA ocorrencia */
  int category;
  int digits;            /* numerico: total de digitos */
  int scale;             /* numerico: digitos depois da virgula */
  int is_signed;
  const char *edit_mask; /* numerico editado: mascara expandida da PIC */
} cob_field;

/* Numero em memoria: value / 10^scale. error != 0 = divisao por zero etc. */
typedef struct {
  cob_int value;
  int scale;
  int error;
} cob_num;

/* Literal alfanumerico estatico: static cob_field L_1 = COB_LIT("OI"); */
#define COB_LIT(s) { (uint8_t *)(s), sizeof(s) - 1, COB_ALNUM, 0, 0, 0, NULL }
/* Literal numerico: COB_NUM(35, 1) e 3.5 */
#define COB_NUM(v, s) ((cob_num){ (v), (s), 0 })

/* ---- inicializacao e fim --------------------------------------------- */

void cob_init(int decimal_comma);   /* chamar primeiro no main */
void cob_stop_run(void);            /* STOP RUN: sai com RETURN-CODE */
int cob_get_return_code(void);      /* GOBACK em subprograma */
extern cob_field cob_return_code;   /* registro especial RETURN-CODE */

/* ---- enderecamento ---------------------------------------------------- */

/* NOME(i): stride = bytes entre ocorrencias (occurs_strides). Para dois
 * niveis de OCCURS, aplique uma vez por nivel, do externo ao interno. */
cob_field cob_subscript(const cob_field *f, cob_int index, size_t stride);
/* NOME(start:length), 1-based; length < 0 = ate o fim do campo */
cob_field cob_refmod(const cob_field *f, cob_int start, cob_int length);

/* ---- dados (Parte 3: runtime) ----------------------------------------- */

void cob_move(const cob_field *src, cob_field *dst);
void cob_move_num(cob_num src, cob_field *dst);     /* MOVE 10 TO X */
void cob_move_fig(int fig, cob_field *dst);         /* MOVE ZEROS TO X */

/* Comparacoes: -1, 0 ou 1 (campo em relacao ao outro operando) */
int cob_cmp(const cob_field *a, const cob_field *b);
int cob_cmp_num(const cob_field *a, cob_num b);
int cob_cmp_nums(cob_num a, cob_num b);             /* numero x numero */
int cob_cmp_fig(const cob_field *a, int fig);
int cob_is_numeric(const cob_field *f);             /* IS NUMERIC */
int cob_is_alphabetic(const cob_field *f);          /* IS ALPHABETIC */

/* ---- aritmetica ------------------------------------------------------- */

cob_num cob_num_from_field(const cob_field *f);
cob_int cob_num_to_int(cob_num n);                  /* trunca; p/ subscritos */
cob_num cob_add(cob_num a, cob_num b);
cob_num cob_sub(cob_num a, cob_num b);
cob_num cob_mul(cob_num a, cob_num b);
cob_num cob_div(cob_num a, cob_num b);              /* b == 0 -> error */
cob_num cob_pow(cob_num a, cob_num b);
cob_num cob_neg(cob_num a);
/* Guarda no destino, truncando (sem ROUNDED). Devolve 1 e NAO altera o
 * destino se v.error (SIZE ERROR); senao devolve 0. */
int cob_store(cob_num v, cob_field *dst);
/* Como cob_store, com opcoes: COB_STORE_ROUNDED arredonda (meio para longe
 * de zero) em vez de truncar; COB_STORE_SIZE_ERROR faz estouro de digitos
 * (alem de divisao por zero) contar como SIZE ERROR: devolve 1 e NAO altera
 * o destino. */
enum { COB_STORE_ROUNDED = 1, COB_STORE_SIZE_ERROR = 2 };
int cob_store_opt(cob_num v, cob_field *dst, int flags);
/* Guarda um numero em campo numerico editado, aplicando edit_mask */
void cob_edit(cob_num v, cob_field *dst);

/* ---- E/S de terminal -------------------------------------------------- */

/* DISPLAY a b c  ->  cob_display_field(a); ...; cob_display_newline();
 * (sem a ultima chamada quando WITH NO ADVANCING) */
void cob_display_field(const cob_field *f);
void cob_display_newline(void);
void cob_accept(cob_field *dst);    /* le uma linha de stdin */

/* ---- arquivos --------------------------------------------------------- */

enum { COB_OPEN_INPUT, COB_OPEN_OUTPUT, COB_OPEN_EXTEND, COB_OPEN_IO };

typedef struct {
  const char *name;      /* nome COBOL do arquivo (mensagens de erro) */
  const char *path;      /* ASSIGN TO */
  cob_field *record;     /* area do registro: o buffer inteiro do FD */
  cob_field *status;     /* FILE STATUS ou NULL */
  FILE *fp;
  int mode;
  int is_open;
} cob_file;

void cob_open(cob_file *f, int mode);
void cob_open_nofail(cob_file *f, int mode);   /* nao aborta se falhar */
void cob_close(cob_file *f);
/* READ: preenche f->record (completa com espacos). 1 = leu, 0 = fim */
int cob_read(cob_file *f);
/* WRITE record: grava os bytes de "record" (LINE SEQUENTIAL tira os
 * espacos finais e acrescenta \n) */
void cob_write(cob_file *f, const cob_field *record);

/* ---- texto ------------------------------------------------------------ */

/* MOVE ALL "-" TO X / VALUE ALL "-": repete o padrao ate encher o campo */
void cob_move_all(const cob_field *pattern, cob_field *dst);

/* INSPECT target REPLACING mode pattern BY replacement (pattern NULL em
 * CHARACTERS) */
enum { COB_REPLACE_ALL, COB_REPLACE_LEADING, COB_REPLACE_FIRST,
       COB_REPLACE_CHARACTERS };
void cob_inspect_replace(cob_field *target, int mode,
                         const cob_field *pattern,
                         const cob_field *replacement);

/* UNSTRING: delimitadores alternativos (OR); "all" junta delimitadores
 * repetidos. counts/delimiters: um campo por destino ou NULL. tallying e
 * pointer podem ser NULL. Devolve 1 se houve OVERFLOW. */
typedef struct {
  const cob_field *value;
  int all;
} cob_delim;
int cob_unstring(const cob_field *source, int delim_count,
                 const cob_delim *delims, int target_count,
                 cob_field **targets, cob_field **counts,
                 cob_field **delimiters, cob_field *tallying,
                 cob_field *pointer);

/* STRING: concatena parts em target a partir de pointer (ou 1). delimiter
 * NULL = DELIMITED BY SIZE. Devolve 1 se houve OVERFLOW. */
typedef struct {
  const cob_field *value;
  const cob_field *delimiter;
} cob_string_part;
int cob_string(int part_count, const cob_string_part *parts,
               cob_field *target, cob_field *pointer);

/* ACCEPT x FROM DATE/DAY/TIME... */
enum { COB_ACCEPT_DATE, COB_ACCEPT_DATE_YYYYMMDD, COB_ACCEPT_DAY,
       COB_ACCEPT_DAY_YYYYDDD, COB_ACCEPT_DAY_OF_WEEK, COB_ACCEPT_TIME };
void cob_accept_special(int kind, cob_field *dst);

enum { COB_TALLY_ALL, COB_TALLY_LEADING, COB_TALLY_CHARACTERS };
/* INSPECT target TALLYING counter FOR mode pattern: SOMA ao contador */
void cob_inspect_tally(const cob_field *target, int mode,
                       const cob_field *pattern, cob_field *counter);
/* Funcoes intrinseas numericas */
cob_num cob_func_mod(cob_num a, cob_num b);
cob_num cob_func_rem(cob_num a, cob_num b);
cob_num cob_func_integer(cob_num a);               /* piso */
cob_num cob_func_abs(cob_num a);
cob_num cob_func_ord(const cob_field *f);          /* codigo do 1o byte + 1 */
cob_num cob_func_length(const cob_field *f);
cob_num cob_func_integer_of_date(cob_num yyyymmdd); /* 1601-01-01 = 1 */
/* FUNCTION REVERSE(src): devolve um campo temporario (valido ate a
 * proxima chamada do mesmo tipo) */
cob_field cob_func_reverse(const cob_field *src);

/* ---- CALL ------------------------------------------------------------- */

/* Todo programa gerado vira int prog(cob_field **args) e se registra no
 * main com cob_register("NOME", prog). Programas externos (PROGDATA) sao
 * escritos em C e tambem se registram. O retorno vai para RETURN-CODE. */
typedef int (*cob_program_fn)(cob_field **args);
void cob_register(const char *name, cob_program_fn fn);
void cob_call(const char *name, int argc, cob_field **args);

/* ---- erros ------------------------------------------------------------ */

void cob_runtime_error(const char *format, ...);    /* imprime e sai (1) */

#endif /* COBRT_H */
