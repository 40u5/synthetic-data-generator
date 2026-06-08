# VHS tape — render with `vhs demo.tape`
# https://github.com/charmbracelet/vhs

Output demo.gif
Set FontSize 14
Set Width 1100
Set Height 700
Set Theme "Dracula"
Set Padding 20
Set TypingSpeed 25ms
Set Shell "bash"

# 1. Generate
Type "synthbank generate --customers 1000 --months 3 --seed 42"
Enter
Sleep 40s

# 2. Mask (PySpark)
Type "clear"
Enter
Sleep 500ms
Type "synthbank mask"
Enter
Sleep 65s

# 3. Subset 1%
Type "clear"
Enter
Sleep 500ms
Type "synthbank subset --pct 1 --seed 7 --out ./output/demo"
Enter
Sleep 4s

# 4. Status
Type "synthbank status"
Enter
Sleep 4s

# 5. API
Type "curl -s http://localhost:8000/test-data/customers/1?recent_txns=2 | jq"
Enter
Sleep 8s
