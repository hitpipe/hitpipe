set pagination off
set architecture i386:x86-64
target remote :1234
handle SIGURG nostop noprint pass
break eligibility.go:87
break eligibility.go:121
break eligibility.go:122
break eligibility.go:128
break eligibility.go:149
break main.go:54
continue
bt 3
p *f.SessionCreatedAt
p f.CompletedAt
p now
continue
printf "created - completed = %lld s, created - now = %lld s\n", f.SessionCreatedAt.ext-f.CompletedAt.ext, f.SessionCreatedAt.ext-now.ext
continue
python
while not gdb.selected_frame().name().endswith("main.run"):
    gdb.execute("continue")
end
python
for field in ("Status", "Reason"):
    value=gdb.parse_and_eval("r."+field)
    print(field, value["str"].string(length=int(value["len"])))
end
continue
