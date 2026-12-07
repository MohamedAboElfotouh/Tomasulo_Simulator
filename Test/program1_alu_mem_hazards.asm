; Program 1: ALU and memory hazards
; Out-of-order completion, WAR/WAW renaming, CDB conflicts, LOAD waiting for an older STORE.
; start: 0
; data:  program1_alu_mem_hazards_mem.txt
; expected (hand-traced, see program1_alu_mem_hazards_expected.out): 29 cycles, IPC 0.2759, misprediction n/a (no branches)

; Test 1: OOO execution, WAR/WAW renaming, CDB tie-breaking, Load-after-Store stall
LOAD  R1, 0(R0)
LOAD  R2, 1(R0)
MUL   R3, R1, R2
SUB   R4, R1, R2
NOR   R1, R4, R0
ADD   R4, R2, R2
STORE R4, 2(R0)
LOAD  R5, 2(R0)
