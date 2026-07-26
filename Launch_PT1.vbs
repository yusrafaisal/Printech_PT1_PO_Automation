Set sh = CreateObject("WScript.Shell")
sh.Run """C:\PyPortable\python.exe"" """ & Chr(34) & CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName) & "\gui.py" & Chr(34), 0, False
