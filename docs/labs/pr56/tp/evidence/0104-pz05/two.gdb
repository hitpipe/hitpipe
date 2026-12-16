set print frame-arguments none
break format.go:1283 if mm == 60
continue
info breakpoints 1
print hr
print mm
next
print zoneOffset
disable
continue
