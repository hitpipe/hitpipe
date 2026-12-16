set print frame-arguments none
break format_rfc3339.go:158
break format.go:1283 if mm == 60
break input.go:71
continue
bt 4
frame 0
print b
set language c
x/25cb b.array
set language auto
continue
bt 4
info breakpoints 2
print hr
print mm
print ss
next
print zoneOffset
continue
bt 5
disable
continue
