# Nur bei angehaltenem, noch lebendem Inferior einen Stack ausgeben.
# Bei regulärem Ende erhält --return-child-result den Prozess-Exitcode.
python
if gdb.selected_inferior().threads():
    gdb.execute("backtrace 40")
end
