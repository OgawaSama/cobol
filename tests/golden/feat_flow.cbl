       IDENTIFICATION DIVISION.
       PROGRAM-ID. FEATFLOW.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 I PIC 9(02) VALUE 0.
       01 J PIC 9(02) VALUE 0.
       PROCEDURE DIVISION.
       0000-MAIN SECTION.
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 10
               IF I = 3
                   EXIT PERFORM CYCLE
               END-IF
               IF I = 6
                   EXIT PERFORM
               END-IF
               DISPLAY 'I=' I
           END-PERFORM
           DISPLAY 'FIM I=' I
           MOVE 0 TO J
           PERFORM UNTIL J > 20
               ADD 1 TO J
               IF J = 2 EXIT PERFORM CYCLE END-IF
               IF J = 4 EXIT PERFORM END-IF
               DISPLAY 'J=' J
           END-PERFORM
           PERFORM 0100-PARAG
           PERFORM 0200-SEC
           STOP RUN.
       0100-PARAG SECTION.
       0100-A.
           DISPLAY 'A1'
           EXIT PARAGRAPH
           DISPLAY 'A2'.
       0100-B.
           DISPLAY 'B1'.
       0200-SEC SECTION.
           DISPLAY 'S1'
           EXIT SECTION
           DISPLAY 'S2'.
