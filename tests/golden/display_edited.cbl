       IDENTIFICATION DIVISION.
       PROGRAM-ID. EDTEST.
       ENVIRONMENT DIVISION.
       CONFIGURATION SECTION.
       SPECIAL-NAMES.
           DECIMAL-POINT IS COMMA.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 V1 PIC S9(07)V99 VALUE 0.
       01 V2 PIC S9(07)V99 VALUE 0.
       01 V3 PIC 9(07)V99 VALUE 0.
       01 V4 PIC 9(07)V99 VALUE 0.
       01 E1 PIC ZZZ.ZZ9,99.
       01 E2 PIC ZZZ.ZZ9,99-.
       01 E3 PIC 999.999,99.
       01 E4 PIC ***.**9,99.
       01 E5 PIC ZZ9,99CR.
       01 E6 PIC ZZ9,99DB.
       01 E7 PIC +ZZ9,99.
       01 E8 PIC ZZZ9.
       01 E9 PIC 99B99.
       01 E10 PIC 99/99.
       01 E11 PIC $ZZ9,99.
       PROCEDURE DIVISION.
       P1.
           COMPUTE V1 = 123456789 / 100
           COMPUTE V2 = -4550 / 100
           COMPUTE V4 = 7 / 100
           MOVE V1 TO E1 DISPLAY '1[' E1 ']'
           MOVE V2 TO E1 DISPLAY '2[' E1 ']'
           MOVE V3 TO E1 DISPLAY '3[' E1 ']'
           MOVE V4 TO E1 DISPLAY '4[' E1 ']'
           MOVE V2 TO E2 DISPLAY '5[' E2 ']'
           MOVE V1 TO E2 DISPLAY '6[' E2 ']'
           MOVE V1 TO E3 DISPLAY '7[' E3 ']'
           MOVE V4 TO E4 DISPLAY '8[' E4 ']'
           MOVE V3 TO E4 DISPLAY '9[' E4 ']'
           MOVE V2 TO E5 DISPLAY '10[' E5 ']'
           MOVE V1 TO E5 DISPLAY '11[' E5 ']'
           MOVE V2 TO E6 DISPLAY '12[' E6 ']'
           MOVE V2 TO E7 DISPLAY '13[' E7 ']'
           MOVE V1 TO E7 DISPLAY '14[' E7 ']'
           MOVE V1 TO E8 DISPLAY '15[' E8 ']'
           MOVE V3 TO E8 DISPLAY '16[' E8 ']'
           MOVE 1234 TO E9 DISPLAY '17[' E9 ']'
           MOVE 1234 TO E10 DISPLAY '18[' E10 ']'
           MOVE V4 TO E11 DISPLAY '19[' E11 ']'
           DISPLAY 'V1=' V1 ' V2=' V2 ' V4=' V4
           STOP RUN.
