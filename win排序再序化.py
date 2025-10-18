import os
# 输入总位数和序号，返回固定格式的数字串 ，如：2→002
def numberorder(sumcount,num):
    addcount=sumcount-len(str(num))
    a=''
    for i in range(addcount):
        a+='0'
    return a+str(num)

while True:
    path=input('输入地址:')
    flist=os.listdir(path)
    sumcount=len(str(len(flist)))
    print(sumcount)
    nlist=[]
    for fir in range(1,20):
        for sec in range(1,len(flist)+2):
            for f in flist:
                if '%d (%d).jpg'%(fir,sec) ==f:
                    nlist.append(f)
    for num,name in enumerate(nlist):
        os.rename(path+'/'+name,'%s/%s.jpg'%(path,numberorder(sumcount,num+1)))
