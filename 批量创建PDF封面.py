import sys, fitz
import os
import datetime
 
def pyMuPDF_fitz(path,savepath, pdfname):
    if os.path.exists(pdfname+'.jpg'):#判断存放图片的文件夹是否存在
        print("【已存在】目录/名称：%s/%s "%(path,pdfname))
        return False
    print("目录/名称：%s/%s"%(path,pdfname))
    pdfDoc = fitz.open(path+'/'+pdfname+'.pdf')
    page = pdfDoc[0]
    rect = page.rect
    rotate = int(0)
    zoom_y=500/rect[3]
    zoom_x=zoom_y
    mat = fitz.Matrix(zoom_x, zoom_y)
    pix = page.getPixmap(matrix=mat, alpha=False)
    pix.writeImage(savepath+'/'+pdfname+'.jpg')#将图片写入指定的文件夹内
    pdfDoc.close()
        
   
if __name__ == "__main__":
    while True:
        path=input('输入PDF目录:')
        savepath=input('输入封面保存位置:')
        if not os.path.exists(path) or not os.path.exists(savepath):
            continue
        dirlist=os.listdir(path)
        for d in dirlist:
            if '.pdf' in d:
                pyMuPDF_fitz(path,savepath, d.replace('.pdf',''))
