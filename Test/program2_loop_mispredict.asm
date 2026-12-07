; Program 2: loop with branch misprediction
; Two-iteration loop with a backward BEQ; mispredicted back-edge flushes the speculative STORE.
; start: 0
; data:  program2_loop_mispredict_mem.txt
; expected (hand-traced, see program2_loop_mispredict_expected.out): 23 cycles, IPC 0.3913, misprediction 50.00 %

# Test 2: 2-iteration loop with backward BEQ label & misprediction recovery
LOAD  R4, 10(R0)
LOAD  R5, 11(R0)
LOOP:
ADD   R3, R3, R5
ADD   R2, R2, R4
BEQ   R2, R4, LOOP
STORE R3, 12(R0)
