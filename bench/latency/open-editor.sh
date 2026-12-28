f="$PWD/bench/results/KVM-wheel-check.rtf"
.venv/bin/python - <<'PY'
with open("bench/results/KVM-wheel-check.rtf","w") as f:
 print(r"{\rtf1\ansi{\fonttbl{\f0 Menlo;}}\f0\fs34",file=f)
 for i in range(60):
  print(f'{i+1:03}  '+['Lemon','Piano','Tiger','Garden','Forest','Paper','Window'][i%7]+f'  {(i*7919)%10000:04}'+(r'\par' if i<59 else ''),file=f)
 print("}",file=f)
PY
osascript - "$f" <<'OSA'
on run argv
tell application "TextEdit"
 open (POSIX file (item 1 of argv))
 delay 0.35
 set bounds of window 1 to {675,360,1053,755}
 delay 0.35
 set bounds of window 1 to {675,360,1053,755}
 return bounds of window 1
end tell
end run
OSA
