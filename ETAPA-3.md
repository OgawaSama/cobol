# Etapa 3 — Runtime C, arquivos e arquivos de apoio

> Registro da etapa antes da integração atual da Parte 1. Para o estado
> validado e as pendências atuais, consulte `ETAPA-3-5.md`. O projeto tem como
> ambiente de desenvolvimento e validação Linux.

## 1. Objetivo

Esta etapa implementou a **Parte 3** descrita em `PLANO-1.md`, dedicada ao
runtime usado pelo código C gerado, aos comandos COBOL de entrada e saída,
e aos arquivos necessários para executar os programas de exemplo.

O objetivo específico foi eliminar os recursos da Parte 3 que estavam
marcados como não implementados em `runtime/cobrt.c`:

- edição de campos numéricos;
- arquivos `LINE SEQUENTIAL`;
- comando `INSPECT`;
- função `REVERSE`;
- módulos externos e copybooks reconstruídos provisoriamente;
- arquivos de entrada e dados de exemplo.

## 2. Alterações realizadas

### 2.1 Edição numérica em `runtime/cobrt.c`

Foi implementada `cob_edit`, responsável por armazenar um `cob_num` em um
campo da categoria `COB_NUMERIC_EDITED`.

A implementação usa a máscara expandida fornecida pela semântica:

```text
ZZZ.ZZZ.ZZZ,ZZ
```

O campo recebe os dígitos do número, aplicando preenchimento, separadores e
casas decimais conforme a máscara da PIC.

Símbolos tratados:

- `Z` — zero supressor à esquerda;
- `9` — posição obrigatória de dígito;
- `*` — preenchimento com asterisco;
- `B` — espaço;
- `0` — zero literal;
- `/` — barra literal;
- `+` e `-` — sinais;
- `CR` e `DB` — símbolos finais de sinal;
- `$` — símbolo monetário literal;
- `.` e `,` — ponto ou vírgula, conforme `DECIMAL-POINT`.

A configuração global de `cob_init()` continua controlando o separador
decimal efetivo. Quando `DECIMAL-POINT IS COMMA` está ativo, `,` é utilizado
como ponto decimal e `.` é tratado como separador de agrupamento.

Essa implementação atende especialmente a máscara usada por `CAIXAREG`.

### 2.2 Campos numéricos editados

Ao editar o número:

1. o valor é convertido para a escala do campo editado;
2. dígitos altos além da capacidade são truncados;
3. o sinal negativo é reconhecido;
4. um vetor de dígitos é construído;
5. a máscara é percorrida da esquerda para a direita;
6. zeros à esquerda são suprimidos quando `Z` é usado;
7. o ponto decimal e os separadores são escritos na posição correta.

Campos sem máscara recebem espaços como inicialização segura.

### 2.3 Arquivos `LINE SEQUENTIAL`

As funções abaixo foram implementadas em `runtime/cobrt.c`:

- `cob_open`;
- `cob_close`;
- `cob_read`;
- `cob_write`.

#### `cob_open`

`cob_open` aceita os modos já previstos pela API:

- `COB_OPEN_INPUT`;
- `COB_OPEN_OUTPUT`;
- `COB_OPEN_EXTEND`;
- `COB_OPEN_IO`.

Eles são associados aos modos de `fopen`:

- leitura;
- escrita;
- extensão;
- leitura e escrita.

Se o arquivo já estiver aberto, ele é fechado antes da nova abertura. Isso
permite o comportamento usado por `CAD0005A`, em que o mesmo arquivo é aberto
primeiro como entrada e depois como saída.

Arquivos sem `FILE STATUS` provocam erro claro em caso de falha. Quando existe
um campo de status, o runtime grava o código e permite que o programa COBOL
continue a decisão.

#### `cob_close`

`cob_close` fecha o `FILE *` associado e atualiza o estado lógico do arquivo.
Quando existe `FILE STATUS`, tenta registrar sucesso ou falha no fechamento.

#### `cob_read`

`cob_read`:

1. verifica se o arquivo está aberto;
2. preenche o registro com espaços;
3. lê uma linha;
4. remove `\r` ou `\n`;
5. copia o conteúdo até o tamanho do registro;
6. informa sucesso ou fim de arquivo.

O retorno `1` representa registro lido. O retorno `0` representa fim de
arquivo ou ausência de dados.

Quando há `FILE STATUS`, são usados códigos correspondentes a fim de arquivo
e outros estados básicos.

#### `cob_write`

`cob_write` remove os espaços finais do registro e acrescenta uma quebra de
linha. Dessa forma, a escrita segue a semântica simplificada de
`LINE SEQUENTIAL`.

Erros de escrita são reportados pelo runtime. Campos `FILE STATUS`, quando
presentes, recebem um código de falha.

### 2.4 Handlers de arquivo

Em `codegen/file_statements.py` foram registrados os handlers para os nós:

- `Open`;
- `Close`;
- `Read`;
- `Write`;
- `Inspect`.

#### OPEN

Cada arquivo COBOL é convertido para uma chamada de `cob_open`, com o nome
correspondente ao objeto `cob_file` gerado pelo esqueleto do programa.

Exemplo conceitual:

```c
cob_open(&FILE_ARQUIVO_ENTRADA, COB_OPEN_INPUT);
```

Também foram feitas verificações de que o arquivo possui `SELECT` e `FD`.

#### READ

O handler de `READ` gera uma estrutura `if/else`:

- o sucesso usa o ramo `NOT AT END`;
- o fim usa o ramo `AT END`;
- o registro pode ser copiado para o destino de `INTO`;
- programas sem cláusula de fim geram apenas o `if`.

O registro efetivamente usado é o registro do FD do objeto `cob_file`,
mantendo a relação com a área de memória gerada para esse arquivo.

#### WRITE

O handler de `WRITE`:

- localiza o FD que contém o registro;
- aplica `FROM` como `cob_move`, quando existe;
- chama `cob_write` com o registro da área do arquivo.

#### Inspect

O handler suporta os modos expressos pela AST:

- `ALL`;
- `LEADING`;
- `CHARACTERS`.

Ele gera chamadas a `cob_inspect_tally` com a constante adequada e o
operando de padrão ou `NULL`, quando não há padrão.

### 2.5 `cob_inspect_tally`

Foi implementada a operação usada pelo `INSPECT ... TALLYING`.

Modos implementados:

- `COB_TALLY_ALL`: conta todas as ocorrências do padrão;
- `COB_TALLY_LEADING`: conta ocorrências iniciais;
- `COB_TALLY_CHARACTERS`: soma o tamanho completo do campo alvo.

O contador é obtido como número COBOL, incrementado pela quantidade encontrada
e armazenado de volta com `cob_store`.

Isso atende os usos de `CAD0002A`, como inspeção de `@`, espaços e caracteres.

### 2.6 `FUNCTION REVERSE`

Foi implementada `cob_func_reverse`.

O resultado é armazenado em um buffer temporário dentro do runtime e devolvido
como um campo alfanumérico temporário. A função:

- preserva o tamanho do campo;
- copia os bytes na ordem inversa;
- pode ser usada por `field_ptr` e pela expressão gerada pelo codegen.

O conteúdo temporário pode ser substituído pela próxima chamada a uma função
de mesmo tipo, seguindo o contrato já definido em `cobrt.h`.

### 2.7 Melhoria de `cob_accept`

`cob_accept` agora cobre o fim da entrada:

- campos numéricos recebem zeros;
- campos alfanuméricos recebem espaços;
- no caso de EOF, o programa não recebe dados indefinidos.

Essa alteração evita que campos permaneçam com estado inválido ao terminar a
entrada fornecida por arquivo `.stdin`.

### 2.8 Arquivos de apoio

Foram criadas as pastas:

- `test_programs/support/`;
- `test_programs/inputs/`.

#### Módulo externo `PROGDATA`

Foi criado `test_programs/support/progdata.c`.

O módulo registra `PROGDATA` no runtime por meio de um
`__attribute__((constructor))` e devolve uma data fixa:

- ano: `2026`;
- mês: `12`;
- dia: `08`.

O resultado é escrito no campo recebido na chamada COBOL. Isso torna a
execução reproduzível sem depender da data real do sistema.

#### Chamador `MAIN0002`

Foi criado `test_programs/MAIN0002.cbl` para permitir que o subprograma
`CAD0002A` seja exercitado como executável.

O chamador:

1. declara o registro reconstruído;
2. inicializa a quantidade de registros;
3. chama `CAD0002A` com `CALL`;
4. interrompe o programa.

O `Makefile` excluiu `CAD0002A.cbl` da compilação direta e passou a usar
`MAIN0002.cbl` como programa principal, vinculando `CAD0002A.cbl` como módulo
gerado extra.

#### Copybooks reconstruídos

Como os arquivos originais não foram fornecidos, foram criadas reconstruções
provisórias em `test_programs/copybooks/`:

- `COPY002A.cpy`;
- `COD001A.cpy`.

Elas foram derivadas dos campos efetivamente usados pelos programas.

Estas reconstruções não substituem os copybooks originais e devem ser
confirmadas pelo autor ou pelo professor antes de serem consideradas
definitivas.

#### Dados e entradas de exemplo

Foram criados arquivos `.dat` iniciais para os programas que usam entrada:

- `CADASTRO2.dat`;
- `CADAGENDA.dat`;
- `CADASTRO.dat`;
- `BIBLIOTECA.dat`.

Também foram criados arquivos `.stdin` em `test_programs/inputs/` para
programas com `ACCEPT` ou interação por menu.

Os arquivos atuais são dados mínimos de demonstração e não cobrem todos os
caminhos das rotinas interativas.

## 3. Integração no `Makefile`

O painel `make programs` foi ajustado para:

- não tentar compilar `CAD0002A.cbl` diretamente, pois ele é subprograma;
- adicionar `MAIN0002.cbl` ao conjunto de programas;
- passar todos os arquivos C de `test_programs/support/` às compilações;
- manter os módulos externos disponíveis em `make programs`.

O `Makefile` continua usando os arquivos de suporte por meio da variável
`SUPPORT`.

## 4. Validação realizada

Foi executada a suíte completa:

```bash
python -m unittest discover tests
```

Resultado:

- 74 testes encontrados;
- todos os 74 testes passaram após a instalação do GCC;
- a compilação e execução dos programas gerados foram exercitadas pela suíte.

Também foi tentado executar o painel dos sete programas com o compilador real.
Neste retry, todos os programas ainda falharam na geração C porque os handlers
reais da Parte 1 ainda não estão registrados no CLI. As mensagens encontradas
foram `comando Display ainda não implementado no gerador`, `comando Move ainda
não implementado no gerador` e situações equivalentes.

Também foi feita a análise semântica dos programas com os copybooks
reconstruídos:

- `PROG024A` reconheceu `COD001A-REGISTRO`;
- `CAD0002A` reconheceu `COPY002A-REGISTRO`;
- os layouts de LINKAGE e WORKING-STORAGE foram calculados corretamente.

## 5. Problemas conhecidos das alterações

### 5.1 Ambiente de build

O projeto deve ser compilado e validado em Linux com Python 3, GNU Make e GCC
compatível com GNU C11. Para os comandos e o estado atual, consulte
`ETAPA-3-5.md`.

### 5.2 Copybooks reconstruídos

Os campos inferidos podem não corresponder exatamente aos copybooks originais.
Em especial, podem existir diferenças de tamanho, reutilização de FILLER ou
modificadores de layout não representados nos fontes disponíveis.

Os arquivos devem ser substituídos pelos originais assim que forem obtidos.

### 5.3 Cobertura incompleta da edição numérica

Símbolos avançados ainda não estão completos:

- inserção flutuante;
- símbolos `P`;
- alguns detalhes de combinação de `Z`, `*`, `+` e `$`.

Os recursos necessários pelos sete programas estão implementados, mas a
concordância com GnuCOBOL ainda não foi comparada.

### 5.4 Arquivos sequenciais

A implementação atual cobre registros por linha, mas não oferece todos os
recursos de I/O COBOL:

- organização diferente de LINE SEQUENTIAL;
- validação avançada de formato;
- LOCK;
- operações I-O avançadas;
- todos os códigos de `FILE STATUS`.

## 6. O que falta para concluir o projeto

### 6.1 Implementar a Parte 1

A geração real dos comandos de dados ainda não está integrada ao código
principal. O projeto ainda possui stubs para a Parte 1 usados pelos testes da
Parte 2.

Faltam principalmente:

- handlers reais de `MOVE`;
- handlers reais de `ADD`, `SUBTRACT` e `COMPUTE`;
- `DISPLAY` e `ACCEPT`;
- `INITIALIZE`;
- expressões completas;
- melhorias de subscritos e ref-mod;
- checagens semânticas finalizadas.

Sem esses handlers reais, `make programs` não pode gerar executáveis corretos
para todos os programas.

### 6.2 Implementar ou finalizar a Parte 2

Também deve ser concluído o esqueleto gerador de C, incluindo a integração
completa de:

- `generate_c`;
- áreas de memória;
- campos estáticos;
- literais;
- objetos `cob_file`;
- `init_storage`;
- functions de sections e parágrafos;
- `main`;
- subprogramas;
- `PERFORM`;
- `IF` e `EVALUATE`;
- `GO TO`;
- `CALL`;
- `GOBACK`.

Alguns recursos já possuem base no projeto, mas precisam ser validados contra
todos os sete programas.

### 6.3 Preparar o ambiente Linux

Instale Python 3, GNU Make e GCC compatível com GNU C11. Os comandos de
validação são:

```bash
make runtime
make golden
make programs
make test
```

Esses comandos compilam o runtime e os programas, executam os testes e comparam
a saída golden de `CALCMD01`.

### 6.4 Obter os copybooks originais

É necessário obter:

- `COPY002A`;
- `COD001A`.

As reconstruções atuais devem ser substituídas e `CAD0002A` e `PROG024A`
devem ser testados novamente com os layouts originais.

### 6.5 Obter ou confirmar o `PROGDATA`

O módulo fornecido aqui é apenas um substituto reproduzível.

O original pode ter outras convenções de retorno ou formato de data. Deve ser
substituído ou validado pelo professor/autor.

### 6.6 Completar os testes dos sete programas

Os executáveis devem ser gerados e executados com entradas controladas:

1. `CALCMD01`;
2. `CAIXAREG`;
3. `CAD0004A`;
4. `BUSCA01A`;
5. `CAD0005A`;
6. `PROG024A`;
7. `CAD0002A`, por meio de `MAIN0002`.

Para cada programa, é necessário confirmar:

- geração do C;
- compilação sem erros;
- execução sem aborto;
- saída compatível;
- processamento correto dos arquivos;
- fim correto em EOF.

### 6.7 Conferir o comportamento com GnuCOBOL

Após instalar GnuCOBOL, os formatos e operações ambíguas devem ser validados,
especialmente:

- sinal em DISPLAY;
- campos com `V`;
- vírgula decimal;
- PIC editadas;
- divisão por zero;
- truncamento e estouro;
- MOVE alfanumérico para numérico;
- `ACCEPT`;
- `INSPECT`;
- `LINE SEQUENTIAL`.

### 6.8 Atualizar a documentação

É necessário ampliar o README com:

- requisitos;
- instalação de GCC;
- uso de `--symbols`;
- uso de `--c`;
- criação de executáveis;
- vínculo com módulos externos;
- copybooks;
- arquivos de entrada;
- uso de `make programs`.

### 6.9 Executar e interpretar o painel final

Quando GCC e todas as partes forem concluídas, o projeto estará pronto para o
critério principal:

```bash
make programs
```

Os sete programas esperados devem aparecer como `OK`.

As saídas não precisam ser idênticas a um programa externo em todos os detalhes
não definidos pelo plano, mas não podem causar abortos do runtime, falhas de
geração ou falhas de compilação.

## 7. Resumo final da Etapa 3

A Etapa 3 deixou o runtime preparado para:

- edição numérica;
- arquivos sequenciais por linha;
- leitura e escrita;
- reabertura de arquivos;
- `INSPECT`;
- `REVERSE`;
- módulos externos;
- EOF em `ACCEPT`;
- execução reproduzível com dados e arquivos de apoio.

O GCC está instalado e a suíte passou. O principal elemento pendente ainda
externo à infraestrutura da Parte 3 é a integração completa dos handlers reais
das Partes 1 e 2 no CLI. Além disso, os copybooks originais continuam sendo
necessários para substituir as reconstruções provisórias e concluir a
validação dos sete programas.
