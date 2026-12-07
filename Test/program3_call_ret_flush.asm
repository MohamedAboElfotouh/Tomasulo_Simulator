; Program 3: CALL/RET and deep flush
; Start address 100, CALL/RET subroutine, forward BEQ that flushes four speculative instructions.
; start: 100
; data:  program3_call_ret_flush_mem.txt
; expected (hand-traced, see program3_call_ret_flush_expected.out): 27 cycles, IPC 0.3333, misprediction 100.00 %

// Test 3: Non-zero start PC (100), CALL/RET subroutine, forward BEQ flush
LOAD  R2, 10(R0)
LOAD  R3, 11(R0)
CALL  COMPUTE
STORE R4, 12(R0)
BEQ   R0, R0, DONE
ADD   R7, R2, R3
COMPUTE:
SUB   R4, R2, R3
NOR   R5, R4, R0
RET
DONE:
ADD   R6, R4, R5
