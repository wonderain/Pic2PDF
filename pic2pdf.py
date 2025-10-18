import traceback
from tkinter import *
import win32api,win32con
from threading import Thread
import os
import fitz
from PIL import Image
from PIL import ImageFile
# 设置可以读写被压缩的图片
#ImageFile.LOAD_TRUNCATED_IMAGES = True
from filetype import guess
import random
import time
import re
import configparser
from Cn2n import cn2n,isallupnum
from natsort import ns, natsorted
import tempfile
from io import BytesIO
import shutil
# 初始化
initminpicnum=5
initsavepath='pdf'
initminramsize=512*1024
initcolorimgquality=90
initre='\[\S+\] \S+'
#　写入初始设置
def writeinformation(f):
    f.write('#本文件为配置文件\n#minpicnum为设置文件夹内图片的最少数目的判定\n#savepath为设置PDF保存的路径')
    f.write('\n#minramsize为设置单图片压缩到的最小体积，单位b\n#colorimgquality为设置彩色图片的最低压缩质量(上限99，ciq=10大约会压缩到原来的1/5)')
    f.write('\n#re为设置自动匹配的文件夹名称格式，若符合re则选为生成的PDF名称\n#showsettings为是否在打开软件时候出现设置画面，Y/N分别为开启/关闭，默认开启')
    f.write('\n#以下为程序说明：\n#1、本程序会自动检索输入的目录文件夹内的所有子文件夹，并将内置图片大于minpicnum的文件夹内所有图片制作成PDF')
    f.write('\n#2、在制作PDF前需要手动整理好图片的顺序，WINDOWS系统最好全选所有图片并对第一张图片重命名为“1”')
    f.write('\n#pdf的名称判定方法：\n#找到符合re值的文件夹A，在此文件夹下级目录找到的、制作的PDF将被命名为A；\n#否则取上级目录文件夹名为PDF名称')
def writeinitsettings():
    cf = configparser.ConfigParser()
    cf["settings"] = {'minpicnum': initminpicnum, 'savepath': initsavepath, 'minramsize': initminramsize,
                      'colorimgquality': initcolorimgquality, 're': initre, 'showsettings': 'Y'}
    with open("config.ini", 'w') as f:
        cf.write(f)
        writeinformation(f)

if not os.path.exists("config.ini"):
    writeinitsettings()
if not os.path.exists('log'):
    os.mkdir('log')
cf=configparser.ConfigParser()
cf.read("config.ini")
global minpicnum #文件夹内包含的最低图片数量
minpicnum=int(cf.get("settings","minpicnum"))
global savepath #设置pdf保存地址
savepath=cf.get("settings","savepath")
global stopflag # 用于防止程序终止后仍访问TCL的报错，但是并没有用
stopflag=False
global minramsize
minramsize=int(cf.get("settings","minramsize"))
global colorimgquality
colorimgquality=int(cf.get("settings","colorimgquality"))
global match
match=cf.get("settings","re")
global showsettings
try:
    showsettings=cf.get("settings","showsettings")
except:
    cf.set("settings","showsettings","Y")
    with open("config.ini", "w") as f:
        cf.write(f)
        writeinformation(f)
    showsettings = 'Y'
global processpic #当前所在操作的图片名
processpic=False
global pdf
pdf=False
if not os.path.exists(savepath):
    os.mkdir(savepath)
# 悬停标志，每次分进度更新后检测
global hangflag
hangflag=False
# 停止标志写在gui函数内
# 时间暂托，用于记录悬停的时长，悬停后为它增加，使用后重置为0
global hangtime
hangtime=0
# 输入窗口大小，返回窗口在屏幕正中间的坐标
def beinmid(gui, w, h):
    winw = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
    winh = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
    return str(w) + "x" + str(h) + "+" + str(int((winw - w) / 2)) + "+" + str(int((winh - h) / 2))

#中介函数，*K调用的是位置实参，使用函数时各参数位置需要一一对应，而**K则是关键实参，输入函数时需要输入字典形式，无需与位置对应
def adaptor(fun,*k):
    return lambda event, fun=fun, k=k: fun(event, *k)

#将函数打包进线程，解决等待requests的时间过长tk卡住的问题
def threadit(func, *args):
    # 创建
    t = Thread(target=func, args=args)
    t.setDaemon(True)
    # 启动
    t.start()

# 判断是否为有色图像(标准:RGB模式下R=G=B则为灰度图片),若发生错误则直接默认为非有色图
def is_color_image(im):
    try:
        pix=im.convert('RGB')
    except:
        return False
    width=im.size[0]
    height=im.size[1]
    is_color=False
    dwidth=int(width/200)-1
    dheight=int(height/200)-1
    for time in range(5):
        # 选取的矩阵位置
        xw= random.randint(30,70)
        yh= random.randint(30,70)
        # 起始矩阵点位
        sx=(xw-1)*dwidth
        sy=(yh-1)*dheight
        for x in range(sx,sx+5):
            for y in range(sy,sy+5):
                r,g,b=pix.getpixel((x,y))
                r=int(r)
                g=int(g)
                b=int(b)
                if max(r,g,b)-min(r,g,b)<15:
                    pass
                else:
                    is_color=True
                    return is_color
    return is_color

# 自然排序
def order(flist):
   return natsorted(flist,alg=ns.PATH)#要加alg=ns.PATH参数才和windows系统名称排序一致

# 根据路径返回最末尾的文件夹名称
def getdirname(path):
    # 最末尾地址分割号引索,同时检索'/'和'\\'，选取更大的一个
    index1=path.rfind('/')
    index2=path.rfind('\\')
    if index1>index2:
        index=index1
    else:
        index=index2
    pdfname=path[index+1:]
    return pdfname

# 判断是否为图片格式
def isimage(path):
    # 报错则肯定不是
    try:
        if 'image' not in guess(path).mime :
            #print('\t'+pic+'不是图片')
            return False
    except:
        return False
    return True

# 历遍函数
def throughall(path,pdfname):
    global minpicnum
    global dir_name
    # 检测目录名有[]的固定格式则选用其为pdfname,历遍中只选用第一个遇到的固定格式
    if not pdfname:
        dirname=getdirname(path)
        global match
        if re.search(match,dirname):
            pdfname=dirname

    # 下级目录列表
    nextpathlist=os.listdir(path)
    for nextpath in nextpathlist:
        if os.path.isdir(path+'/'+nextpath):
            throughall(path+'/'+nextpath,pdfname)
    # 判断文件夹内有多少文件，判断图片数量
    if len(nextpathlist)>=minpicnum:
        piccount=0
        for nextpath in nextpathlist:
            # 判断是否为图片,是则给piccount+1
            if isimage(path+'/'+nextpath):
                piccount+=1
            if piccount>=minpicnum:
                break
        # 若图片数量达标则记录在案
        if piccount>=minpicnum:
            if not pdfname: # 如果还是没取到名字，那就以上一级目录为名
                pdfname=getdirname(path)
            dir_name.append([path,pdfname])

# 从右侧开始寻找数字，返回除去数字的字符串和数字
def rnum(s):
    for i in range(len(s)):
        if not 48<=ord(s[-1 - i])<=57 or isallupnum(s[-1 - i]):  #　不是数字则停止搜索　，不使用str.isnum是因为＇²＇也算一个数字，但是无法int化
            if i != 0:
                return s[:-1 - i+1], cn2n(s[-1 - i+1:])
            else:
                break
    return False
# 查找有无第一种系列名称构成，result 返回为系列名和编号
def ifserious(s):
    r = re.search('(第(\d+|[1234567890ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ一二三四五六七八九十壹壱贰弐叁参參肆伍陆陸柒漆捌玖拾]+)[卷巻章])|(Vol.\d+)', s)
    if r != None:
        result = s[:r.span()[0]], cn2n(r.group().replace('第', '').replace('卷', '').replace('章', '').replace('巻', '').replace('Vol.',''))
        #print(s,r.group().replace('第', '').replace('卷', '').replace('章', '').replace('巻', ''))
    else:
        r=re.search('[上中下][卷巻章]', s)
        if r!=None:
            szsdict={'上':1,'中':2,'下':3}
            result= s[:r.span()[0]],szsdict[r.group().replace('卷', '').replace('章', '').replace('巻', '')]
        else:
            r=re.search('([上中下]\s?)$',s)
            if r!=None:
                szsdict = {'上': 1, '中': 2, '下': 3}
                for k,v,in szsdict.items():
                    if k in r.group():
                        num=v
                        break
                result = s[:r.span()[0]], v
            else:
                result = rnum(s)
    return result
# 　第二种判断依据：两个pdfname相同的情况【但是第二种情况应该先第一种情况进行运算】
def samepdfname():
    outdict={}
    global dir_name
    dncopy = dir_name[:]
    tempdict = {}
    # 第一步，先取出所有pdfname相同的项目，把它们的dirpath以list形式放到tempdict
    for numi, i in enumerate(dncopy):
        if i not in dir_name:
            continue
        pdfnamei = i[1]
        for numj, j in enumerate(dncopy[numi + 1:]):
            if j not in dir_name:
                continue
            pdfnamej = j[1]
            if pdfnamei == pdfnamej:
                # 　如果ｔｅｍｐｄｉｃｔ内没有该名称，则新建一个键，存入列表
                if pdfnamej in tempdict:
                    tempdict[pdfnamei].append(j[0])
                    dir_name.remove(j)
                else:
                    tempdict[pdfnamei] = [i[0], j[0]]
                    dir_name.remove(i)
                    dir_name.remove(j)
    if len(tempdict) == 0:
        return outdict
    # 第二步，排序，输出outdict
    for pdfname, dirlist in tempdict.items():
        orderlist=dirlist[:]
        orderlist.sort()
        templist=[]
        for o in orderlist:
            for dir in dirlist:
                if o==dir:
                    templist.append(dir)
                    break
        outdict[pdfname]=templist
    return outdict
#　第一种判定：在dir_name中找到符合系列名称的内容,输出的outdict结构：{系列名1:[一号文件夹，二号文件夹]}
def findserious():
    outdict=samepdfname()    #　先进行第二种判断
    global dir_name
    exlist=[] # 用于存放已经被排除的不符合系列名构成的内容
    dncopy = dir_name[:]
    for num, i in enumerate(dncopy):
        if i not in dir_name or i in exlist:
            continue
        result=ifserious(i[1])
        if not result:
            exlist.append(i)
            continue
        else:
            pdfname, order = result
        ilist = [[i[0], order]]  # 每个i会自立一个列表，用于存放整个系列
        for index, j in enumerate(dncopy[num + 1:]):
            if j not in dir_name or j in exlist:
                continue
            result = ifserious(j[1])
            if not result:
                exlist.append(j)
                continue
            else:
                # 判断两者提取出的名称是否相同
                if result[0].replace(' ','') == pdfname.replace(' ',''):
                    ilist.append([j[0], result[1]])
                    dir_name.remove(j)
        if len(ilist) == 1:
            continue
        else:  # 给ilist排序,顺便确认了ilist确实是一个系列，则删掉之前未删掉的东西
            dir_name.remove(i)
            templist = []
            numlist = []
            for i in ilist:
                numlist.append(i[1])
            numlist.sort()
            for i in numlist:
                for j in ilist:
                    if i == j[1]:
                        templist.append(j[0])
                        break
            outdict[pdfname] = templist
    # 若没有系列则直接返回否，否则返回outlist
    if len(outdict) == 0:
        return False
    else:
        print(outdict)
        print(dir_name)
        return outdict


class Gui():
    # 打开设置页面
    def setpage(s):
        global minpicnum,savepath,minramsize,colorimgquality,showsettings
        sp=Frame(s.root,height=200,width=500)
        Label(sp, text='设置页面',fg='red').place(x=230, y=0)
        Label(sp,text='最低图片数量').place(x=10,y=30)
        mpn=IntVar()
        mpnsb=Spinbox(sp,width=10,from_=0,to=1000,increment=1,textvariable=mpn)
        mpnsb.place(x=100, y=30)
        mpn.set(minpicnum)
        Label(sp, text='pdf保存地址').place(x=10, y=70)
        spentry=Entry(sp,width=50)
        spentry.place(x=100, y=70)
        spentry.insert(0,str(savepath))
        Label(sp, text='KB').place(x=380, y=30)
        Label(sp, text='图片压缩至').place(x=220, y=30)
        mrs=IntVar()
        mrssb=Spinbox(sp,width=10,textvariable=mrs,from_=0,to=99999,increment=10)
        mrssb.place(x=290, y=30)
        mrs.set(int(minramsize/1024))
        Label(sp, text='彩色图片缩放质量(上限95)').place(x=10,y=110)
        ciq = IntVar()
        ciqsb=Spinbox(sp,from_=10,to=95,increment=1,textvariable = ciq,width=10)
        ciq.set(colorimgquality)
        ciqsb.place(x=170, y=110)
        ss=IntVar()
        sscb=Checkbutton(sp,text='不再自动弹出设置界面',variable=ss)
        if showsettings=='Y':
            ss.set(0)
        else:
            ss.set(1)
        sscb.place(x=10,y=150)
        def savesettings():
            # 保存设置
            global minpicnum, savepath, minramsize, colorimgquality, showsettings
            if not os.path.exists(spentry.get()):
                win32api.MessageBox(0, "保存地址不存在", "提醒",win32con.MB_ICONASTERISK)
                return False
            minpicnum = mpn.get()
            savepath = spentry.get()
            minramsize=mrs.get()*1024
            colorimgquality=ciq.get()
            if 1==ss.get():
                showsettings='N'
            else:
                showsettings='Y'
            cf = configparser.ConfigParser()
            cf["settings"] = {'minpicnum': minpicnum, 'savepath': savepath, 'minramsize': minramsize,
                              'colorimgquality': colorimgquality, 're': initre, 'showsettings': showsettings}
            with open("config.ini", 'w') as f:
                cf.write(f)
                writeinformation(f)
        Button(sp,text='保存设置',command=savesettings).place(x=320,y=145)
        def outset():
            #检测有没有数据修改，有则询问是否保存,如果地址输入错误则默认不询问
            if os.path.exists(spentry.get()):
                global minpicnum, savepath, minramsize, colorimgquality, showsettings
                if 1 == ss.get():
                    tss = 'N'
                else:
                    tss = 'Y'
                if minpicnum!=mpn.get() or savepath!=spentry.get() or minramsize!=mrs.get()*1024 or colorimgquality!=ciq.get() or tss!=showsettings:
                    if win32api.MessageBox(0,"设置被预修改，是否保存","提示",win32con.MB_YESNO)==6:
                        savesettings()
            sp.destroy()
            if not s.ifmain:
                s.mainpage()
        Button(sp, text='退出设置', command=outset).place(x=420, y=145)
        sp.pack_propagate(0)
        sp.pack()
    #用于改变暂停状态
    def hang(s):
        if  s.inputbutton['state']==NORMAL:
            return False
        global hangflag
        if not hangflag:
            hangflag = True
            s.hangbutton['text'] = '继续'
        else:
            hangflag = False
            s.hangbutton['text'] = '暂停'
    # 打开主页面
    def mainpage(s):
        # 打开设置
        s.ifmain=True
        s.hangbutton=Button(s.root,text='暂停',command=s.hang)
        s.hangbutton.place(x=100,y=160)
        def opensetpage():
            s.setpage()
        s.tosetbutton=Button(s.root,text='打开设置界面',command=opensetpage)
        s.tosetbutton.place(x=140, y=160)
        def opensavedir():
            global savepath
            cmd = r'start explorer ' + savepath.replace('/', '\\')
            os.system(cmd)
        Button(s.root, text='打开保存目录', command=opensavedir).place(x=230,y=160)
        # 输入目录地址栏
        Label(s.root, text='请输入目录地址：').place(x=10, y=10)
        s.input = Entry(s.root, width=45)
        s.input.place(x=120, y=10)
        s.input.bind('<Key-Return>', s.s)
        s.inputbutton = Button(s.root, text='确定', command=s.s)
        s.inputbutton.place(x=450, y=5)
        # 总进度条栏
        s.wholenum=StringVar()
        Label(s.root,textvariable=s.wholenum).place(x=350,y=165)
        s.bar1label = Label(s.root, text='总进度：')
        s.bar1label.place(x=10, y=50)
        s.bar1 = Canvas(s.root, width=400, height=22, bg="white")
        s.fillline1 = s.bar1.create_rectangle(1.5, 1.5, 0, 50, width=0, fill="green")
        s.bar1.place(x=10, y=75)
        s.bar1perlab = Label(s.root, text='')
        s.bar1perlab.place(x=430, y=75)
        # 分进度条栏
        s.bar2label = Label(s.root, text='分进度：')
        s.bar2label.place(x=10, y=100)
        s.bar2 = Canvas(s.root, width=400, height=22, bg="white")
        s.fillline2 = s.bar2.create_rectangle(1.5, 1.5, 0, 50, width=0, fill="green")
        s.bar2.place(x=10, y=125)
        s.bar2perlab = Label(s.root, text='')
        s.bar2perlab.place(x=430, y=125)
        # 显示详情栏
        s.textexsit = False
        s.textbutton = Button(s.root, text='显示详情信息', command=s.shownclosetext)
        s.textbutton.place(x=10, y=160)
        s.root.protocol("WM_DELETE_WINDOW", s.guiclosing)
        # 日志信息
        s.logaddtext = ''

    def __init__(s):
        s.root = Tk(className='图片批量转PDF')
        s.root.resizable(0, 0)
        s.root.geometry(beinmid(s.root, 500, 200))
        s.ifmain = False
        s.warnlogtext='' #记录一些制作中的警告信息：１－被制作的某文件夹内图片数目与被制作入ＰＤＦ的图片数目不符
        global showsettings
        if showsettings == 'Y':
            s.setpage()
        else:
            s.mainpage()
        s.root.mainloop()
    # 点击关闭按钮时的询问
    def guiclosing(s):
        if s.input['state']==DISABLED:
            global hangflag
            if not hangflag:
                hangflag = True
                s.hangbutton['text'] = '继续'
            if win32api.MessageBox(0,"任务进行中,是否退出","提示",win32con.MB_YESNO)==6 :
                global stopflag
                stopflag = True
                s.root.destroy()
            else:
                if hangflag:
                    hangflag = False
                    s.hangbutton['text'] = '暂停'
        else:
            s.root.destroy()
            import sys
            sys.exit()

    # 以下两个函数与开始相关
    def s(s,*k):
        if s.input['state']!=DISABLED:
            threadit(s.start,0)
            #s.start(0)
    # 开始制作pdf
    def start(s,event):
        try:
            # 设置变化信息
            s.logaddtext = ''
            s.input['state']=DISABLED
            s.inputbutton['state']=DISABLED
            s.tosetbutton['state']=DISABLED
            s.updatebar1(0,0,0)
            s.updatebar2(0, 0,0)
            # 正式开始
            rootpath =s.input.get()
            if rootpath == '':
                s.end()
                return False
            if rootpath[-1] == '\\' or rootpath[-1] == '/':
                rootpath = rootpath[:-1]
            s.pnlog(time.asctime(time.localtime(time.time())) + '\n')
            s.pnlog(rootpath + '\n\n')
            if not os.path.isdir(rootpath):
                s.pnlog('目录地址不正确\n')
            else:
                global dir_name
                global savepath
                dir_name = []
                throughall(rootpath, False) # 用于更新dir_name
                #　删除dirname 中已经存在pdf的项目
                tempdnlist=dir_name[:]
                s.logaddtext += '++++++++++++++++++++++++++++++++\n'
                s.logaddtext += '\n将制作的内容整理：\n'
                notrepetlist=[]    #   用于保证不输出重复的内容
                for dn in tempdnlist:
                    if os.path.exists(savepath + '/' + dn[1] + ".pdf") and dn[1] not in notrepetlist:
                        s.pnlog(dn[1] + ".pdf 已存在\n")
                        dir_name.remove(dn)
                    notrepetlist.append(dn[1])
                global bar1wholenum
                bar1wholenum = len(dir_name)
                serious = findserious() #　serious用于存放检测出的成系列的内容，并将dir_name、即总内容中削去系列内容
                for i in dir_name:
                    s.logaddtext += i[1]+'\n'
                if serious: # 存在系列时，先对系列做一次整理
                    tempdict = serious.copy()
                    s.logaddtext += '\n系列项目：\n'
                    for sename, li in tempdict.items():  # 首先预处理一下，删除多余的总进度
                        s.logaddtext += '【%s】\n'%sename
                        for i in li:
                            s.logaddtext += '\t'+i+'\n'
                        if os.path.exists(savepath + '/' + sename + ".pdf"):
                            s.pnlog(sename + ".pdf 已存在\n\n")
                            del serious[sename]
                            bar1wholenum -= len(li)
                    s.logaddtext+='++++++++++++++++++++++++++++++++\n以上共%d本，含系列%d部%d本\n'%(bar1wholenum,len(serious),bar1wholenum-len(dir_name))
                else:
                    s.logaddtext += '++++++++++++++++++++++++++++++++\n以上共%d本\n' % bar1wholenum
                s.logaddtext += '++++++++++++++++++++++++++++++++\n\n'
                s.wholenum.set('检索到%d本,输出%d本'%(bar1wholenum,len(dir_name)+(len(serious)if serious else 0)))
                # 正式开始进行转化
                if bar1wholenum!=0 : #若总进度总值为０，则代表无需进行转换了
                    global bar1nownum
                    bar1nownum = 0
                    for num, li in enumerate(dir_name):
                        path, pdfname = li[0], li[1]
                        s.updatebar1(bar1wholenum, bar1nownum,pdfname)
                        result = s.dirpictopdf(path, pdfname)
                        bar1nownum+=1
                        s.updatebar1(bar1wholenum, bar1nownum,pdfname)
                        if result == 3:
                            continue
                    if serious and len(serious)!=0:   #若系列字典长度为０，则代表无需进行转换了
                        for sename,li in serious.items():   #　ｓｅｎａｍｅ指的是系列名，即最后做成的ＰＤＦ名称，li表示系列包含的路径列表
                            s.updatebar1(bar1wholenum, bar1nownum, sename+' [0/%d]'%len(li))
                            result = s.dirpictopdf(li, sename)
                            if result == 3:
                                continue
                            #　ｂａｒ１的更新放在dirpictupdf中了
                else:
                    s.pnlog('没有需要转化的文件夹\n')
            nowtime = time.localtime(time.time())
            s.pnlog(time.asctime(nowtime) + '\n')
            s.pnlog('==================================\n')
        except Exception as e:
            def isnottheseerror(e): #　排除这些超级沙雕的错误（因为rootgui关闭后有些程序仍然在运行，会因为没有控件了而自动终止）
                errorlist=['invalid command name ".!canvas2"','invalid command name ".!canvas1"']
                for error in errorlist:
                    if e == error:
                        return  False
                return  True
            if isnottheseerror(str(e)):     # 如果不是这些错误就执行下面的内容
                import traceback
                import win32api
                global processpic
                s.pnlog('\n==================================\n')
                s.logaddtext +='发生错误：\n'
                if processpic:
                    s.logaddtext+='错误时进度在：%s\n'%processpic
                try:
                    global pdf
                    if pdf:
                        pdf.close()
                except:
                    s.logaddtext+='pdf可能未关闭\n'
                s.logaddtext+='\n'+traceback.format_exc()+'\n'
                win32api.MessageBox(0, "发生一个错误，请查看日志文件", "提醒",win32con.MB_ICONASTERISK)
        nowtime = time.localtime(time.time())
        outputtime = '%s-%s-%s-%s-%s' % (nowtime.tm_year, nowtime.tm_mon, nowtime.tm_mday, nowtime.tm_hour, nowtime.tm_min)
        with open('log/%s.txt' % outputtime, 'w+', encoding='utf-8') as f:
            if s.warnlogtext!='':
                f.write('【可能存在的风险制品警告】\n')
                f.write(s.warnlogtext)
                f.write('\n++++++++++++++++++++++++\n\n')
            f.write(s.logaddtext)
        try:
            s.end()
        except:
            pass
    def end(s): # 停止制作pdf
        s.input['state']=NORMAL
        s.inputbutton['state'] = NORMAL
        s.tosetbutton['state'] = NORMAL

    # 打印+准入日志
    def pnlog(s,text):
        #print(text, end='')
        if s.logaddtext!='' :
            s.updatetext(text)
        s.logaddtext += text


    def up(s,text, t):
        text.insert(END, t)
        text.see(END)
    # 更新详情说明
    def updatetext(s,text):
        if s.textexsit:
            nowtext=s.text.get('1.0','end')
            if nowtext!='\n' and  nowtext!='' :
                threadit(s.up,s.text,text)

    def _get_imgdata_size(self,img):
        img_bytes = BytesIO()
        img.save(img_bytes, format='JPEG')
        return img_bytes.tell()

    # contractimg的中间函数，保存错误时返回False
    def resave(s,img, path, newpath, quality):
        # 对于其他模式的需要先转化为RGB模式才能保存为JPG
        if img.mode != 'RGB':
            img = img.convert('RGB')
        try:
            img.save(newpath, quality=quality, format='JPEG')
            tempimg=Image.open(newpath)
            #newramsize = s._get_imgdata_size(tempimg)
            newramsize=os.path.getsize(newpath)
            tempimg.close()
        except:
            s.pnlog(traceback.format_exc()+'\n')
            newramsize=None
        return newramsize
    # 压缩图片,其中imgname参数带有文件后缀,保存为一个新文件,返回保存的图片的新地址
    def contractimg(s,path, imgname):
        global minramsize
        global colorimgquality
        img = Image.open(path + '/' + imgname)
        # 获取图片文件的大小
        ramsize=os.path.getsize(path + '/' + imgname)
        #ramsize = s._get_imgdata_size(img)

        # 根据图片是否为有色图片，将有色图片的保存精度调高
        if is_color_image(img):
            s.pnlog('%s ' % imgname)
            newpath = 'tempfiles/'+imgname[:imgname.rfind('.')] + 'resize.jpg'
            newramsize = s.resave(img, path, newpath, colorimgquality)
        else:
            step=5
            quality=90
            newramsize=ramsize
            newpath = 'tempfiles/' + imgname[:imgname.rfind('.')] + 'resize.jpg'
            while newramsize > minramsize:
                newramsize = s.resave(img, path, newpath, quality)
                if newramsize is None:
                    print(quality, ramsize, newramsize)
                    s.pnlog('%s转化失败，跳过该本\n'%(path + '/' + imgname))
                    return newpath, ramsize, None
                #print(quality,ramsize, newramsize)
                if quality-step<30:
                    break
                quality -= step
            if quality==90:# 没事也压缩一下，确保图片模式一致
                newramsize = s.resave(img, path, newpath, 90)
        img.close()
        return newpath, ramsize, newramsize

    # 更新进度栏，输入：总数，当前进度数
    def updatebar1(s,whole,process,title):
        if whole==0 and process==0:
            s.bar1.coords(s.fillline1, (0, 0, 0, 50))
            s.bar1perlab['text'] = ''
            return False
        percent=process/whole
        showwidth=int(int(s.bar1['width'])*percent)
        s.bar1label['text']='总进度：%s'%title
        s.bar1perlab['text']='%.2f%%'%(percent*100)
        s.bar1.coords(s.fillline1, (0, 0, showwidth, 50))
        s.root.update()
    def updatebar2(s,whole,process,title):
        if whole==0 and process==0:
            s.bar2.coords(s.fillline2, (0, 0, 0, 50))
            s.bar2perlab['text']=''
            return False
        percent=process/whole
        showwidth=int(int(s.bar2['width'])*percent)
        s.bar2label['text'] = '分进度：%s' % title
        s.bar2perlab['text']='%.2f%%'%(percent*100)
        s.bar2.coords(s.fillline2, (0, 0, showwidth, 50))
        s.root.update()
        global hangflag
        global hangtime
        while hangflag:
            time.sleep(1)
            hangtime+=1
    # 显示或取消显示详情信息
    def shownclosetext(s):
        if s.textexsit:
            s.text.destroy()
            s.textbutton['text']='显示详情信息'
            s.textexsit = False
            s.root.geometry('500x200')
        else:
            s.root.geometry('500x400')
            s.text=Text(s.root,width=67,height=14)
            s.textbutton['text'] = '关闭详情信息'
            s.text.place(x=10,y=200)
            nowtext = s.text.get('1.0', 'end')
            if nowtext=='\n' or nowtext=='' :
                threadit(s.up, s.text, s.logaddtext)
            s.textexsit=True

    # 保存pdf文件，并关闭PDF文件，释放内存,失败则返回否
    def savepdf(s,pdf,pdfname):
        try:
            pdf.save(savepath + '/' + pdfname + ".pdf")
            pdf.close()
            return True
        except:
            pdf.close()
            s.pnlog('系统储存空间不足或保存路径有误！\n\n')
            os.remove(savepath + '/' + pdfname + ".pdf")
            return False
    #　插入图片到pdf。输入地址、图片列表、源储存体积、新储存体积、pdf；返回 源储存体积、新储存体积、pdf
    def piclisttopdf(s, dirpath,piclist,ramsizesum,newramsizesum,pdf):
        global processpic
        piccount=0
        for num, pic in enumerate(piclist):
            processpic=pic # 更新图片进度
            # 判断是否为图片,若不是则跳过此文件
            if not isimage(dirpath + '/' + pic):
                continue
            piccount +=1
            s.updatebar2(len(piclist), num, pic)
            # 缩放为新图片
            picpath, ramsize, newramsize = s.contractimg(dirpath, pic)
            if newramsize is None:
                os.remove(picpath)
                return 0,0,pdf,None
            ramsizesum += ramsize
            newramsizesum += newramsize
            # 打开图片
            img = fitz.open(picpath)
            # 转化为PDF数据
            pdfbytes = img.convertToPDF()
            # 将图片转化为PDF
            temppdf = fitz.open("pdf", pdfbytes)
            # temppdf的内容插入到新建的PDF中
            pdf.insertPDF(temppdf)
            temppdf.close()
            # 删除缩放的新图片
            try:
                os.remove(picpath)
            except:
                pass
            s.updatebar2(len(piclist), num+1,pic)
        return ramsizesum,newramsizesum,pdf,piccount
    # 文件夹目录内所有图片转为一个PDF，需要调用piclisttopdf 和 savepdf
    # 未找到文件夹返回1，PDF文档已存在返回2(弃用),储存空间不足返回3
    # 　dirpath 为输入的包含图片的文件夹目录地址
    def dirpictopdf(s,dirpath, pdfname):
        global savepath
        s.pnlog(pdfname + '\n')
        if type(dirpath)==type([]):
            for i in dirpath:
                if not os.path.isdir(i):
                    return 1
        else:
            if not os.path.isdir(dirpath):
                return 1
        starttime = time.time()
        # 建立一个空白的pdf
        global pdf
        pdf = fitz.open()
        # 计算体积变化
        ramsizesum = 0
        newramsizesum = 0
        if type(dirpath)==type([]): #判断是否是系列
            for senum,dir in enumerate(dirpath):
                piclist = os.listdir(dir)
                wfcount=0
                for p in piclist:
                    if re.search('.[jJpP][pPnN][eE]?[gG]',p)!=None:
                        wfcount+=1
                    elif '.bmp' in p or '.BMP' in p:
                        wfcount += 1
                piclist = order(piclist)
                aocount = len(piclist)
                s.pnlog('排序演示' + str(piclist[:max(int(len(piclist) / 10), 15)]) + '……\n')
                s.pnlog('彩色页： ')
                ramsizesum, newramsizesum, pdf,piccount = s.piclisttopdf(dir, piclist, ramsizesum, newramsizesum, pdf)
                global bar1nownum
                global bar1wholenum
                bar1nownum += 1
                s.updatebar1(bar1wholenum, bar1nownum, pdfname + ' [%d/%d]' % (senum + 1, len(dirpath)))
                if not piccount:    #无图片或者转换失败时，跳过这一本
                    return 3
                if wfcount != piccount:
                    s.warnlogtext += '值:1  目标:%s %s\n' % (pdfname, dirpath)
                s.pnlog('\n文件夹内总图片数：%d \n' % wfcount)
                s.pnlog('排序后内总文件数：%d \n' % aocount)
                s.pnlog('输出的总图片数：%d \n' % piccount)
        else:
            piclist = os.listdir(dirpath)
            wfcount=0
            for p in piclist: # wholefilecount 所有文件数目
                if re.search('.[jJpP][pPnN][eE]?[gG]',p) != None:
                    wfcount += 1
                elif '.bmp' in p or '.BMP' in p:
                    wfcount+=1
            piclist = order(piclist)
            aocount=len(piclist)    #afterorderedcount 排序后文件数目
            s.pnlog('排序演示' + str(piclist[:max(int(len(piclist) / 10), 15)]) + '……\n')
            s.pnlog('彩色页： ')
            ramsizesum, newramsizesum, pdf,piccount=s.piclisttopdf( dirpath,piclist,ramsizesum,newramsizesum,pdf)
            if not piccount:
                return 3
            if wfcount != piccount:
                s.warnlogtext += '值:1  目标:%s %s\n'%(pdfname,dirpath)
            s.pnlog('\n文件夹内总图片数：%d \n' %wfcount)
            s.pnlog('排序后内总文件数：%d \n' %aocount)
            s.pnlog('输出的总图片数：%d \n'%piccount)
        s.pnlog('体积变化：%dMB→%dMB\n' % (int(ramsizesum / 1000000), int(newramsizesum / 1000000)))
        if not s.savepdf(pdf, pdfname):
            return 3
        global hangtime
        temptime=int(time.time() - starttime)-hangtime
        s.pnlog('历时%d秒\n\n' %temptime )
        if hangtime!=0:
            hangtime=0
    def __del__(s):
        global pdf
        try:
            pdf.close()
        except:
            pass
        print('正常关闭')




try:os.mkdir('tempfiles')
except:pass
g=Gui()
