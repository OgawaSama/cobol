       IDENTIFICATION DIVISION.
       PROGRAM-ID. DISPTEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9(03)V99 VALUE 12.5.
       01 B PIC S9(03)V99 VALUE -12.5.
       01 C PIC S9(03)V99 VALUE 12.5.
       01 D PIC S9(03) VALUE -7.
       01 E PIC 9(03) VALUE 7.
       01 F PIC 9(05) COMP VALUE 42.
       01 G PIC V99 VALUE 0.05.
       01 H PIC 9(03)V99 VALUE 0.
       01 I PIC ZZ9.99.
       01 J PIC -ZZ9.99.
       01 M PIC S9(03)V99 VALUE -3.5.
       01 N PIC S9(02) VALUE 0.
       01 K PIC S9(03)V99 VALUE 0.
       01 L PIC X(5) VALUE 'AB'.
       PROCEDURE DIVISION.
       P1.
           DISPLAY 'A=' A
           DISPLAY 'B=' B
           DISPLAY 'C=' C
           DISPLAY 'D=' D
           DISPLAY 'E=' E
           DISPLAY 'F=' F
           DISPLAY 'G=' G
           DISPLAY 'H=' H
           MOVE 3.5 TO I
           DISPLAY 'I=' I
           MOVE M TO J
           DISPLAY 'J=' J
           DISPLAY 'K=' K
           DISPLAY 'L=' L '|'
           DISPLAY 3.5
           DISPLAY 'M=' M
           DISPLAY 'N=' N
           DISPLAY 'LIT' 7
           STOP RUN.
