       IDENTIFICATION DIVISION.
       PROGRAM-ID. FEATARITH.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9(04)V99 VALUE 12.
       01 B PIC 9(04)V99 VALUE 3.
       01 C PIC 9(04)V99 VALUE 0.
       01 D PIC 9(02) VALUE 0.
       01 R PIC 9(04) VALUE 0.
       01 Q PIC 9(04) VALUE 0.
       01 S PIC 9(02) VALUE 95.
       01 Z PIC 9(02) VALUE 0.
       01 T PIC S9(04) VALUE -7.
       01 WRK-DATA PIC 9(08) VALUE 20261209.
       01 WRK-CHAR PIC X VALUE 'A'.
       PROCEDURE DIVISION.
       P1.
           MULTIPLY A BY B
           DISPLAY 'B=' B
           MULTIPLY 2 BY A GIVING C
           DISPLAY 'A=' A ' C=' C
           MULTIPLY A BY B GIVING C
           DISPLAY 'C=' C
           DIVIDE 4 INTO A
           DISPLAY 'A=' A
           DIVIDE A BY 5 GIVING C
           DISPLAY 'C=' C
           DIVIDE 7 INTO 50 GIVING Q REMAINDER R
           DISPLAY 'Q=' Q ' R=' R
           DIVIDE 50 BY 7 GIVING Q REMAINDER R
           DISPLAY 'Q=' Q ' R=' R
           DIVIDE 3 INTO 10 GIVING C ROUNDED
           DISPLAY 'C=' C
           DIVIDE 3 INTO 10 GIVING D ROUNDED
           DISPLAY 'D=' D
           DIVIDE 3 INTO 10 GIVING D
           DISPLAY 'D=' D
           COMPUTE D ROUNDED = 10 / 4
           DISPLAY 'D=' D
           COMPUTE D = 10 / 4
           DISPLAY 'D=' D
           ADD 10 TO S
               ON SIZE ERROR DISPLAY 'ESTOURO S=' S
               NOT ON SIZE ERROR DISPLAY 'OK S=' S
           END-ADD
           MOVE 50 TO S
           ADD 10 TO S
               ON SIZE ERROR DISPLAY 'ESTOURO S=' S
               NOT ON SIZE ERROR DISPLAY 'OK S=' S
           END-ADD
           DIVIDE Z INTO 10 GIVING D
               ON SIZE ERROR DISPLAY 'DIV ZERO D=' D
           END-DIVIDE
           MULTIPLY 100 BY S
               ON SIZE ERROR DISPLAY 'MUL ESTOURO S=' S
           END-MULTIPLY
           COMPUTE D = FUNCTION MOD(17 5)
           DISPLAY 'MOD=' D
           COMPUTE D = FUNCTION MOD(T 5)
           DISPLAY 'MOD-NEG=' D
           COMPUTE D = FUNCTION REM(T 5)
           DISPLAY 'REM-NEG=' D
           COMPUTE R = FUNCTION INTEGER-OF-DATE(WRK-DATA)
           DISPLAY 'IOD=' R
           COMPUTE R = FUNCTION ORD(WRK-CHAR)
           DISPLAY 'ORD=' R
           COMPUTE R = FUNCTION LENGTH(WRK-DATA)
           DISPLAY 'LEN=' R
           COMPUTE R = FUNCTION ABS(T)
           DISPLAY 'ABS=' R
           IF FUNCTION MOD(R 7) = 0 DISPLAY 'MULT7' ELSE
              DISPLAY 'NAO MULT7' END-IF
           STOP RUN.
