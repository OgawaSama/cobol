# Compilador de COBOL

![Python](https://img.shields.io/badge/python-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54)

## Proposta

Implementação de um compilador de COBOL em Python para a matéria _ACH2087 - Construção de Compiladores (2026)_

O ambiente de desenvolvimento e validação esperado é Linux. É necessário
Python 3, GNU Make e GCC compatível com GNU C11.

## Uso

O compilador oferece análise léxica, sintática e semântica, geração de C e
compilação para executável:

```bash
# Lista de tokens (linha:coluna, tipo, valor)
python3 cobol.py -i test_programs/CALCMD01.cbl --tokens

# Árvore sintática (AST)
python3 cobol.py -i test_programs/CALCMD01.cbl --ast

# Tabela de símbolos e layout
python3 cobol.py -i test_programs/CALCMD01.cbl --symbols

# C gerado
python3 cobol.py -i test_programs/CALCMD01.cbl --c -o build/CALCMD01.c

# Compila para executável
python3 cobol.py -i test_programs/CALCMD01.cbl -o build/CALCMD01

# Pasta extra de copybooks (pode repetir)
python3 cobol.py -i programa.cbl --ast -I caminho/dos/copybooks

# Vincula fontes C ou subprogramas COBOL
python3 cobol.py -i test_programs/PROG024A.cbl \
  -l test_programs/support/progdata.c -o build/PROG024A
```

Erros de compilação incluem a linha quando disponível e fazem o programa sair
com código 1.

## Estrutura do repositório

```
cobol/
├── cobol.py        # Programa principal (CLI)
├── lexer/          # Pré-processador (formato fixo, COPY) e analisador léxico
├── parser/         # AST (ast.py, contrato entre as etapas) e parser
├── test_programs/  # Programas COBOL alvo do compilador (+ copybooks/)
├── exemplos/       # Inputs de COBOL de exemplo (outro repo)
├── tests/          # Testes automatizados
```

## Testes

```bash
python3 -m unittest discover tests
make runtime
make golden
make programs
make test
```

`make programs` gera os executáveis de demonstração; `CAD0002A` é exercitado
por meio de `MAIN0002`. Os copybooks incluídos e o módulo `PROGDATA` são
reconstruções de demonstração, não os arquivos originais.

Execute os alvos de build em Linux.

![cachorrinho](cachorro_helice_gif.gif)
