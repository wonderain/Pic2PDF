'''
【1】、零可以直接忽略
【2】、仅十位时，一十会被缩略成十，意味着十前若无其他位则为10
【3】、千位、百位、十位前的数字为单个数字
【4】、万位前的数字可以由【3】复合而成
【5】、亿位前的数字可以由【3】【4】以及亿本身复合而成
【6】、加入了常用的日语大写数字
【7】、加入非数字大写判断
'''
def isallupnum(string):  # 字符串是否全为大写数字
    for s in string:
        if s not in digit and s not in idxlist:
            return False
    return True

def orfind(s,*ks):
    if len(ks)==1:
        return s.find(ks[0])
    for k in ks:
        index=s.find(k)
        if index!=-1:
            return index
    return -1
def orrfind(s,*ks):
    if len(ks)==1:
        return s.rfind(ks[0])
    for k in ks:
        index=s.rfind(k)
        if index!=-1:
            return index
    return -1
idxlist=['千','仟','阡','百','佰','陌','十','拾','亿','億','万','萬']
digit={'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9,'壹':1,'壱':1,'贰':2,'弐':2,'叁':3,'参':3,'參':3,'叄':3,'肆':4,'伍':5,'陆':6,'陸':6,'柒':7,'漆':7,'捌':8,'玖':9,'幺':1}
# 千位百位和十位的转换
def cnqbs(s):
    num=0
    if s :
        idxq=orfind(s,'千','仟','阡')
        idxb=orfind(s,'百','佰','陌')
        idxs=orfind(s,'十','拾')
        num+=digit[s[idxq-1:idxq]]*1000 if idxq!=-1 else 0
        num+=digit[s[idxb-1:idxb]]*100 if idxb!=-1 else 0
        num+=digit.get(s[idxs-1:idxs],1)*10 if idxs!=-1 else 0
        num+=digit[s[-1]] if s[-1] in digit else 0
    return num

# 万亿位转换
def cnwy(s):
    idxy=orrfind(s,'亿','億')
    idxw=orrfind(s,'万','萬')
    if idxw<idxy:
        idxw=-1
    if idxy!=-1 and idxw!=-1:
        return cnwy(s[:idxy])*10**8+cnqbs(s[idxy+1:idxw])*10000+cnqbs(s[idxw+1:])
    elif idxy!=-1:
        return cnwy(s[:idxy])*10**8+cnqbs(s[idxy+1:])
    elif idxw!=-1:
        return cnqbs(s[:idxw])*10000+cnqbs(s[idxw+1:])
    return cnqbs(s)

def cn2n(s):
    if s.isalnum():
        return int(s)
    elif isallupnum(s):
        return cnwy(s)
    else:
        return False
#print(cn2n('叁佰肆拾玖万一千两百三十一亿两千五百万'))

    
            
