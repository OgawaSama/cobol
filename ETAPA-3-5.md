# Etapas 3 a 5 — Integração, validação e pendências

## 1. Escopo e ambiente-alvo

Este documento consolida a integração do conteúdo de `cobol-main`, as
implementações das Partes 1, 2 e 3 presentes no projeto e o estado atual do
trabalho.

Linux é o ambiente-alvo obrigatório para desenvolvimento, build e validação.
O build usa ferramentas POSIX, GNU Make, GCC com suporte a GNU C11 e Python 3.
As receitas e os nomes de executáveis seguem as convenções POSIX/Linux.

## 2. Alterações integradas

### 2.1 Parte 1 — dados, expressões e semântica

O gerador inclui handlers para `DISPLAY`, `ACCEPT`, `MOVE`, `COMPUTE`, `ADD`,
`SUBTRACT` e `INITIALIZE`. As expressões suportam referências, subscritos,
ref-mod, operações aritméticas, `LENGTH OF`, `FUNCTION REVERSE`, condições de
classe e objetos parciais de `EVALUATE`.

As verificações semânticas são executadas por `analyze()` e cobrem referências
inválidas, quantidade de subscritos, alvos de fluxo de controle, arquivos e
registros. `DISPLAY` aceita literais numéricos e as constantes figurativas
`ZERO`, `SPACE` e `QUOTE`.

### 2.2 Parte 2 — programa e fluxo de controle

O gerador monta áreas de memória, campos, literais, arquivos, inicialização,
procedimentos e `main`/subprogramas. Há suporte aos comandos de fluxo usados
pelos exemplos, incluindo `IF`, `EVALUATE`, `PERFORM`, `GO TO`, `CALL`,
`STOP RUN` e `GOBACK`.

### 2.3 Parte 3 — runtime, arquivos e texto

Foram integrados:

- edição numérica em `cob_edit`, incluindo os símbolos usados nos exemplos e
  separadores definidos por `DECIMAL-POINT`;
- arquivos `LINE SEQUENTIAL`, com `OPEN`, `CLOSE`, `READ`, `WRITE`, suporte
  básico a `FILE STATUS`, leitura preenchida com espaços e escrita sem espaços
  finais;
- handlers de arquivo em `codegen/file_statements.py`;
- `INSPECT ... TALLYING` nos modos `ALL`, `LEADING` e `CHARACTERS`;
- `FUNCTION REVERSE`;
- comportamento definido para `ACCEPT` no fim da entrada.

A edição numérica, os códigos de `FILE STATUS` e as operações de arquivo são
subconjuntos simplificados, não uma implementação completa do padrão COBOL.

### 2.4 Dados e programas de apoio

Foram adicionados:

- `test_programs/MAIN0002.cbl`, que chama `CAD0002A`;
- `test_programs/copybooks/COPY002A.cpy` e `COD001A.cpy`, reconstruções
  temporárias;
- `test_programs/support/progdata.c`, implementação demonstrativa que fornece
  uma data fixa;
- arquivos `.dat` e entradas `.stdin` para os exemplos.

`CAD0002A.cbl` é um subprograma e, por isso, o painel compila `MAIN0002` com
`CAD0002A.cbl` como módulo adicional. Os copybooks e `PROGDATA` não são os
originais.

### 2.5 Build, documentação e testes

O `Makefile` contém alvos POSIX para:

```sh
make runtime
make golden
make programs
make test
make clean
```

`make programs` compila os seis programas principais e o chamador `MAIN0002`,
inclui os módulos C de apoio e falha se algum programa não compilar. O alvo
`golden` compara a saída de `CALCMD01` com o arquivo esperado.

Foram ampliados os testes do runtime para edição numérica, leitura/escrita
sequencial, `INSPECT` e `REVERSE`, além do caso de `DISPLAY SPACE`. O README
agora registra os comandos de uso e os requisitos Linux.

## 3. Validação e estado atual

O conjunto possui 81 testes. A execução de todos os testes e do alvo `golden`
precisa ser feita em Linux: o host usado nesta sessão não permite validar a
execução de binários gerados, portanto seus resultados não devem ser tratados
como aprovação Linux.

As verificações anteriores confirmaram que:

- o runtime compila sem avisos com GCC;
- os sete programas de demonstração compilam;
- os sete programas foram executados anteriormente com entradas de exemplo.

Após a mudança do build para POSIX/Linux, ainda é necessário repetir no Linux
`make test`, `make golden` e `make programs`. Consulte também `PARTE1.md` para
o estado da Parte 1.

## 4. O que falta

### 4.1 Dependências externas provisórias

- Obter e integrar os copybooks originais `COPY002A` e `COD001A`; substituir
  as reconstruções e revalidar os layouts e programas correspondentes.
- Obter ou confirmar a implementação original de `PROGDATA`; o módulo incluído
  é somente um substituto determinístico.
- Confirmar os arquivos de dados e entradas de demonstração com os responsáveis
  pelos programas. Os fixtures atuais são pequenos exemplos e não cobrem todos
  os caminhos interativos.

### 4.2 Validação de build e execução em Linux

- Executar `make clean`, `make runtime`, `make golden`, `make programs` e
  `make test` em um ambiente Linux com Python 3, GNU Make e GCC.
- Confirmar que os sete executáveis compilam e terminam com os fixtures
  fornecidos; comparar saídas esperadas, não apenas códigos de saída.
- Ampliar testes de integração para os arquivos de entrada, EOF, reabertura,
  saídas de `CAD0004A`, `BUSCA01A`, `CAD0005A`, `PROG024A` e `CAD0002A`.

### 4.3 Compatibilidade e escopo COBOL

- Comparar o comportamento com GnuCOBOL, especialmente edição numérica,
  sinais, escala decimal, truncamento, estouro, divisão por zero, `MOVE` entre
  categorias, `ACCEPT`, `INSPECT` e arquivos `LINE SEQUENTIAL`.
- Completar, conforme o escopo do projeto, os recursos COBOL ainda fora do
  subconjunto do parser e do runtime. Entre os limites já documentados estão
  níveis 88, `DIVIDE`/`MULTIPLY`, `STRING`/`UNSTRING`, `SEARCH`, cláusulas
  adicionais de `INSPECT`, `LOCAL-STORAGE` e extensões de tela.
- Documentar decisões de compatibilidade e mensagens de erro à medida que esses
  recursos forem implementados.

## 5. Critério de conclusão

O projeto estará validado para o escopo atual quando, em Linux:

1. `make test` passar sem testes de execução ignorados;
2. `make golden` produzir exatamente a saída esperada;
3. `make programs` compilar os sete cenários;
4. cada programa de demonstração executar com seus arquivos de entrada e dados,
   sem aborto, com saída e efeitos de arquivo conferidos;
5. copybooks e módulo externo provisórios forem confirmados ou substituídos.
