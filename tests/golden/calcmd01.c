/*
 * C "ideal" para test_programs/CALCMD01.cbl, escrito a mao.
 *
 * Fixa a convencao que o gerador (codegen/) deve produzir. Compilar e
 * rodar:  make golden
 *
 * Convencoes (ver PLANO.md, secao 4.3):
 *  - uma area de memoria por area do programa: mem_working, mem_linkage,
 *    mem_file_<FD>
 *  - um cob_field estatico F_<NOME> por item de dados (c_name da tabela de
 *    simbolos), um L_<n> por literal alfanumerico
 *  - uma funcao sec_<NOME> por SECTION; paragrafos viram labels par_<NOME>
 *    dentro dela. Sem sections: uma funcao par_<NOME> por paragrafo.
 *  - PERFORM de section/paragrafo = chamada de funcao
 *  - main: cob_init, init_storage, e executa as sections em ordem (cair de
 *    uma section na proxima); a ultima termina com cob_stop_run
 */
#include "cobrt.h"

/* ---- memoria ---------------------------------------------------------- */

static uint8_t mem_working[41];

/*                          dados                  size  categoria     dig sc sg mascara */
static cob_field F_WRK_VALOR01     = {mem_working + 0,  8, COB_NUMERIC, 8, 2, 0, NULL};
static cob_field F_WRK_VALOR02     = {mem_working + 8,  8, COB_NUMERIC, 8, 2, 0, NULL};
static cob_field F_WRK_VALOR03     = {mem_working + 16, 8, COB_NUMERIC, 8, 2, 0, NULL};
static cob_field F_WRK_DIVISOR     = {mem_working + 24, 2, COB_NUMERIC, 2, 0, 0, NULL};
static cob_field F_WRK_VALOR_MEDIO = {mem_working + 26, 12, COB_NUMERIC, 12, 4, 0, NULL};
static cob_field F_WRK_VALIDA01    = {mem_working + 38, 1, COB_ALNUM, 0, 0, 0, NULL};
static cob_field F_WRK_VALIDA02    = {mem_working + 39, 1, COB_ALNUM, 0, 0, 0, NULL};
static cob_field F_WRK_VALIDA03    = {mem_working + 40, 1, COB_ALNUM, 0, 0, 0, NULL};

/* ---- literais --------------------------------------------------------- */

static cob_field L_1  = COB_LIT("DIGITE O PRIMEIRO VALOR (0 A 99)");
static cob_field L_2  = COB_LIT("S");
static cob_field L_3  = COB_LIT("VALOR01 INVALIDO");
static cob_field L_4  = COB_LIT("DIGITE O SEGUNDO VALOR (0 A 99)");
static cob_field L_5  = COB_LIT("VALOR02 INVALIDO");
static cob_field L_6  = COB_LIT("DIGITE O TERCEIRO VALOR (0 A 99)");
static cob_field L_7  = COB_LIT("VALOR03 INVALIDO");
static cob_field L_8  = COB_LIT("POR QUANTO OS VALORES SERAO DIVIDOS: ");
static cob_field L_9  = COB_LIT("**------------------------------------------**");
static cob_field L_10 = COB_LIT("VALOR 01: ");
static cob_field L_11 = COB_LIT("VALOR 02: ");
static cob_field L_12 = COB_LIT("VALOR 03: ");
static cob_field L_13 = COB_LIT("-------------");
static cob_field L_14 = COB_LIT("TOTAL   : ");
static cob_field L_15 = COB_LIT("VALOR MEDIO: ");
static cob_field L_16 = COB_LIT("NAO FOI POSSIVEL EFETUAR O CALCULO.");
static cob_field L_17 = COB_LIT("VERIFIQUE OS VALORES.");
static cob_field L_18 = COB_LIT("N");
static cob_field L_19 = COB_LIT("FIM DE PROGRAMA");

/* ---- prototipos das sections ------------------------------------------ */

static void sec_0000_PROCESSAR(void);
static void sec_0001_INSERIR_VALOR(void);
static void sec_0021_INSERIR_VALOR(void);
static void sec_0031_INSERIR_VALOR(void);
static void sec_0002_CALCULAR_MEDIA(void);
static void sec_9999_FINALIZAR(void);

/* ---- valores iniciais -------------------------------------------------- */

/* Cada item elementar: VALUE, se houver; senao zeros (numerico) ou
 * espacos (alfanumerico). FILLER tambem e inicializado. */
static void init_storage(void) {
  cob_move_fig(COB_FIG_ZERO, &F_WRK_VALOR01);
  cob_move_fig(COB_FIG_ZERO, &F_WRK_VALOR02);
  cob_move_fig(COB_FIG_ZERO, &F_WRK_VALOR03);
  cob_move_fig(COB_FIG_ZERO, &F_WRK_DIVISOR);
  cob_move_fig(COB_FIG_ZERO, &F_WRK_VALOR_MEDIO);
  cob_move(&L_18, &F_WRK_VALIDA01);
  cob_move(&L_18, &F_WRK_VALIDA02);
  cob_move(&L_18, &F_WRK_VALIDA03);
}

/* ---- procedimento ------------------------------------------------------ */

static void sec_0000_PROCESSAR(void) {
  sec_0001_INSERIR_VALOR();
  sec_0021_INSERIR_VALOR();
  sec_0031_INSERIR_VALOR();
  sec_0002_CALCULAR_MEDIA();
  sec_9999_FINALIZAR();
par_0000_END: ;
}

static void sec_0001_INSERIR_VALOR(void) {
  cob_display_field(&L_1); cob_display_newline();
  cob_accept(&F_WRK_VALOR01);
  if (cob_cmp_num(&F_WRK_VALOR01, COB_NUM(0, 0)) > 0) {
    cob_move(&L_2, &F_WRK_VALIDA01);
  } else {
    cob_display_field(&L_3); cob_display_newline();
    sec_0001_INSERIR_VALOR();
  }
par_0001_END: ;
}

static void sec_0021_INSERIR_VALOR(void) {
  cob_display_field(&L_4); cob_display_newline();
  cob_accept(&F_WRK_VALOR02);
  if (cob_cmp_num(&F_WRK_VALOR02, COB_NUM(0, 0)) > 0) {
    cob_move(&L_2, &F_WRK_VALIDA02);
  } else {
    cob_display_field(&L_5); cob_display_newline();
    sec_0021_INSERIR_VALOR();
  }
par_0021_END: ;
}

static void sec_0031_INSERIR_VALOR(void) {
  cob_display_field(&L_6); cob_display_newline();
  cob_accept(&F_WRK_VALOR03);
  if (cob_cmp_num(&F_WRK_VALOR03, COB_NUM(0, 0)) > 0) {
    cob_move(&L_2, &F_WRK_VALIDA03);
  } else {
    cob_display_field(&L_7); cob_display_newline();
    sec_0031_INSERIR_VALOR();
  }
par_0031_END: ;
}

static void sec_0002_CALCULAR_MEDIA(void) {
  if (cob_cmp(&F_WRK_VALIDA01, &L_2) == 0 &&
      cob_cmp(&F_WRK_VALIDA02, &L_2) == 0 &&
      cob_cmp(&F_WRK_VALIDA03, &L_2) == 0) {
    cob_display_field(&L_8); cob_display_newline();
    cob_accept(&F_WRK_DIVISOR);
    /* COMPUTE: a expressao vira cob_num; cob_store trunca no destino */
    (void)cob_store(
      cob_add(cob_add(cob_num_from_field(&F_WRK_VALOR01),
                      cob_num_from_field(&F_WRK_VALOR02)),
              cob_num_from_field(&F_WRK_VALOR03)),
      &F_WRK_VALOR_MEDIO);
    cob_display_field(&L_9); cob_display_newline();
    cob_display_field(&L_10); cob_display_field(&F_WRK_VALOR01); cob_display_newline();
    cob_display_field(&L_11); cob_display_field(&F_WRK_VALOR02); cob_display_newline();
    cob_display_field(&L_12); cob_display_field(&F_WRK_VALOR03); cob_display_newline();
    cob_display_field(&L_13); cob_display_newline();
    cob_display_field(&L_14); cob_display_field(&F_WRK_VALOR_MEDIO); cob_display_newline();
    (void)cob_store(
      cob_div(cob_num_from_field(&F_WRK_VALOR_MEDIO),
              cob_num_from_field(&F_WRK_DIVISOR)),
      &F_WRK_VALOR_MEDIO);
    cob_display_field(&L_13); cob_display_newline();
    cob_display_field(&L_15); cob_display_field(&F_WRK_VALOR_MEDIO); cob_display_newline();
  } else {
    cob_display_field(&L_16); cob_display_newline();
    cob_display_field(&L_17); cob_display_newline();
    if (cob_cmp(&F_WRK_VALIDA01, &L_18) == 0) {
      sec_0001_INSERIR_VALOR();
    } else {
      if (cob_cmp(&F_WRK_VALIDA02, &L_18) == 0) {
        sec_0021_INSERIR_VALOR();
      } else {
        if (cob_cmp(&F_WRK_VALIDA03, &L_18) == 0) {
          sec_0031_INSERIR_VALOR();
        }
      }
    }
  }
par_0002_END: ;
}

static void sec_9999_FINALIZAR(void) {
  cob_display_field(&L_19); cob_display_newline();
  cob_stop_run();
par_9999_END: ;
}

/* ---- main --------------------------------------------------------------- */

int main(void) {
  cob_init(1);            /* DECIMAL-POINT IS COMMA */
  init_storage();
  /* As sections rodam em ordem; cada uma "cai" na seguinte */
  sec_0000_PROCESSAR();
  sec_0001_INSERIR_VALOR();
  sec_0021_INSERIR_VALOR();
  sec_0031_INSERIR_VALOR();
  sec_0002_CALCULAR_MEDIA();
  sec_9999_FINALIZAR();
  cob_stop_run();
  return 0;
}
