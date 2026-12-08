# Compilador de COBOL

![Python](https://img.shields.io/badge/python-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54)

## Proposta

Implementação de um compilador de COBOL em Python para a matéria _ACH2087 - Construção de Compiladores (2026)_

## Uso

Por enquanto o compilador faz a análise léxica e sintática:

```bash
# Lista de tokens (linha:coluna, tipo, valor)
python cobol.py -i test_programs/CALCMD01.cbl --tokens

# Árvore sintática (AST)
python cobol.py -i test_programs/CALCMD01.cbl --ast

# Grava a saída num arquivo
python cobol.py -i test_programs/CALCMD01.cbl --ast -o output.txt

# Pasta extra de copybooks (pode repetir)
python cobol.py -i programa.cbl --ast -I caminho/dos/copybooks
```

Erros léxicos e sintáticos são mostrados com linha e coluna, e o programa sai com código 1.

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
python -m unittest discover tests
```

![cachorrinho](cachorro_helice_gif.gif)
