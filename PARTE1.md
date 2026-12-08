# Parte 1: dados, expressões e checagens semânticas

Resumo do que foi entregue na integração da Parte 1 com o gerador da Parte 2
e com o pipeline de semântica.

## Visão geral

A Parte 1 completa a transformação de dados da AST para C e garante que
referências, subscritos e comandos inválidos sejam encontrados antes da geração.

```text
AST -> analyze() -> tabela de símbolos + layout + checagens -> C
                                         |
                                         +-> Context + expressões + handlers
```

Os handlers foram registrados no módulo `codegen/data_statements.py` usando o
mecanismo `@handles(ast.X)` já criado pela Parte 2. Assim, a Parte 2 continua
responsável pela estrutura do programa e pelo fluxo de controle.

## Handlers de dados

Os seguintes comandos estão implementados:

| COBOL | C gerado |
|---|---|
| `DISPLAY a b` | `cob_display_field(a); cob_display_field(b); cob_display_newline();` |
| `DISPLAY a WITH NO ADVANCING` | `cob_display_field(a);` |
| `ACCEPT campo` | `cob_accept(&F_CAMPO);` |
| `MOVE origem TO destino1 destino2` | `cob_move(...)` ou `cob_move_num(...)` ou `cob_move_fig(...)` por destino |
| `COMPUTE x = expr` | `(void)cob_store(num_expr(expr), &F_X);` |
| `ADD a b TO x` | adiciona a soma dos valores ao destino |
| `ADD a b GIVING x` | guarda `a + b` em `x` |
| `SUBTRACT a FROM x` | guarda `x - a` em `x` |
| `SUBTRACT a FROM x GIVING y` | guarda `x - a` em `y` |
| `INITIALIZE grupo` | inicializa os itens elementares descendentes |

Literais alfanuméricos reutilizam as entradas do pool `Context.literal()`.
Literais numéricos usados por `MOVE` e `COMPUTE` são convertidos para
`cob_num`. Constantes figurativas são emitidas com `cob_move_fig`.

## `INITIALIZE`

`INITIALIZE` expande o alvo em itens elementares sem incluir `FILLER`.

- Itens numéricos recebem zero.
- Itens alfanuméricos recebem espaços.
- `REPLACING ALPHANUMERIC BY valor` substitui itens alfanuméricos.
- `REPLACING NUMERIC BY valor` substitui itens numéricos.
- Os demais valores são emitidos pelas funções existentes de campo,
  literal ou constante figurativa.

O `INITIALIZE` usa a hierarquia da tabela de símbolos e pode partir de um grupo,
como no `WRK-AUXILIAR` usado por `CAD0002A`.

## Expressões e condições

`codegen/expressions.py` continua sendo o ponto central dos operandos C:

- `field_ptr()` gera ponteiros de campo, literais e referências modificadas.
- `num_expr()` gera `cob_num` para literais, campos, operações e funções.
- `cond_expr()` gera condições booleanas C.
- `when_condition()` traduz objetos parciais de `EVALUATE`.

O suporte inclui:

- Referências simples e subscritas.
- Ref-mod, como `WRK-NOME(1:2)`.
- Operações `+`, `-`, `*`, `/` e `**`.
- Operandos negativos e literais decimais.
- `LENGTH OF campo`.
- `FUNCTION REVERSE(campo)`.
- Comparação com campos, números e constantes figurativas.
- `IS NUMERIC` e `IS NOT NUMERIC`.

O literal numérico inválido ou grande demais gera erro na linha do operando.

## Checagens semânticas

Foi criado `semantics/checks.py`, chamado ao final de `analyze()`.

As verificações cobrem:

- Nome de dado não declarado.
- Nome de dado ambíguo.
- Subscrito faltando ou excedente.
- Subscrito, ref-mod e argumento em expressão inválida.
- Alvo de `PERFORM` inexistente.
- Alvo de `THRU` inexistente.
- `PERFORM` com parágrafo fora da section.
- Alvo de `GO TO` inexistente.
- `GO TO` para fora da section.
- `CALL` e seus argumentos.
- Arquivo usado sem `SELECT` ou `FD`.
- Registro escrito sem declaração.
- Objetos parciais de `EVALUATE`.

Os erros semânticos continuam usando `SemanticError` e possuem número de linha.
Os erros próprios da geração continuam usando `CodegenError`.

## Integração com a Parte 2

A integração usa as estruturas existentes da Parte 2:

- `Context.resolve()` resolve campos pela tabela `AnnotatedProgram`.
- `Context.literal()` registra literais usados no C.
- `emit_statements()` permite que `IF` e `PERFORM` chamem os handlers novos.
- `field_ptr()` usa os strides e a memória definidos pelo layout.
- `num_expr()` usa a API de aritmética já fornecida por `runtime/cobrt.c`.
- `generate_c()` continua produzindo a estrutura de memória e procedimentos.

Nenhum contrato compartilhado de `ast.py`, `symbols.py` ou `cobrt.h` precisou
ser alterado.

## Testes adicionados

Foram adicionados testes unitários para:

- `MOVE` e `COMPUTE`.
- `ADD GIVING`.
- `SUBTRACT`.
- `DISPLAY` com campo e literal numérico.
- `ACCEPT`.
- `INITIALIZE REPLACING`.
- Referências sem declaração.
- Número incorreto de subscritos.
- Comando desconhecido no gerador.

Resultados da validação:

- 80 testes unitários executados.
- Todos passaram; 2 testes continuam pulados por falta dos copybooks.
- `CALCMD01` foi compilado e executado com sucesso.
- `CAIXAREG` passou pela compilação do painel `make programs`.

## Estado atual do painel

`make programs` passou a reconhecer corretamente os comandos da Parte 1:

- `CALCMD01`: OK.
- `CAIXAREG`: OK.
- `BUSCA01A`: aguarda handlers de arquivo da Parte 3.
- `CAD0004A`: aguarda handlers de arquivo da Parte 3.
- `CAD0005A`: aguarda `Read` da Parte 3.
- `CAD0002A`: aguarda o copybook `COPY002A`.
- `PROG024A`: aguarda o copybook `COD001A`.

Essas falhas são limites externos da Parte 1 e não indicam incompatibilidade com
a Parte 2.
