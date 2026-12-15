set pagination off
set architecture i386:x86-64
target remote :1234
handle SIGURG nostop noprint pass
set language c
break *count_refunds
python
import gdb
def reg(name):
    return int(gdb.parse_and_eval("$"+name)) & ((1<<64)-1)
def saved():
    return [reg(r) for r in "rbx rbp r12 r13 r14 r15".split()]
for n,answer in [(4,2),(2,1),(0,0)]:
    gdb.execute("continue",to_string=True)
    s=reg("rsp")
    ret=int.from_bytes(gdb.selected_inferior().read_memory(s,8),"little")
    assert s%16==8 and reg("rsi")==n
    if n==4: a=reg("rdi")
    assert reg("rdi")== (a if n else 0)
    print("IN count_refunds RDI=%#x RSI=%d RSP=%#x [RSP]=%#x"%(reg("rdi"),n,s,ret))
    if n: gdb.execute("x/%dug $rdi"%n)
    gdb.execute("x/i %#x"%ret)
    before=saved()
    print("RBX RBP R12-R15:", *map(hex,before))
    gdb.execute("tbreak *%#x"%ret,to_string=True)
    gdb.execute("continue",to_string=True)
    print("OUT RIP=%#x RAX=%d RSP=%#x preserved=%s"%(reg("rip"),reg("rax"),reg("rsp"),saved()==before))
    assert reg("rip")==ret and reg("rax")==answer and reg("rsp")==s+8 and saved()==before
end
continue
