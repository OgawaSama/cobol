# Plano do compilador COBOL → C (pós Dia 0)

> Plano inicial: as caixas e o estado descrito abaixo são históricos. Para o
> estado validado após as integrações, consulte `PARTE1.md`.

**Objetivo final:** cada um dos 7 programas de `test_programs/` passa pelo nosso compilador (COBOL → C), o `gcc` compila o C gerado sem erro e o executável roda o programa. O foco é o compilador funcionando, não uma infraestrutura de testes: o termômetro é `make programs`, que tenta compilar os 7.

O front-end e o "Dia 0" (código compartilhado) estão prontos. Este plano divide o que falta entre três pessoas, cada uma dona de arquivos próprios, para que ninguém edite o arquivo do outro.

## 1. Onde estamos

### 1.1 Front-end (pronto)

| Peça | Arquivo | O que faz |
|---|---|---|
| Pré-processador | `lexer/preprocessor.py` | Formato fixo: colunas 1–6 e 73+ ignoradas, comentários, continuações (inclusive de literal). |
| Lexer | `lexer/lexer.py`, `lexer/tokens.py` | Tokens com linha e coluna; modo PIC; expande `COPY nome.`. |
| AST | `parser/ast.py` | Contrato: dataclasses de programa, dados, comandos, expressões e condições. |
| Parser | `parser/parser.py` | Descida recursiva. Cobre todos os comandos dos 7 programas. |

Convenções da AST (detalhes em `parser/ast.py`): com SECTIONs, `Program.sections` vem preenchido e `Program.paragraphs` vazio (sem sections, o contrário); listas de comandos são planas; `ZEROS`/`SPACES` viram `Figurative` no singular; `Relation.op` é normalizado (`NOT EQUAL` → `<>`); no `EVALUATE`, `WHEN LESS 18` vira `PartialRelation` e `WHEN IS NOT NUMERIC` vira `PartialClass`.

Fora do escopo do parser (dá `ParseError` com posição): nível 88, `DIVIDE`/`MULTIPLY`, `STRING`/`UNSTRING`, `SEARCH`, `INSPECT ... REPLACING`, `LOCAL-STORAGE` e extensões de tela (`DISPLAY ... AT`, como no `input.cbl` da raiz). Nenhum dos 7 programas usa isso.

### 1.2 Dia 0 (pronto): código compartilhado

| Peça | Arquivo | O que faz |
|---|---|---|
| Tabela de símbolos (contrato) | `semantics/symbols.py` | `DataItemInfo`, `FileInfo`, `AnnotatedProgram`, `SemanticError`. |
| PIC | `semantics/picture.py` | `9(06)V99`, `S9(4)`, `X(30)`, `ZZZ.ZZZ,ZZ` (com `DECIMAL-POINT IS COMMA`) → categoria, tamanho, dígitos, escala, máscara. |
| Layout | `semantics/layout.py` | `analyze(ast)`: áreas de memória, offsets, grupos, `OCCURS` (strides), `FILLER`, FD, LINKAGE, `RETURN-CODE`, nomes repetidos. |
| Resolução de nomes | `semantics/resolve.py` | `resolve(annotated, nome)`; erro só se a referência é ambígua. |
| Runtime (contrato + versão inicial) | `runtime/cobrt.h`, `runtime/cobrt.c` | API completa em C. Funcionam: MOVE, comparação, aritmética, DISPLAY/ACCEPT, subscritos, ref-mod, CALL. Faltam (aborta com "not implemented"): `cob_edit`, arquivos, INSPECT, REVERSE. |
| Base do gerador | `codegen/context.py`, `codegen/registry.py` | `Context` (saída, pool de literais) e `@handles(ast.X)` para cada parte registrar os seus comandos. |
| Operandos e condições | `codegen/expressions.py` | `field_ptr`, `num_expr`, `cond_expr`, `when_condition`: devolvem texto C. |
| Driver do gcc | `codegen/driver.py` | `compile_c(c, saída, extras)`. |
| C de referência | `tests/golden/calcmd01.c` | CALCMD01 escrito à mão no formato que o gerador deve produzir (`make golden`). |
| CLI | `cobol.py` | `--tokens`, `--ast`, `--symbols`, `--c`, `-o executável`, `-l módulo.c`. |
| Painel | `Makefile` | `make programs`: tenta compilar os 7 e mostra OK/FALHA. `make test`: testes unitários. |

```bash
python cobol.py -i test_programs/CALCMD01.cbl --symbols   # layout
python cobol.py -i test_programs/CALCMD01.cbl --c         # C gerado
python cobol.py -i test_programs/CALCMD01.cbl -o calc     # executável
make programs                                             # painel dos 7
python -m unittest discover tests                         # 61 testes
```

Estado do painel hoje: nenhum dos 7 compila. Cinco param em `geração de C ainda não implementada` (a próxima etapa do pipeline); CAD0002A e PROG024A param antes, por falta dos copybooks (seção 2).

## 2. Nota: os programas de exemplo estão incompletos

Os 7 programas vieram de um projeto maior (COBOL Dicas), onde copybooks, subprogramas e arquivos de dados ficam em outras pastas. O zip trouxe só os `.cbl`. Por isso, parte deles **não consegue ser compilada nem executada sozinha**:

| Programa | O que falta | Consequência | Como tratar |
|---|---|---|---|
| **CAD0002A** | Copybook `COPY002A` (`COPY COPY002A.` na LINKAGE). | O lexer para com `copybook 'COPY002A' não encontrado`. Sem ele não há como saber os campos de `COPY002A-REGISTRO`. | Pedir o original. Ver fallback abaixo. |
| **CAD0002A** | Programa chamador. É um **subprograma** (`LINKAGE SECTION`, `PROCEDURE DIVISION USING COPY002A-REGISTRO`, termina com `GOBACK`). | Sozinho não vira executável: não tem `main`. | Escrever um `MAIN0002.cbl` que declara o registro e faz `CALL 'CAD0002A' USING ...`. |
| **PROG024A** | Copybook `COD001A` (`COPY COD001A.` no WORKING-STORAGE). | Mesmo erro de copybook. | Pedir o original. |
| **PROG024A** | Programa externo `PROGDATA` (`CALL 'PROGDATA' USING COD001A-REGISTRO`). | O programa testa `RETURN-CODE` e usa a data devolvida em `COD001A-DATA-ANO/MES/DIA`; sem ele não linka. | Pedir o original ou escrever um módulo C (ver Parte 3). |
| **BUSCA01A**, **CAD0005A**, **PROG024A** | Arquivos de entrada `CADASTRO2.dat`, `CADAGENDA.dat`, `BIBLIOTECA.dat`. | `OPEN INPUT` de arquivo inexistente falha em tempo de execução (nenhum declara `FILE STATUS` no `SELECT`). | Criar arquivos de exemplo, inclusive um vazio. |
| **Todos** | Entrada do usuário: usam `ACCEPT`, e CAD0004A, CAIXAREG e CALCMD01 ficam em laço até receber resposta válida. | Sem entrada completa o programa fica preso em laço. | Um arquivo `.stdin` de exemplo por programa. |

Outros pontos:

- **CAD0005A tinha marcadores de conflito de merge** (`<<<<<<< HEAD`) no meio do `EVALUATE`. A cópia em `test_programs/` já está corrigida; a do zip original não.
- **A data do PROG024A** vem do `PROGDATA`. Para a execução ser reproduzível, o módulo C deve devolver uma data fixa.

**Decisão do grupo:** não inventar os copybooks; esperar os originais. Enquanto isso, os testes de CAD0002A e PROG024A ficam pulados e passam a rodar sozinhos quando os arquivos entrarem em `test_programs/copybooks/`.

**Fallback** (decidir na Fase 3 se os originais não chegarem): reconstruir os copybooks a partir do uso, marcando como reconstruídos. O que dá para deduzir:

- `COPY002A-REGISTRO`: `COPY002A-QUANT-REG` (numérico; comparado com 50 e recebe `WRK-IND1`, que é `9(02)`) e, em tabela de pelo menos 50 ocorrências, `-COD 9(02)`, `-NOME X(30)`, `-IDADE 9(02)`, `-DATA-NASC 9(08)`, `-CARGO X(20)`, `-EMAIL X(50)`, `-TELEFONE 9(09)`, `-RUA X(50)`, `-CIDADE X(30)`, `-ESTADO X(02)`, `-CEP 9(08)`. Os tamanhos vêm das variáveis `WRK-*` de onde ou para onde os campos são movidos.
- `COD001A-REGISTRO`: `COD001A-DATA-ANO 9(04)`, `COD001A-DATA-MES 9(02)`, `COD001A-DATA-DIA 9(02)`.
- `PROGDATA`: preenche esse registro e devolve `RETURN-CODE` 0.

## 3. Arquitetura e convenções do C gerado

```
.cbl → preprocessor → lexer → parser → AST                       (pronto)
     → analyze(): símbolos + layout → AnnotatedProgram           (pronto; Parte 1 acrescenta checagens)
     → codegen: texto C                                          (Partes 1, 2 e 3)
     → gcc  programa.c + runtime/cobrt.c  → executável           (driver pronto)
```

Regra de código: nomes (arquivos, classes, funções, variáveis, campos) em inglês; comentários podem ser em português.

A convenção está em `tests/golden/calcmd01.c`; em resumo:

- **Memória:** um buffer `static uint8_t mem_<área>[N]` por área (`working`, `linkage`, `file_<FD>`). Cada item de dados é um `cob_field` estático (`F_<NOME>`, o `c_name` da tabela de símbolos) apontando para a área + offset. Literais alfanuméricos viram `L_<n>`.
- **Dados:** numérico DISPLAY como dígitos ASCII (sinal por overpunch no último dígito); `COMP` guardado como DISPLAY. Aritmética em `cob_num` (`__int128` escalado); `cob_store` trunca no destino (sem `ROUNDED`).
- **Procedimento:** uma função `sec_<NOME>` por SECTION, com um label `par_<NOME>` por parágrafo; sem sections, uma função `par_<NOME>` por parágrafo. `PERFORM` é chamada de função, `GO TO` na mesma section é `goto`, `STOP RUN` é `cob_stop_run()`. O `main` roda as sections em ordem (uma "cai" na seguinte).
- **Subprograma** (`PROCEDURE DIVISION USING`): função `int prog(cob_field **args)` que aponta os campos da LINKAGE para `args[i]->data`, registrada com `cob_register`. Módulos C externos (como o `PROGDATA`) se registram sozinhos com `__attribute__((constructor))`.
- **Valores iniciais:** cada item elementar recebe o `VALUE`, ou zeros (numérico) / espaços (alfanumérico).

**Como cada parte entra no gerador:** cada comando tem um handler `@handles(ast.X)` registrado no módulo da parte dona (`codegen/data_statements.py`, `flow.py`, `file_statements.py`). Comandos aninhados chamam `emit_statements(ctx, lista)`. Condições e operandos vêm de `codegen/expressions.py`. Um comando sem handler dá `CodegenError` com a linha.

Validação contra o GnuCOBOL é opcional: ele não está instalado (`sudo apt install gnucobol`). Vale usar quando houver dúvida de comportamento. Os formatos de saída hoje assumidos (como o `DISPLAY` mostra numérico com `V` e com sinal) ainda não foram conferidos.

## 4. As três partes

Cada parte é dona de arquivos próprios. Mudança em `ast.py`, `symbols.py` ou `cobrt.h` precisa da aprovação dos três.

### Parte 1: dados e expressões

**Goal:** todo comando que mexe em dados (MOVE, contas, DISPLAY/ACCEPT, INITIALIZE) e toda expressão e condição geram C correto, e a semântica rejeita programas inválidos com linha.

**Arquivos dela:** `codegen/data_statements.py`, `codegen/expressions.py`, `semantics/checks.py` (novo), ajustes em `semantics/layout.py` e `picture.py`.

**Tarefas**
- Handlers de `Move`, `Add`, `Subtract`, `Compute`, `Initialize`, `Display`, `Accept` (as convenções estão no topo de `data_statements.py`). `INITIALIZE` expande o grupo em itens elementares, sem `FILLER`.
- Estender `expressions.py` conforme os programas pedirem: literal numérico em `DISPLAY`, `ADD ... GIVING`, ref-mod, `LENGTH OF`, argumentos de `FUNCTION`.
- `semantics/checks.py`, chamado no fim de `analyze()`: nome não declarado, referência ambígua, alvo de `PERFORM` ou `GO TO` inexistente, `GO TO` para fora da section, arquivo sem `SELECT`/`FD`, número de subscritos.
- Testes unitários com o C esperado por comando (como `tests/test_codegen_base.py`).

**Entregar primeiro** (destrava a Parte 2): `Display`, `Accept`, `Move` e `Compute`, o suficiente para CALCMD01.

**Sem esperar ninguém:** trabalha só sobre a AST e o `Context`; testa os handlers comparando o texto C emitido, sem precisar do esqueleto da Parte 2.

**Pronto quando:** nenhum comando de dados dos 7 programas dá "ainda não implementado" e `analyze()` aponta com linha os erros semânticos.

### Parte 2: esqueleto do programa e fluxo de controle

**Goal:** montar o arquivo C inteiro e implementar o fluxo (`PERFORM`, `IF`, `EVALUATE`, `GO TO`, `CALL`), de modo que `python cobol.py -i X.cbl -o X` produza um executável.

**Arquivos dela:** `codegen/program.py`, `codegen/flow.py`.

**Tarefas**
- `generate_c()` conforme o roteiro no topo de `program.py`: áreas de memória, um `cob_field` por item (inclusive os de dentro de `OCCURS`, que apontam para a primeira ocorrência), literais, objetos `cob_file` por FD, protótipos, `init_storage()`, funções das sections ou parágrafos, `main`.
- Subprograma: função com parâmetros, LINKAGE apontando para os argumentos, `GOBACK`, registro com `cob_register` (caso CAD0002A).
- Handlers de `If`, `Evaluate` (usa `when_condition`), `Perform` (simples, `UNTIL`, `VARYING`, `TIMES`, em linha, `THRU`), `GoTo`, `Exit`, `Continue`, `StopRun`, `Goback`, `Call`.
- Programa sem sections (CAD0004A): uma função por parágrafo, com queda de um para o seguinte.

**Sem esperar ninguém:** o C de referência de CALCMD01 é o alvo; a saída gerada deve ter a mesma estrutura. Enquanto a Parte 1 não entrega `Display/Accept/Move/Compute`, testa o esqueleto e o fluxo com programas pequenos que só usam `PERFORM`, `IF` e `STOP RUN`.

**Sugestão:** quem escreveu o front-end fica com esta parte, por conhecer melhor a AST.

**Pronto quando:** CALCMD01 compila pelo nosso compilador e roda igual ao C de referência (`make golden`); depois, os outros programas sem dependência externa.

### Parte 3: runtime C, arquivos e arquivos de apoio

**Goal:** completar o que o C gerado chama em tempo de execução (campos editados, arquivos, texto) e dar aos programas o que falta para rodar (módulos externos e arquivos de entrada).

**Arquivos dela:** `runtime/cobrt.c`, `codegen/file_statements.py`, `test_programs/support/`, `test_programs/inputs/`.

**Tarefas**
- `cob_edit`: campos numéricos editados com a máscara da PIC (`Z`, `9`, `*`, `B`, `0`, `/`, `+`, `-`, `CR`, `DB`, `$`, ponto e vírgula respeitando `DECIMAL-POINT IS COMMA`). CAIXAREG depende disso (`ZZZ.ZZZ.ZZZ,ZZ`).
- Arquivos `LINE SEQUENTIAL`: `cob_open` (`INPUT`, `OUTPUT`, `EXTEND`; o mesmo arquivo pode ser reaberto, como em CAD0005A), `cob_close`, `cob_read` (completa com espaços, avisa fim de arquivo), `cob_write` (tira espaços finais). Erro de abertura sem `FILE STATUS` imprime mensagem e sai.
- `cob_inspect_tally` (`ALL`, `LEADING`, `CHARACTERS`) e `cob_func_reverse`.
- Handlers de `Open`, `Close`, `Read`, `Write`, `Inspect` em `file_statements.py` (convenções no topo do arquivo).
- Revisar os pontos em que o runtime inicial simplificou: `MOVE` alfanumérico para numérico, `DISPLAY` de numérico com sinal, `ACCEPT` em fim de entrada.
- Arquivos de apoio, para os programas rodarem: módulo C do `PROGDATA` (`test_programs/support/progdata.c`, data fixa), `MAIN0002.cbl` para chamar CAD0002A, arquivos `.dat` de exemplo e um `.stdin` por programa em `test_programs/inputs/`. O `make programs` já passa para o compilador qualquer `.c` de `test_programs/support/`. Pedir os copybooks originais.

**Sem esperar ninguém:** o runtime é testado direto em C (`tests/runtime/test_basic.c` é o modelo), sem passar pelo gerador. Os handlers de arquivo podem ser escritos contra o `cobrt.h` já fechado.

**Pronto quando:** CAIXAREG, CAD0004A, BUSCA01A e CAD0005A conseguem rodar com os arquivos de apoio sem aborto do runtime, e `PROG024A`/`CAD0002A` rodam assim que os copybooks entrarem.

## 5. Ordem dos programas

Cada programa é uma fatia completa, do fonte ao executável. A coluna da direita diz quem entra mais forte em cada um.

| # | Programa | Recursos novos | Partes |
|---|---|---|---|
| 1 | **CALCMD01** | `DISPLAY`/`ACCEPT`, `IF` aninhado, `COMPUTE` com divisão, `V99`, `PERFORM` recursivo, `SECTION` e `EXIT` | 1, 2 |
| 2 | **CAIXAREG** | `PERFORM UNTIL`, `ADD`, PIC editada `ZZZ.ZZZ.ZZZ,ZZ`, `DECIMAL-POINT IS COMMA` | 3 (edição), 1, 2 |
| 3 | **CAD0004A** | `OPEN OUTPUT`/`WRITE`, registro de grupo, programa só com parágrafos (sem sections) | 3, 2 |
| 4 | **BUSCA01A** | `READ INTO` com `AT END` e `NOT AT END`, condição com `OR`, `.dat` de entrada | 3 |
| 5 | **CAD0005A** | `OCCURS` e subscrito, `PERFORM VARYING` em linha, `EVALUATE`, `NO ADVANCING`, continuação de literal, arquivo reaberto (`INPUT` e depois `OUTPUT`), nome repetido (`TAB-ENT-LINHA`) | 1, 2, 3 |
| 6 | **PROG024A** | `COPY`, `CALL` e `RETURN-CODE`, `COMP`, dois arquivos, `OPEN EXTEND`, `MOVE` para vários destinos, `FILLER` com `VALUE`, menu recursivo | 3 (copybook, `PROGDATA`), 1, 2 |
| 7 | **CAD0002A** | `LINKAGE`/`USING`/`GOBACK`, `INITIALIZE ... REPLACING`, `INSPECT`, `FUNCTION REVERSE`, `LENGTH OF`, ref-mod `(1:2)`, `IS [NOT] NUMERIC`, `GO TO`, `WHEN LESS`/`GREATER` | 1, 2, 3 (copybook, `MAIN0002`) |

## 6. Fases

**Fase 0: Dia 0** — feito (seção 1.2).
- [x] Contratos: `symbols.py`, `cobrt.h`, convenção do C gerado.
- [x] Layout, runtime inicial, base do gerador, driver do gcc, CLI e painel.
- [ ] Pedir ao professor/autor os copybooks `COPY002A` e `COD001A` e o `PROGDATA`.

**Fase 1: CALCMD01 e CAIXAREG compilando e rodando**
- [ ] Parte 1: `Display`, `Accept`, `Move`, `Compute`, `Add`.
- [ ] Parte 2: `generate_c`, `If`, `Perform`, `StopRun`.
- [ ] Parte 3: `cob_edit`; arquivos `.stdin` de CALCMD01 e CAIXAREG.

**Fase 2: CAD0004A, BUSCA01A, CAD0005A**
- [ ] Parte 1: subscritos, `Initialize`, checagens semânticas.
- [ ] Parte 2: `Evaluate`, `Perform VARYING`, programa sem sections, objetos `cob_file`.
- [ ] Parte 3: arquivos `LINE SEQUENTIAL`, handlers de arquivo, `.dat` de exemplo.

**Fase 3: PROG024A e CAD0002A** (dependem dos originais, ou da decisão de reconstruí-los)
- [ ] Parte 1: ref-mod, `LENGTH OF`, `Initialize REPLACING`.
- [ ] Parte 2: subprograma com parâmetros, `Call`, `GoTo`.
- [ ] Parte 3: `PROGDATA`, `MAIN0002`, `Inspect`, `FUNCTION REVERSE`.

**Fase 4: acabamento**
- [ ] Mensagens de erro claras em todas as etapas, com linha.
- [ ] README com o uso completo.
- [ ] Rodar os 7 à mão com os `.stdin` e conferir o comportamento (com o GnuCOBOL, se estiver instalado).

## 7. Regras de integração

- `main` sempre passando em `make test`; PRs pequenos, uma funcionalidade por vez.
- `make programs` é o termômetro do grupo: quantos dos 7 já compilam.
- Cada parte só edita os arquivos listados como dela; o que for de outra parte vira pedido ou PR pequeno.
- Um stub só sai quando a implementação real o substitui.
- Lacuna no front-end: PR pequeno com teste em `tests/test_parser.py` ou `tests/test_lexer.py`.

## 8. Riscos para resolver cedo

- **Formato de números:** como o `DISPLAY` mostra campo com `V` e com sinal, e o que `ACCEPT` faz com "12,50" num `9(05)V99`. O runtime inicial assume dígitos puros e `ACCEPT` aceitando a vírgula decimal.
- **Divisão por zero e estouro:** CALCMD01 divide por um valor digitado. Hoje, divisão por zero deixa o destino intacto e estouro trunca os dígitos altos; conferir contra o GnuCOBOL.
- **Acentos:** `OPÇÃO` e `INVÁLIDA` ocupam mais de um byte em UTF-8 e COBOL conta bytes. Isso afeta `PIC X(n)`, `LENGTH OF` e `INSPECT`; os literais já são emitidos em bytes UTF-8.
- **`PERFORM` recursivo:** o menu de PROG024A chama a si mesmo. Em C funciona por recursão, e o C de referência de CALCMD01 já exercita isso.
- **Subscritos fora do limite:** os programas percorrem tabelas com `UNTIL`. O runtime não checa limite, como o GnuCOBOL sem `-debug`.
- **`ACCEPT` em fim de entrada:** os programas ficam em laço até resposta válida; com entrada incompleta, o executável não termina.
- **Originais que não chegam:** se os copybooks e o `PROGDATA` não aparecerem, o grupo decide na Fase 3 pelo fallback da seção 2.
