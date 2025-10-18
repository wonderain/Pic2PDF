import os
currentworkdir = os.path.dirname(__file__)
print(currentworkdir)
cmd = 'pyinstaller -F '+currentworkdir+'/pic2pdf.py -w '
res = os.popen(cmd)
output_str = res.read()   # 获得输出字符串
print(output_str)
input()
