# Copybooks

O lexer procura copybooks (`COPY NOME.`) na pasta do programa e nesta pasta, com as extensões `.cpy`, `.cbl`, `.cob` ou sem extensão.

Ainda faltam os originais de:

- `COPY002A` — usado por `CAD0002A.cbl` (área de LINKAGE com `COPY002A-REGISTRO`).
- `COD001A` — usado por `PROG024A.cbl` (`COD001A-REGISTRO`, com a data devolvida pelo `PROGDATA`).

Enquanto eles não chegam, esses dois programas falham com `copybook ... não encontrado` e os testes correspondentes são pulados.
