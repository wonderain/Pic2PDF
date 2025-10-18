import re
from Cn2n import cn2n,isallupnum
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
    r = re.search('第(\d+|[一二三四五六七八九十壹壱贰弐叁参參肆伍陆陸柒漆捌玖拾]+)[卷巻章话]', s)
    if r != None:
        result = s[:r.span()[0]], cn2n(r.group().replace('第', '').replace('卷', '').replace('章', '').replace('巻', '').replace('话', ''))
        #print(s,r.group().replace('第', '').replace('卷', '').replace('章', '').replace('巻', ''))
    else:
        r=re.search('[上中下][卷巻章话]', s)
        if r!=None:
            szsdict={'上':1,'中':2,'下':3}
            result= s[:r.span()[0]],szsdict[r.group().replace('卷', '').replace('章', '').replace('巻', '').replace('话', '')]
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
                # 判断两者提取出的名称是否相同,相同则加入ilist
                if result[0].replace(' ','') == pdfname.replace(' ',''):
                    ilist.append([j[0], result[1]])
                    dir_name.remove(j)
                    #print('%s-%s:%d %s:%d'%(pdfname,i[0],order,j[0],result[1]))
        if len(ilist) == 1:
            continue
        else:  # 给ilist排序，删掉之前未删掉的东西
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
global dir_name
dir_name=[[1,'132～1'],[2,'132～2'],[3,'456 第三章'],[4,'456第五章'],[5,'789上'],[6,'789下'],[7,'[井上よしひさ] TEACHER x TEACHER'],[8,'[井上よしひさ] マゾシャン']\
          ,[9,'8第1巻'],[10,'8第2巻'],[11,'456 第4章']]
findserious()
