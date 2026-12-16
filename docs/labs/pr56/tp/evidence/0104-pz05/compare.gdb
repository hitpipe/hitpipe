set print frame-arguments none
break input.go:68
continue
bt 5
info locals
print d
print &d
info frame
disassemble /r $pc,$pc+36
disable 1
continue
