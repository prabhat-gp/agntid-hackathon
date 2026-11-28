# python3 sheet.py <dir> : tiles every still (t*.png / t*.jpg) in <dir> into <dir>/sheet.jpg (2 columns, 960 px each) with macOS's own tools.
import subprocess, sys, os, glob
d = sys.argv[1]; files = sorted(glob.glob(f"{d}/t*.jpg") + glob.glob(f"{d}/t*.png"), key=lambda f: float(os.path.basename(f)[1:-4]))
html = "<html><body style='margin:0;background:#333;display:grid;grid-template-columns:960px 960px;gap:6px;width:1926px'>" + "".join(
  f"<div style='position:relative'><img src='file://{os.path.abspath(f)}' style='width:960px;display:block'><b style='position:absolute;left:8px;top:6px;background:#000;color:#fff;font:20px monospace;padding:2px 6px'>{os.path.basename(f)[1:-4]}s</b></div>" for f in files) + "</body></html>"
open(f"{d}/sheet.html", "w").write(html)
rows = (len(files) + 1) // 2
subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--hide-scrollbars", f"--screenshot={os.path.abspath(d)}/sheet.png", f"--window-size=1926,{rows*546}", "--allow-file-access-from-files", f"file://{os.path.abspath(d)}/sheet.html"], capture_output=True)
subprocess.run(["sips", "-s", "format", "jpeg", "-Z", "1600", f"{d}/sheet.png", "--out", f"{d}/sheet.jpg"], capture_output=True)
print(f"{d}/sheet.jpg")
